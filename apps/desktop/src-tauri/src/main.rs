#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use serde_json::Value;
use tauri::{Manager, menu::MenuBuilder,tray::TrayIconBuilder,Emitter};
use std::sync::atomic::{AtomicBool,Ordering};

static HIDE: AtomicBool = AtomicBool::new(true);

#[tauri::command]
async fn api(path:String, query:String, body:Value)->Result<Value,String>{
    let client=reqwest::Client::builder().no_proxy().redirect(reqwest::redirect::Policy::none())
        .timeout(std::time::Duration::from_secs(15)).build().map_err(|_|"HTTP unavailable")?;
    let url=format!("http://127.0.0.1:8765{path}");
    let request=match path.as_str(){
        "/health"|"/status"|"/transcripts"|"/recordings"=>client.get(url),
        "/transcripts/search"=>client.get(url).query(&[("q",query)]),
        "/recording/start"|"/recording/stop"|"/titles/rename"|"/transcripts/delete"|"/transcripts/edit"|"/recordings/delete"=>client.post(url).json(&body),
        _=>return Err("Unknown endpoint".into())
    };
    request.send().await.map_err(|_|"Chirp backend unavailable")?
        .error_for_status().map_err(|_|"Chirp request failed")?
        .json().await.map_err(|_|"Invalid response".into())
}

fn restore(app:&tauri::AppHandle){
    if let Some(w)=app.get_webview_window("main"){
        let _=w.show();
        let _=w.unminimize();
        let _=w.set_focus();
    }
}

#[tauri::command]
fn desktop(app:tauri::AppHandle,hide:Option<bool>,message:Option<String>){
    if let Some(enabled)=hide { HIDE.store(enabled,Ordering::Relaxed); }
    else if let Some(text)=message {
        if let Some(w)=app.get_webview_window("indicator"){
            if text.is_empty(){let _=w.hide();}
            else {let _=w.emit("notice",text); let _=w.show();}
        }
    } else {restore(&app);}
}

fn main(){
    tauri::Builder::default()
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .invoke_handler(tauri::generate_handler![api,desktop])
        .setup(|app|{
            let menu=MenuBuilder::new(app).text("open","Open Chirp").text("quit","Quit Chirp").build()?;
            TrayIconBuilder::new().icon(app.default_window_icon().unwrap().clone())
                .menu(&menu).on_menu_event(|app,event|match event.id.as_ref(){
                    "open"=>restore(app),"quit"=>app.exit(0),_=>()
                }).build(app)?;
            Ok(())
        })
        .on_window_event(|window,event|{
            if let tauri::WindowEvent::CloseRequested{api,..}=event{
                api.prevent_close();
                if window.label()=="main" && !HIDE.load(Ordering::Relaxed){window.app_handle().exit(0);}
                else {let _=window.hide();}
            }
        })
        .run(tauri::generate_context!()).expect("Chirp could not start");
}
