use std::sync::Mutex;

use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    AppHandle, Manager, PhysicalPosition, RunEvent, WindowEvent,
};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};
use tauri_plugin_shell::process::CommandChild;

struct Backend(Mutex<Option<CommandChild>>);

fn toggle_search(app: &AppHandle) {
    let Some(win) = app.get_webview_window("search") else { return };
    if win.is_visible().unwrap_or(false) {
        let _ = win.hide();
    } else {
        let _ = win.center();
        let _ = win.show();
        let _ = win.set_focus();
    }
}

fn show_card(app: &AppHandle) {
    if let Some(win) = app.get_webview_window("card") {
        let _ = win.show();
        let _ = win.set_focus();
    }
}

fn build_tray(app: &AppHandle) -> tauri::Result<()> {
    let search = MenuItem::with_id(app, "search", "Search  (Ctrl+Shift+M)", true, None::<&str>)?;
    let show = MenuItem::with_id(app, "show", "Show player", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&search, &show, &quit])?;

    TrayIconBuilder::new()
        .icon(app.default_window_icon().unwrap().clone())
        .tooltip("Musonal")
        .menu(&menu)
        .show_menu_on_left_click(false) // left click = show player, right click = menu
        .on_menu_event(|app, event| match event.id.as_ref() {
            "search" => toggle_search(app),
            "show" => show_card(app),
            "quit" => app.exit(0), // triggers RunEvent::Exit -> stop_backend
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                show_card(tray.app_handle());
            }
        })
        .build(app)?;
    Ok(())
}

// release builds only: in `tauri dev` you keep running `uv run app/app.py` yourself
#[cfg(not(debug_assertions))]
fn start_backend(app: &AppHandle) {
    use tauri_plugin_shell::{process::CommandEvent, ShellExt};

    let (mut rx, child) = match app
        .shell()
        .sidecar("backend")
        .map(|c| c.args(["--watch-stdin"]))
        .and_then(|c| c.spawn())
    {
        Ok(v) => v,
        Err(e) => {
            eprintln!("failed to start backend: {e}");
            return;
        }
    };
    *app.state::<Backend>().0.lock().unwrap() = Some(child);

    // must drain the output, or the child can block once its stdout pipe fills up
    tauri::async_runtime::spawn(async move {
        while let Some(event) = rx.recv().await {
            if let CommandEvent::Stdout(line) | CommandEvent::Stderr(line) = event {
                eprintln!("[backend] {}", String::from_utf8_lossy(&line).trim_end());
            }
        }
    });
}

fn stop_backend(app: &AppHandle) {
    let Some(child) = app.state::<Backend>().0.lock().unwrap().take() else { return };

    // PyInstaller --onefile runs the real server as a child of its launcher process,
    // so kill the whole process tree, not just the launcher
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        let _ = std::process::Command::new("taskkill")
            .args(["/PID", &child.pid().to_string(), "/T", "/F"])
            .creation_flags(0x0800_0000) // CREATE_NO_WINDOW
            .status();
    }
    let _ = child.kill();
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let shortcut = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::SHIFT), Code::KeyM);

    let app = tauri::Builder::default()
        .manage(Backend(Mutex::new(None)))
        .plugin(tauri_plugin_shell::init())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(move |app, sc, event| {
                    if sc == &shortcut && event.state() == ShortcutState::Pressed {
                        toggle_search(app);
                    }
                })
                .build(),
        )
        .on_window_event(|window, event| {
            if window.label() != "card" {
                return;
            }
            match event {
                // Alt+F4 just hides the player (music keeps playing); quit from the tray
                WindowEvent::CloseRequested { api, .. } => {
                    api.prevent_close();
                    let _ = window.hide();
                }
                // keep the card inside the screen it's currently on
                WindowEvent::Moved(pos) => {
                    if window.is_minimized().unwrap_or(false) {
                        return;
                    }
                    let Ok(Some(mon)) = window.current_monitor() else { return };
                    let Ok(size) = window.outer_size() else { return };

                    let mp = mon.position();
                    let ms = mon.size();
                    let min_x = mp.x;
                    let min_y = mp.y;
                    let max_x = (mp.x + ms.width as i32 - size.width as i32).max(min_x);
                    let max_y = (mp.y + ms.height as i32 - size.height as i32).max(min_y);

                    let x = pos.x.clamp(min_x, max_x);
                    let y = pos.y.clamp(min_y, max_y);
                    if x != pos.x || y != pos.y {
                        let _ = window.set_position(PhysicalPosition::new(x, y));
                    }
                }
                _ => {}
            }
        })
        .setup(move |app| {
            build_tray(app.handle())?;

            #[cfg(not(debug_assertions))]
            start_backend(app.handle());

            // don't crash if another app already owns the shortcut
            if let Err(e) = app.global_shortcut().register(shortcut) {
                eprintln!("failed to register shortcut: {e}");
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building tauri app");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            stop_backend(handle);
        }
    });
}