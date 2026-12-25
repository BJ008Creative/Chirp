use base64::{engine::general_purpose::STANDARD, Engine};
use std::{ffi::OsString, os::windows::ffi::OsStringExt, path::PathBuf};
use windows_sys::Win32::UI::Controls::Dialogs::*;

#[tauri::command]
pub async fn export_note(
    window: tauri::Window,
    name: String,
    format: String,
    data: String,
) -> Result<bool, String> {
    let label = match format.as_str() {
        "txt" => "Plain text",
        "md" => "Markdown",
        "docx" => "Word document",
        "pdf" => "PDF document",
        _ => return Err("Unsupported format".into()),
    };
    let owner = window.hwnd().map_err(|_| "Window unavailable")?.0 as isize;
    tauri::async_runtime::spawn_blocking(move || {
        let bytes = STANDARD.decode(data).map_err(|_| "Invalid document")?;
        let mut file = vec![0u16; 32768];
        let clean: String = name
            .chars()
            .filter(|c| !c.is_control() && !r#"<>:"/\|?*"#.contains(*c))
            .take(90)
            .collect();
        let suggested = format!("{}.{}", clean.trim_matches([' ', '.']), format);
        for (out, ch) in file.iter_mut().zip(suggested.encode_utf16()) {
            *out = ch;
        }
        let filter: Vec<u16> = format!("{label} (*.{format})\0*.{format}\0\0")
            .encode_utf16()
            .collect();
        let ext: Vec<u16> = format!("{format}\0").encode_utf16().collect();
        let mut dialog = OPENFILENAMEW {
            lStructSize: std::mem::size_of::<OPENFILENAMEW>() as u32,
            hwndOwner: owner as _,
            lpstrFilter: filter.as_ptr(),
            nFilterIndex: 1,
            lpstrFile: file.as_mut_ptr(),
            nMaxFile: file.len() as u32,
            lpstrDefExt: ext.as_ptr(),
            Flags: OFN_EXPLORER | OFN_NOCHANGEDIR | OFN_OVERWRITEPROMPT | OFN_PATHMUSTEXIST,
            ..Default::default()
        };
        // All UTF-16 buffers remain alive for the synchronous Windows dialog.
        if unsafe { GetSaveFileNameW(&mut dialog) } == 0 {
            return if unsafe { CommDlgExtendedError() } == 0 {
                Ok(false)
            } else {
                Err("Cannot open Save As")
            };
        }
        let end = file.iter().position(|c| *c == 0).ok_or("Invalid path")?;
        let path = PathBuf::from(OsString::from_wide(&file[..end]));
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
pub async fn import_audio(window: tauri::Window) -> Result<bool, String> {
    let owner = window.hwnd().map_err(|_| "Window unavailable")?.0 as isize;
    let path = tauri::async_runtime::spawn_blocking(move || {
        let mut file = vec![0u16; 32768];
        let filter: Vec<u16> =
            "Audio recordings\0*.wav;*.mp3;*.m4a;*.flac;*.ogg;*.opus;*.aac;*.webm;*.wma;*.mp4\0\0"
                .encode_utf16()
                .collect();
        let mut dialog = OPENFILENAMEW {
            lStructSize: std::mem::size_of::<OPENFILENAMEW>() as u32,
            hwndOwner: owner as _,
            lpstrFilter: filter.as_ptr(),
            lpstrFile: file.as_mut_ptr(),
            nMaxFile: file.len() as u32,
            Flags: OFN_EXPLORER | OFN_NOCHANGEDIR | OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST,
            ..Default::default()
        };
        // Both buffers live for the duration of this synchronous picker.
        if unsafe { GetOpenFileNameW(&mut dialog) } == 0 {
            return if unsafe { CommDlgExtendedError() } == 0 {
                Ok(None)
            } else {
                Err("Cannot open file picker")
            };
        }
        let end = file.iter().position(|c| *c == 0).ok_or("Invalid file")?;
        Ok(Some(PathBuf::from(OsString::from_wide(&file[..end]))))
    })
    .await
    .map_err(|_| "File picker unavailable")??;
    let Some(path) = path else { return Ok(false) };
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
