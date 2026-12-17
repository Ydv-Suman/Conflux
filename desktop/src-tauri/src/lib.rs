mod document;
mod file_tree;
mod repository;
mod storage;
mod terminal;
mod workspace;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(repository::RepositoryState::default())
        .manage(terminal::TerminalState::default())
        .invoke_handler(tauri::generate_handler![
            document::document_load,
            document::document_save,
            repository::download::download_repository,
            file_tree::file_tree_snapshot,
            file_tree::agent_repository_context,
            file_tree::file_tree_baseline,
            file_tree::file_tree_load,
            file_tree::file_tree_save,
            file_tree::file_tree_apply,
            file_tree::file_tree_content,
            repository::changes::repository_changes,
            repository::changes::repository_file_diff,
            repository::connect_repository,
            repository::worktree::create_worktree,
            repository::inspect_repository,
            repository::repository_metadata,
            repository::restore_repository,
            repository::files::read_repository_file,
            repository::files::write_repository_file,
            workspace::remember_open_file,
            workspace::save_last_workspace,
            workspace::load_last_workspace,
            terminal::terminal_spawn,
            terminal::terminal_write,
            terminal::terminal_resize,
            terminal::terminal_kill,
        ])
        .run(tauri::generate_context!())
        .expect("failed to run Conflux");
}
