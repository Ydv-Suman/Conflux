import { useEffect, useRef } from 'react';
import { Terminal } from '@xterm/xterm';
import { FitAddon } from '@xterm/addon-fit';
import { invoke } from '@tauri-apps/api/core';
import { listen, type UnlistenFn } from '@tauri-apps/api/event';
import '@xterm/xterm/css/xterm.css';

let idCounter = 0;

export function AgentTerminal({ command, args, cwd, env, isolateAuth = false, active = true, onExit, onError }: {
  command: string;
  args?: string[];
  cwd?: string;
  env?: Record<string, string>;
  isolateAuth?: boolean;
  active?: boolean;
  onExit?: () => void;
  onError?: (message: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const terminalRef = useRef<Terminal | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const activeRef = useRef(active);
  activeRef.current = active;
  const onExitRef = useRef(onExit);
  onExitRef.current = onExit;
  const onErrorRef = useRef(onError);
  onErrorRef.current = onError;

  // Stable identity: only re-spawn when command actually changes
  const argsKey = args?.join('\0') ?? '';
  const envRef = useRef(env);
  envRef.current = env;

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const id = `term-${Date.now()}-${idCounter++}`;
    const spawnArgs = args ?? [];

    const term = new Terminal({
      fontSize: 13,
      fontFamily: "'SF Mono', 'Fira Code', 'Cascadia Code', Menlo, monospace",
      theme: {
        background: '#1a1b1e',
        foreground: '#e0e0e0',
        cursor: '#f0f0f0',
        selectionBackground: '#3a3d41',
        black: '#1a1b1e',
        red: '#f44747',
        green: '#6a9955',
        yellow: '#d7ba7d',
        blue: '#569cd6',
        magenta: '#c586c0',
        cyan: '#4ec9b0',
        white: '#e0e0e0',
      },
      cursorBlink: true,
      scrollback: 5000,
      allowProposedApi: true,
    });

    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(el);
    fit.fit();
    terminalRef.current = term;
    fitRef.current = fit;

    let disposed = false;
    let spawned = false;
    let unlistenOutput: UnlistenFn | null = null;
    let unlistenExit: UnlistenFn | null = null;

    const setup = async () => {
      try {
        const outputListener = await listen<{ id: string; data: string }>('terminal-output', (event) => {
          if (!disposed && event.payload.id === id) term.write(event.payload.data);
        });
        if (disposed) { outputListener(); return; }
        unlistenOutput = outputListener;
        const exitListener = await listen<{ id: string; code: number | null }>('terminal-exit', (event) => {
          if (!disposed && event.payload.id === id) {
            spawned = false;
            const code = event.payload.code;
            term.write(`\r\n\x1b[90m[Process exited${code === null ? '' : ` · code ${code}`}]\x1b[0m\r\n`);
            onExitRef.current?.();
          }
        });
        if (disposed) { exitListener(); return; }
        unlistenExit = exitListener;
        await invoke('terminal_spawn', { id, command, args: spawnArgs, cwd, env: envRef.current, isolateAuth });
        if (disposed) { await invoke('terminal_kill', { id }); return; }
        spawned = true;
        fit.fit();
        await invoke('terminal_resize', { id, cols: term.cols, rows: term.rows }).catch(() => {});
        if (activeRef.current) term.focus();
      } catch (error) {
        if (disposed) return;
        const message = error instanceof Error ? error.message : String(error);
        term.write(`\r\n\x1b[31mCould not start ${command}: ${message}\x1b[0m\r\n`);
        onErrorRef.current?.(message);
      }
    };

    term.onData((data) => {
      if (spawned) invoke('terminal_write', { id, data }).catch(() => {});
    });

    const resizeObserver = new ResizeObserver(() => {
      fit.fit();
      const { cols, rows } = term;
      if (spawned) invoke('terminal_resize', { id, cols, rows }).catch(() => {});
    });
    resizeObserver.observe(el);

    void setup();

    return () => {
      disposed = true;
      resizeObserver.disconnect();
      unlistenOutput?.();
      unlistenExit?.();
      term.dispose();
      terminalRef.current = null;
      fitRef.current = null;
      void invoke('terminal_kill', { id }).catch(() => {});
    };
  }, [command, argsKey, cwd, isolateAuth]);

  useEffect(() => {
    if (!active) return;
    const frame = requestAnimationFrame(() => {
      fitRef.current?.fit();
      terminalRef.current?.focus();
    });
    return () => cancelAnimationFrame(frame);
  }, [active]);

  return <div ref={containerRef} className="w-full h-full min-h-[200px]" />;
}
