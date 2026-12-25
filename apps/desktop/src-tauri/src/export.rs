use base64::{engine::general_purpose::STANDARD, Engine};
use std::{path::PathBuf, process::Command};

fn choose(args: &[&str]) -> Result<Option<PathBuf>, &'static str> {
    let result = Command::new("zenity")
        .arg("--file-selection")
        .args(args)
        .output()
        .map_err(|_| "Cannot start Zenity")?;
    match result.status.code() {
        Some(1) => Ok(None),
        Some(0) => {
            let path = std::str::from_utf8(&result.stdout).map_err(|_| "Invalid path")?;
            Ok(Some(PathBuf::from(path.strip_suffix('\n').unwrap_or(path))))
        }
        _ => Err("File chooser failed"),
    }
}

#[tauri::command]
pub async fn export_note(name: String, format: String, data: String) -> Result<bool, String> {
    let label = match format.as_str() {
        "txt" => "Plain text",
        "md" => "Markdown",
        "docx" => "Word document",
        "pdf" => "PDF document",
        _ => return Err("Unsupported format".into()),
    };
    tauri::async_runtime::spawn_blocking(move || {
        let bytes = STANDARD.decode(data).map_err(|_| "Invalid document")?;
        let clean: String = name
            .chars()
            .filter(|c| !c.is_control() && !r#"<>:"/\|?*"#.contains(*c))
            .take(90)
            .collect();
        let suggested = format!("{}.{}", clean.trim_matches([' ', '.']), format);
        let Some(path) = choose(&[
            "--save",
            "--confirm-overwrite",
            &format!("--filename={suggested}"),
            &format!("--file-filter={label} | *.{format}"),
        ])?
        else {
            return Ok(false);
        };
        if !path
            .extension()
            .is_some_and(|e| e.eq_ignore_ascii_case(&format))
        {
            return Err("Use the selected file extension");
        }
        std::fs::write(path, bytes).map_err(|_| "Cannot write file")?;
        Ok(true)
    })
    .await
    .map_err(|_| "Export failed")?
    .map_err(String::from)
}

#[tauri::command]
pub async fn import_audio() -> Result<bool, String> {
    let Some(path) =
        tauri::async_runtime::spawn_blocking(|| choose(&["--title=Choose a recording"]))
            .await
            .map_err(|_| "Import failed")??
    else {
        return Ok(false);
    };
    if !crate::backend::alive() {
        return Err("Backend unavailable".into());
    }
    let file = tokio::fs::File::open(path)
        .await
        .map_err(|_| "Cannot read recording")?;
    let info = file
        .metadata()
        .await
        .map_err(|_| "Cannot check file size")?;
    if !info.is_file() || !(1..=1073741824).contains(&info.len()) {
        return Err("Choose a nonempty file up to 1 GiB.".into());
    }
    reqwest::Client::builder()
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(std::time::Duration::from_secs(300))
        .build()
        .map_err(|_| "HTTP unavailable")?
        .post("http://127.0.0.1:8765/ai/import")
        .header("X-Chirp-Desktop", "1")
        .body(file)
        .send()
        .await
        .map_err(|_| "File transfer failed")?
        .error_for_status()
        .map_err(|_| "Cannot start transcription. Check whether Chirp is busy.")?;
    Ok(true)
}
