use std::{
    fs::OpenOptions,
    io::{BufRead, BufReader, Write},
    net::TcpListener,
    os::windows::process::CommandExt,
    path::Path,
    process::{Child, Command, Stdio},
    sync::{
        mpsc::{self, Receiver},
        Mutex,
    },
    thread,
    time::{Duration, Instant, SystemTime},
};

struct Owned {
    child: Child,
    replies: Receiver<String>,
}
static BACKEND: Mutex<Option<Owned>> = Mutex::new(None);

pub fn log(message: &str) {
    if let Some(dir) = std::env::var_os("LOCALAPPDATA") {
        let dir = Path::new(&dir).join("Chirp").join("logs");
        let _ = std::fs::create_dir_all(&dir);
        if let Ok(mut file) = OpenOptions::new()
            .create(true)
            .append(true)
            .open(dir.join("desktop.log"))
        {
            let _ = writeln!(file, "{:?} {}", SystemTime::now(), message);
        }
    }
}

pub fn alert(message: &str) {
    log(message);
    #[link(name = "user32")]
    extern "system" {
        fn MessageBoxW(hwnd: isize, text: *const u16, title: *const u16, flags: u32) -> i32;
    }
    let text: Vec<u16> = message.encode_utf16().chain([0]).collect();
    let title: Vec<u16> = "Chirp".encode_utf16().chain([0]).collect();
    unsafe {
        MessageBoxW(0, text.as_ptr(), title.as_ptr(), 0x10030);
    }
}

impl Owned {
    fn terminate(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }

    fn quit(&mut self) -> bool {
        if matches!(self.child.try_wait(), Ok(Some(_))) {
            return true;
        }
        if let Some(input) = self.child.stdin.as_mut() {
            let _ = input.write_all(b"quit\n");
        }
        match self.replies.recv_timeout(Duration::from_secs(4)) {
            Ok(line) if line == "busy" => return false,
            Ok(line) if line == "closing" => log("Backend accepted shutdown"),
            _ => {
                if matches!(self.child.try_wait(), Ok(Some(_))) {
                    return true;
                }
                log("No shutdown acknowledgement, preserving possible recording");
                return false;
            }
        }
        for _ in 0..80 {
            if matches!(self.child.try_wait(), Ok(Some(_))) {
                log("Backend exited gracefully");
                return true;
            }
            thread::sleep(Duration::from_millis(100));
        }
        log("Idle backend timed out during exit, terminating owned child");
        self.terminate();
        true
    }
}

pub fn shutdown() -> bool {
    let mut state = BACKEND.lock().unwrap();
    if let Some(backend) = state.as_mut() {
        if !backend.quit() {
            return false;
        }
    }
    *state = None;
    true
}

pub fn alive() -> bool {
    cfg!(debug_assertions)
        || BACKEND
            .lock()
            .unwrap()
            .as_mut()
            .is_some_and(|b| matches!(b.child.try_wait(), Ok(None)))
}

pub fn launch(dir: &Path) -> Result<(), String> {
    let exe = dir.join("resources/backend/chirp-backend.exe");
    if !exe.is_file() {
        return Err(format!("Missing {}. Reinstall Chirp.", exe.display()));
    }
    let probe = TcpListener::bind("127.0.0.1:8765")
        .map_err(|_|"Port 8765 is in use. Close the previous backend or the application using that port and reopen Chirp.")?;
    drop(probe);
    let mut child = Command::new(&exe)
        .arg("--desktop")
        .current_dir(exe.parent().unwrap())
        .creation_flags(0x08000000)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .map_err(|e| format!("Cannot start Chirp backend: {e}"))?;
    let out = child.stdout.take().unwrap();
    let (tx, rx) = mpsc::channel();
    thread::spawn(move || {
        for line in BufReader::new(out).lines().map_while(Result::ok) {
            if tx.send(line).is_err() {
                break;
            }
        }
    });
    let mut owned = Owned { child, replies: rx };
    let pid = owned.child.id();
    log(&format!("Started backend PID {pid}"));
    let ready = tauri::async_runtime::block_on(async {
        let client = reqwest::Client::builder()
            .no_proxy()
            .redirect(reqwest::redirect::Policy::none())
            .timeout(Duration::from_secs(1))
            .build()
            .map_err(|e| e.to_string())?;
        let start = Instant::now();
        while start.elapsed() < Duration::from_secs(45) {
            if let Ok(Some(code)) = owned.child.try_wait() {
                return Err(format!("Backend exited ({code}). Check %LOCALAPPDATA%\\Chirp\\.env and the backend installation."));
            }
            if let Ok(response) = client.get("http://127.0.0.1:8765/health").send().await {
                if let Ok(json) = response.json::<serde_json::Value>().await {
                    if json["pid"] == pid && json["status"] == "running" {
                        return Ok(());
                    }
                }
                return Err(
                    "Another service responded on port 8765. Close it and reopen Chirp.".into(),
                );
            }
            thread::sleep(Duration::from_millis(200));
        }
        Err("The backend did not become ready in 45 seconds. Check the Chirp installation.".into())
    });
    if let Err(error) = ready {
        owned.terminate();
        return Err(error);
    }
    *BACKEND.lock().unwrap() = Some(owned);
    log("Backend health verified");
    Ok(())
}
