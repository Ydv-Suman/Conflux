use super::{safe_path, snapshot};
use serde::Serialize;
use std::{fs, io::Read, path::Path};

const MAX_FILE_BYTES: u64 = 2 * 1024 * 1024;
const MAX_CONTEXT_BYTES: usize = 20 * 1024 * 1024;

#[derive(Serialize)]
pub struct ContextFile {
    pub path: String,
    pub content: String,
}

pub(super) fn capture(root: &Path) -> Result<Vec<ContextFile>, String> {
    let mut entries = snapshot(root)?;
    entries.sort_by(|a, b| a.path.cmp(&b.path));
    let mut files = Vec::new();
    let mut total = 0;
    for entry in entries.into_iter().filter(|entry| entry.kind == "FILE") {
        let path = safe_path(root, &entry.path)?;
        let mut bytes = Vec::new();
        fs::File::open(&path)
            .map_err(|_| format!("Could not read {}. Retry after saving your repository.", entry.path))?
            .take(MAX_FILE_BYTES + 1)
            .read_to_end(&mut bytes)
            .map_err(|e| e.to_string())?;
        if bytes.len() as u64 > MAX_FILE_BYTES || bytes.contains(&0) {
            continue;
        }
        let Ok(content) = String::from_utf8(bytes) else { continue };
        total += content.len();
        if total > MAX_CONTEXT_BYTES {
            return Err("Repository text exceeds the 20 MB run context limit.".into());
        }
        files.push(ContextFile { path: entry.path, content });
    }
    Ok(files)
}
