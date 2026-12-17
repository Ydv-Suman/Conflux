import { useState } from 'react';

export type AgentConnection = {
  id: string;
  provider: string;
  name: string;
  model: string;
  connected: boolean;
};

// --- Encrypted key storage (Web Crypto AES-GCM, session-scoped) ---

let sessionKey: CryptoKey | null = null;

async function getSessionKey(): Promise<CryptoKey> {
  if (sessionKey) return sessionKey;
  sessionKey = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
  return sessionKey;
}

export async function storeAgentKey(connectionId: string, apiKey: string): Promise<void> {
  const key = await getSessionKey();
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encoded = new TextEncoder().encode(apiKey);
  const ciphertext = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, encoded);
  const payload = { iv: Array.from(iv), data: Array.from(new Uint8Array(ciphertext)) };
  sessionStorage.setItem(`agent-key-${connectionId}`, JSON.stringify(payload));
}

export async function readAgentKey(connectionId: string): Promise<string | null> {
  const raw = sessionStorage.getItem(`agent-key-${connectionId}`);
  if (!raw) return null;
  try {
    const { iv, data } = JSON.parse(raw);
    const key = await getSessionKey();
    const decrypted = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: new Uint8Array(iv) }, key, new Uint8Array(data));
    return new TextDecoder().decode(decrypted);
  } catch { return null; }
}

export function removeAgentKey(connectionId: string): void {
  sessionStorage.removeItem(`agent-key-${connectionId}`);
}

const PROVIDERS = [
  { id: 'anthropic', name: 'Anthropic', models: ['claude-sonnet-4-6', 'claude-opus-4-6', 'claude-haiku-4-5'] },
  { id: 'openai', name: 'OpenAI', models: ['gpt-4o', 'gpt-4o-mini', 'o3', 'o4-mini'] },
  { id: 'google', name: 'Google', models: ['gemini-2.5-pro', 'gemini-2.5-flash'] },
  { id: 'codex', name: 'Codex (Built-in)', models: ['codex-1'] },
];

const STORAGE_KEY = 'conflux-agent-connections';

export const loadConnections = (): AgentConnection[] => {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch { return []; }
};

export const saveConnections = (connections: AgentConnection[]) => {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(connections));
};

