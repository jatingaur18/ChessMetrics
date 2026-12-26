#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader};
use std::os::windows::process::CommandExt;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};

struct Sidecar(Mutex<Child>);

fn main() {
    let app = tauri::Builder::default()
        .setup(|app| {
            let root = app.path().resource_dir()?.join("runtime");
            let mut child = Command::new(root.join("python.exe"))
                .args(["-I", "-B", "-u", "-m", "desktop.server", "--stdio"])
                .creation_flags(0x08000000)
                .stdin(Stdio::piped()).stdout(Stdio::piped()).spawn()?;
            let mut address = String::new();
            BufReader::new(child.stdout.take().unwrap()).read_line(&mut address)?;
            let url: tauri::Url = address.trim().parse()?;
            if url.scheme() != "http" || url.host_str() != Some("127.0.0.1") {
                return Err("Invalid desktop service address".into());
            }
            let origin = url.origin();
            app.manage(Sidecar(Mutex::new(child)));
            WebviewWindowBuilder::new(app, "workbench", WebviewUrl::External(url))
                .title("ChessMetrics").inner_size(1320.0, 850.0).min_inner_size(780.0, 520.0)
                .on_navigation(move |destination| destination.origin() == origin)
                .build()?;
            Ok(())
        })
        .build(tauri::generate_context!()).expect("Failed to start ChessMetrics");
    app.run(|app, event| {
        if let tauri::RunEvent::Exit = event {
            if let Some(service) = app.try_state::<Sidecar>() {
                if let Ok(mut child) = service.0.lock() {
                    drop(child.stdin.take());
                    let _ = child.kill();
                    let _ = child.wait();
                }
            }
        }
    });
}
