use portable_pty::{native_pty_system, ChildKiller, CommandBuilder, MasterPty, PtySize};
use std::collections::HashMap;
use std::io::{Read, Write};
use std::sync::Mutex;
use tauri::{AppHandle, Emitter, Manager, State};
use std::{fs, path::PathBuf, process::{Command, Stdio}, time::{Duration, Instant, SystemTime, UNIX_EPOCH}};

pub struct TerminalState {
    sessions: Mutex<HashMap<String, TerminalSession>>,
}

struct TerminalSession {
    writer: Box<dyn Write + Send>,
    master: Box<dyn MasterPty + Send>,
    killer: Box<dyn ChildKiller + Send + Sync>,
}

struct AuthDirectory(PathBuf);

impl AuthDirectory {
    fn create() -> Result<Self, String> {
        static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
        let nonce = SystemTime::now().duration_since(UNIX_EPOCH).map_err(|e| e.to_string())?.as_nanos();
        let path = std::env::temp_dir().join(format!("conflux-cli-auth-{}-{nonce}-{}", std::process::id(), NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed)));
        fs::create_dir(&path).map_err(|e| e.to_string())?;
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            fs::set_permissions(&path, fs::Permissions::from_mode(0o700)).map_err(|e| e.to_string())?;
        }
        Ok(Self(path))
    }
}

impl Drop for AuthDirectory {
    fn drop(&mut self) { let _ = fs::remove_dir_all(&self.0); }
}

fn prepare_codex_auth(command: &str, key: &str) -> Result<AuthDirectory, String> {
    let directory = AuthDirectory::create()?;
    let mut child = Command::new(command)
        .args(["login", "--with-api-key"])
        .env("CODEX_HOME", &directory.0)
        .stdin(Stdio::piped()).stdout(Stdio::null()).stderr(Stdio::null())
        .spawn().map_err(|_| "Could not start Codex. Check that Codex CLI is installed.".to_string())?;
    if let Some(mut input) = child.stdin.take() {
        if input.write_all(key.as_bytes()).is_err() {
            let _ = child.kill(); let _ = child.wait();
            return Err("Could not initialize shared Codex authentication.".into());
        }
    }
    let deadline = Instant::now() + Duration::from_secs(10);
    loop {
        match child.try_wait().map_err(|e| e.to_string())? {
            Some(status) if status.success() => return Ok(directory),
            Some(_) => return Err("Codex could not load the shared API key. Check the shared agent configuration.".into()),
            None if Instant::now() >= deadline => {
                let _ = child.kill(); let _ = child.wait();
                return Err("Codex authentication initialization timed out.".into());
            }
            None => std::thread::sleep(Duration::from_millis(20)),
        }
    }
}

impl Default for TerminalState {
    fn default() -> Self {
        Self {
            sessions: Mutex::new(HashMap::new()),
        }
    }
}

#[derive(serde::Serialize, Clone)]
struct TerminalOutput {
    id: String,
    data: String,
}

#[derive(serde::Serialize, Clone)]
struct TerminalExit {
    id: String,
    code: Option<u32>,
}

#[tauri::command]
pub async fn terminal_spawn(
    app: AppHandle,
    state: State<'_, TerminalState>,
    id: String,
    command: String,
    args: Vec<String>,
    cwd: Option<String>,
    env: Option<std::collections::HashMap<String, String>>,
    isolate_auth: Option<bool>,
) -> Result<(), String> {
    let pty_system = native_pty_system();

    let pair = pty_system
        .openpty(PtySize {
            rows: 24,
            cols: 80,
            pixel_width: 0,
            pixel_height: 0,
        })
        .map_err(|e| e.to_string())?;

    let shell = command == "__conflux_default_shell__";
    let executable = if shell { default_shell() } else { command.clone() };
    let mut cmd = CommandBuilder::new(&executable);
    #[cfg(unix)]
    if shell {
        cmd.arg("-l");
    }
    let isolated = isolate_auth.unwrap_or(false);
    if isolated {
        for name in ["OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_HOME", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDECODE", "GOOGLE_API_KEY", "GEMINI_API_KEY"] {
            cmd.env_remove(name);
        }
    }
    for arg in &args {
        cmd.arg(arg);
    }
    if let Some(ref dir) = cwd {
        cmd.cwd(dir);
    }
    if let Some(ref vars) = env {
        for (k, v) in vars {
            cmd.env(k, v);
        }
    }

    let auth_directory = if isolated && std::path::Path::new(&command).file_name().and_then(|name| name.to_str()) == Some("codex") {
        let key = env.as_ref().and_then(|vars| vars.get("OPENAI_API_KEY"))
            .ok_or("The shared Codex session requires a team API key.")?;
        let directory = prepare_codex_auth(&command, key)?;
        cmd.env("CODEX_HOME", &directory.0);
        cmd.env_remove("OPENAI_API_KEY");
        Some(directory)
    } else { None };

    let mut child = pair.slave.spawn_command(cmd).map_err(|e| e.to_string())?;
    let killer = child.clone_killer();
    drop(pair.slave);

    let writer = pair.master.take_writer().map_err(|e| e.to_string())?;
    let mut reader = pair.master.try_clone_reader().map_err(|e| e.to_string())?;

    let session = TerminalSession {
        writer,
        master: pair.master,
        killer,
    };

    {
        let mut sessions = state.sessions.lock().map_err(|e| e.to_string())?;
        sessions.insert(id.clone(), session);
    }

    let read_id = id.clone();
    let read_app = app.clone();
    std::thread::spawn(move || {
        let mut buf = [0u8; 4096];
        loop {
            match reader.read(&mut buf) {
                Ok(0) => break,
                Ok(n) => {
                    let text = String::from_utf8_lossy(&buf[..n]).to_string();
                    let _ = read_app.emit(
                        "terminal-output",
                        TerminalOutput {
                            id: read_id.clone(),
                            data: text,
                        },
                    );
                }
                Err(_) => break,
            }
        }
        let code = child.wait().ok().map(|status| status.exit_code());
        if let Ok(mut sessions) = read_app.state::<TerminalState>().sessions.lock() {
            sessions.remove(&read_id);
        }
        drop(auth_directory);
        let _ = read_app.emit(
            "terminal-exit",
            TerminalExit {
                id: read_id,
                code,
            },
        );
    });

    Ok(())
}