export function AddAgentForm({ onAdd, onCancel }: {
  onAdd: (connection: AgentConnection) => void;
  onCancel: () => void;
}) {
  const [provider, setProvider] = useState('');
  const [model, setModel] = useState('');
  const [name, setName] = useState('');
  const [apiKey, setApiKey] = useState('');
  const [error, setError] = useState<string | null>(null);

  const selectedProvider = PROVIDERS.find((p) => p.id === provider);

  const submit = () => {
    if (!provider || !name.trim()) return;
    if (provider !== 'codex' && !apiKey.trim()) {
      setError('API key is required');
      return;
    }

    const connection: AgentConnection = {
      id: `${provider}-${Date.now()}`,
      provider,
      name: name.trim(),
      model: model || selectedProvider?.models[0] || '',
      connected: true,
    };

    if (apiKey.trim()) {
      void storeAgentKey(connection.id, apiKey.trim());
    }

    onAdd(connection);
  };

  return <div className="space-y-3">
    <h4 className="m-0 text-sm font-semibold">Connect AI Agent</h4>

    <div>
      <label className="block text-xs font-medium mb-1" htmlFor="agent-provider">Provider</label>
      <select
        id="agent-provider"
        className="w-full rounded border border-[#c7c5bd] bg-white px-2.5 py-1.5 text-sm outline-none focus:border-[#6d716b]"
        value={provider}
        onChange={(e) => { setProvider(e.target.value); setModel(''); setName(PROVIDERS.find(p => p.id === e.target.value)?.name ?? ''); }}
      >
        <option value="">Select provider…</option>
        {PROVIDERS.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
    </div>

    {selectedProvider && <div>
      <label className="block text-xs font-medium mb-1" htmlFor="agent-model">Model</label>
      <select
        id="agent-model"
        className="w-full rounded border border-[#c7c5bd] bg-white px-2.5 py-1.5 text-sm outline-none focus:border-[#6d716b]"
        value={model || selectedProvider.models[0]}
        onChange={(e) => setModel(e.target.value)}
      >
        {selectedProvider.models.map((m) => <option key={m} value={m}>{m}</option>)}
      </select>
    </div>}

    <div>
      <label className="block text-xs font-medium mb-1" htmlFor="agent-name">Display name</label>
      <input
        id="agent-name"
        type="text"
        className="w-full rounded border border-[#c7c5bd] bg-white px-2.5 py-1.5 text-sm outline-none focus:border-[#6d716b]"
        value={name}
        onChange={(e) => setName(e.target.value)}
        maxLength={100}
      />
    </div>

    {provider && provider !== 'codex' && <div>
      <label className="block text-xs font-medium mb-1" htmlFor="agent-key">API Key</label>
      <input
        id="agent-key"
        type="password"
        className="w-full rounded border border-[#c7c5bd] bg-white px-2.5 py-1.5 text-sm font-mono outline-none focus:border-[#6d716b]"
        placeholder={provider === 'anthropic' ? 'sk-ant-…' : provider === 'openai' ? 'sk-…' : 'API key'}
        value={apiKey}
        onChange={(e) => setApiKey(e.target.value)}
      />
      <p className="text-[10px] text-[#6d716b] mt-1">Encrypted locally in this session only. Not sent to Conflux servers.</p>
    </div>}

    {error && <p className="text-xs text-red-600 m-0" role="alert">{error}</p>}

    <div className="flex gap-2 justify-end pt-1">
      <button type="button" className="neutral-button text-xs" onClick={onCancel}>Cancel</button>
      <button type="button" className="neutral-button-filled text-xs" disabled={!provider || !name.trim() || (provider !== 'codex' && !apiKey.trim())} onClick={submit}>
        Connect
      </button>
    </div>
  </div>;
}

const PROVIDER_ICONS: Record<string, string> = {
  anthropic: '◈',
  openai: '◉',
  google: '◎',
  codex: '⚙',
};

export function AgentConnectionList({ connections, onSelect, onAdd, onRemove }: {
  connections: AgentConnection[];
  onSelect: (connection: AgentConnection) => void;
  onAdd: () => void;
  onRemove: (id: string) => void;
}) {
  return <div>
    <div className="flex items-center justify-between mb-3">
      <h4 className="m-0 text-sm font-semibold">AI Agents</h4>
      <button
        type="button"
        className="flex items-center justify-center size-6 rounded border border-[#c7c5bd] bg-white hover:bg-[#e8e6df] transition-colors text-sm"
        title="Add agent"
        aria-label="Add agent"
        onClick={onAdd}
      >+</button>
    </div>

    {connections.length === 0 && (
      <div className="text-center py-8">
        <p className="text-xs text-[#6d716b] mb-3">No agents connected yet.</p>
        <button type="button" className="neutral-button-filled text-xs" onClick={onAdd}>
          Connect your first agent
        </button>
      </div>
    )}

    <div className="space-y-1.5">
      {connections.map((conn) => (
        <div
          key={conn.id}
          className="flex items-center gap-2 rounded-lg border border-[#d8d6ce] bg-white p-2.5 hover:border-[#6d716b] transition-colors cursor-pointer group"
          onClick={() => onSelect(conn)}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => e.key === 'Enter' && onSelect(conn)}
        >
          <span className="flex items-center justify-center size-8 rounded-lg bg-[#f0eee7] text-base shrink-0" aria-hidden="true">
            {PROVIDER_ICONS[conn.provider] ?? '●'}
          </span>
          <div className="min-w-0 flex-1">
            <strong className="text-sm block truncate">{conn.name}</strong>
            <span className="text-[10px] text-[#6d716b] block">{conn.model}</span>
          </div>
          <button
            type="button"
            className="opacity-0 group-hover:opacity-100 text-[#6d716b] hover:text-red-600 text-xs transition-opacity shrink-0 px-1"
            title="Remove"
            aria-label={`Remove ${conn.name}`}
            onClick={(e) => { e.stopPropagation(); onRemove(conn.id); }}
          >×</button>
        </div>
      ))}
    </div>
  </div>;
}
