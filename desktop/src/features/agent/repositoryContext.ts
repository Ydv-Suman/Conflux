import { invoke } from '@tauri-apps/api/core';
import type { RunInputFile } from './api';

export async function captureRepositoryContext(root: string): Promise<RunInputFile[]> {
  const files = await invoke<Array<{ path: string; content: string }>>('agent_repository_context', { root });
  if (!files.length) throw new Error('The repository has no eligible text files for this run.');
  return Promise.all(files.map(async (file) => {
    const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(file.content));
    const hash = Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('');
    return { ...file, hash };
  }));
}