fn default_shell() -> String {
    #[cfg(target_os = "windows")]
    {
        std::env::var("COMSPEC").unwrap_or_else(|_| "cmd.exe".to_string())
    }
    #[cfg(target_os = "macos")]
    {
        std::env::var("SHELL").unwrap_or_else(|_| "/bin/zsh".to_string())
    }
    #[cfg(all(unix, not(target_os = "macos")))]
    {
        std::env::var("SHELL").unwrap_or_else(|_| "/bin/bash".to_string())
    }
}

#[tauri::command]
pub fn terminal_write(
    state: State<'_, TerminalState>,
    id: String,
    data: String,
) -> Result<(), String> {
    let mut sessions = state.sessions.lock().map_err(|e| e.to_string())?;
    let session = sessions.get_mut(&id).ok_or("Terminal session not found")?;
    session
        .writer
        .write_all(data.as_bytes())
        .map_err(|e| e.to_string())?;
    session.writer.flush().map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
pub fn terminal_resize(
    state: State<'_, TerminalState>,
    id: String,
    cols: u16,
    rows: u16,
) -> Result<(), String> {
    let sessions = state.sessions.lock().map_err(|e| e.to_string())?;
    let session = sessions.get(&id).ok_or("Terminal session not found")?;
    session
        .master
        .resize(PtySize {
            rows,
            cols,
            pixel_width: 0,
            pixel_height: 0,
        })
        .map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
pub fn terminal_kill(state: State<'_, TerminalState>, id: String) -> Result<(), String> {
    let mut sessions = state.sessions.lock().map_err(|e| e.to_string())?;
    if let Some(mut session) = sessions.remove(&id) {
        let _ = session.killer.kill();
    }
    Ok(())
}

#[cfg(all(test, unix))]
mod tests {
    use super::*;
    use std::os::unix::fs::PermissionsExt;

    #[test]
    fn shared_auth_is_private_isolated_and_removed_after_exit() {
        let executable_dir = AuthDirectory::create().unwrap();
        let executable = executable_dir.0.join("codex-fixture");
        fs::write(&executable, "#!/bin/sh\n[ \"$1\" = login ] || exit 1\n[ \"$2\" = --with-api-key ] || exit 1\ncat > \"$CODEX_HOME/auth-fixture\"\n").unwrap();
        fs::set_permissions(&executable, fs::Permissions::from_mode(0o700)).unwrap();
        let first = prepare_codex_auth(executable.to_str().unwrap(), "synthetic-team-one").unwrap();
        let second = prepare_codex_auth(executable.to_str().unwrap(), "synthetic-team-two").unwrap();
        assert_ne!(first.0, second.0);
        assert_eq!(fs::read_to_string(first.0.join("auth-fixture")).unwrap(), "synthetic-team-one");
        assert_eq!(fs::metadata(&first.0).unwrap().permissions().mode() & 0o777, 0o700);
        let path = first.0.clone();
        drop(first);
        assert!(!path.exists());
        assert!(second.0.exists());
    }

    #[test]
    fn failed_auth_is_reported_instead_of_starting_an_unauthenticated_terminal() {
        assert!(prepare_codex_auth("/nonexistent/conflux-codex", "synthetic").is_err());
    }
}
