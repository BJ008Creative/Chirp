#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
mod backend;
mod export;
use serde_json::Value;
use std::sync::atomic::{AtomicBool, Ordering};
use tauri::{menu::MenuBuilder, tray::TrayIconBuilder, Emitter, Manager};

static HIDE: AtomicBool = AtomicBool::new(true);

#[tauri::command]
async fn api(path: String, query: String, body: Value) -> Result<Value, String> {
    if !backend::alive() {
        return Err("Chirp backend unavailable".into());
    }
    let client = reqwest::Client::builder()
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(std::time::Duration::from_secs(
            if matches!(path.as_str(), "/transcripts/generate" | "/ai/models") {
                105
            } else {
                15
            },
        ))
        .build()
        .map_err(|_| "HTTP unavailable")?;
    let url = format!("http://127.0.0.1:8765{path}");
    let request = match path.as_str() {
        "/ai/models" | "/health" | "/status" | "/transcripts" | "/recordings" => client.get(url),
        "/transcripts/search" => client.get(url).query(&[("q", query)]),
        "/recording/start"
        | "/recording/stop"
        | "/titles/rename"
        | "/transcripts/delete"
        | "/transcripts/edit"
        | "/ai/saved-audio"
        | "/ai/start"
        | "/ai/poll"
        | "/ai/settings"
        | "/ai/retry"
        | "/transcripts/generate"
        | "/transcripts/version"
        | "/recordings/delete" => client.post(url).json(&body),
        _ => return Err("Unknown endpoint".into()),
    };
    let response = request
        .header("X-Chirp-Desktop", "1")
        .send()
        .await
        .map_err(|_| "Chirp backend unavailable")?;
    if path == "/recording/start" && !response.status().is_success() {
        let detail = response.json::<Value>().await.unwrap_or_default();
        return Err(detail["detail"]
            .as_str()
            .unwrap_or("Recording request failed.")
            .to_owned());
    }
    response
        .error_for_status()
        .map_err(|_| "Chirp request failed")?
        .json()
        .await
        .map_err(|_| "Invalid response".into())
}

fn restore(app: &tauri::AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.show();
        let _ = w.unminimize();
        let _ = w.set_focus();
    }
}

#[tauri::command]
fn desktop(app: tauri::AppHandle, hide: Option<bool>, message: Option<String>) {
    if let Some(enabled) = hide {
        HIDE.store(enabled, Ordering::Relaxed);
    } else if let Some(text) = message {
        if let Some(w) = app.get_webview_window("indicator") {
            if text.is_empty() {
                let _ = w.hide();
            } else {
                let _ = w.emit("notice", text);
                let _ = w.show();
            }
        }
    } else {
        restore(&app);
    }
}

fn quit(app: &tauri::AppHandle) {
    if backend::shutdown() {
        app.exit(0)
    } else {
        restore(app);
        backend::alert("Chirp is still recording, processing, or waiting for the backend. Stop recording and wait for it to finish before quitting.");
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| restore(app)))
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .invoke_handler(tauri::generate_handler![
            api,
            desktop,
            export::export_note,
            export::import_audio
        ])
        .setup(|app| {
            let menu = MenuBuilder::new(app)
                .text("open", "Open Chirp")
                .text("quit", "Quit Chirp")
                .build()?;
            TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .menu(&menu)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "open" => restore(app),
                    "quit" => quit(app),
                    _ => (),
                })
                .build(app)?;
            if !cfg!(debug_assertions) {
                if let Err(error) = backend::launch(&app.path().resource_dir()?) {
                    backend::alert(&error);
                    std::process::exit(1);
                }
            }
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                if window.label() == "main" && !HIDE.load(Ordering::Relaxed) {
                    quit(window.app_handle());
                } else {
                    let _ = window.hide();
                }
            }
        })
        .build(tauri::generate_context!())
        .expect("Chirp could not start")
        .run(|_, event| {
            if let tauri::RunEvent::ExitRequested { api, .. } = event {
                if !backend::shutdown() {
                    api.prevent_exit();
                }
            }
        });
}
