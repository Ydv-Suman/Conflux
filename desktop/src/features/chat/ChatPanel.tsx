import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { PanelHeader } from '../../components/PanelHeader';
import { getMessages, sendMessage, updateReadPosition, acknowledgeUrgent, type ChatMessage } from './api';
import { useChatSocket } from './useChatSocket';

export function ChatPanel({ teamId, currentUserId, members, focusMessageId, onClose }: {
  teamId: string;
  currentUserId: string;
  members: { userId: string; username: string }[];
  focusMessageId?: string | null;
  onClose: () => void;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [text, setText] = useState('');
  const [urgent, setUrgent] = useState(false);
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const [atBottom, setAtBottom] = useState(true);
  const [hasOlder, setHasOlder] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [olderError, setOlderError] = useState(false);
  const pendingScrollHeight = useRef<number | null>(null);
  const activeTeamId = useRef(teamId);
  activeTeamId.current = teamId;
  const orderedMessages = [...messages].sort((a, b) => a.sequence - b.sequence);

  const memberMap = useRef(new Map<string, string>());
  memberMap.current = new Map(members.map(m => [m.userId, m.username]));

  const displayName = (senderId: string) =>
    memberMap.current.get(senderId) ?? senderId.slice(0, 8);

  // Load history
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setMessages([]);
    setHasOlder(false);
    setLoadingOlder(false);
    setOlderError(false);
    setAtBottom(true);
    pendingScrollHeight.current = null;
    getMessages(teamId)
      .then(msgs => {
        if (cancelled) return;
        setMessages(current => {
          const byId = new Map([...msgs, ...current.filter(message => message.teamId === teamId)]
            .map(message => [message.id, message]));
          return [...byId.values()];
        });
        setHasOlder(msgs.length === 50);
        // Mark read up to latest
        if (msgs.length) {
          const max = Math.max(...msgs.map(m => m.sequence));
          void updateReadPosition(teamId, max).catch(() => {});
        }
      })
      .catch(() => { if (!cancelled) setError('Failed to load messages'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [teamId]);

  // Live messages
  const handleLive = useCallback((msg: ChatMessage) => {
    if (msg.teamId !== teamId) return;
    setMessages(prev => {
      if (prev.some(m => m.id === msg.id)) return prev;
      return [...prev, msg];
    });
    void updateReadPosition(teamId, msg.sequence).catch(() => {});
  }, [teamId]);

  useChatSocket(teamId, handleLive);

  const loadOlder = async () => {
    if (loadingOlder || !hasOlder || !messages.length) return;
    const requestedTeamId = teamId;
    setLoadingOlder(true);
    setOlderError(false);
    setAtBottom(false);
    try {
      const oldestSequence = Math.min(...messages.map(message => message.sequence));
      const older = await getMessages(teamId, oldestSequence);
      if (activeTeamId.current !== requestedTeamId) return;
      pendingScrollHeight.current = listRef.current?.scrollHeight ?? null;
      setHasOlder(older.length === 50);
      setMessages(current => {
        const byId = new Map([...current, ...older].map(message => [message.id, message]));
        return [...byId.values()];
      });
    } catch {
      if (activeTeamId.current !== requestedTeamId) return;
      pendingScrollHeight.current = null;
      setOlderError(true);
    } finally {
      if (activeTeamId.current === requestedTeamId) setLoadingOlder(false);
    }
  };

  useLayoutEffect(() => {
    if (pendingScrollHeight.current === null || !listRef.current) return;
    listRef.current.scrollTop += listRef.current.scrollHeight - pendingScrollHeight.current;
    pendingScrollHeight.current = null;
  }, [messages]);

  // Auto-scroll
  useEffect(() => {
    if (atBottom) bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, atBottom]);

  useEffect(() => {
    if (!focusMessageId) return;
    listRef.current?.querySelector<HTMLElement>(`[data-message-id="${focusMessageId}"]`)
      ?.scrollIntoView({ block: 'center' });
  }, [focusMessageId, messages]);

  const handleScroll = () => {
    const el = listRef.current;
    if (!el) return;
    setAtBottom(el.scrollHeight - el.scrollTop - el.clientHeight < 40);
  };

  const handleSend = async () => {
    const trimmed = text.trim();
    if (!trimmed || sending) return;
    if (urgent && !window.confirm('Send as urgent? This will interrupt teammates in the editor.')) return;
    setSending(true);
    setSendError(null);
    try {
      const msg = await sendMessage(teamId, trimmed, urgent);
      setMessages(prev => prev.some(m => m.id === msg.id) ? prev : [...prev, msg]);
      setText('');
      setUrgent(false);
    } catch {
      setSendError('Failed to send message. Your draft is still here.');
    } finally {
      setSending(false);
    }
  };

  const handleAck = async (msg: ChatMessage) => {
    try {
      await acknowledgeUrgent(teamId, msg.id);
      setMessages(prev => prev.map(m =>
        m.id === msg.id
          ? { ...m, acknowledgements: [...m.acknowledgements, { userId: currentUserId, acknowledgedAt: new Date().toISOString() }] }
          : m,
      ));
    } catch { /* ignore */ }
  };

  const formatTime = (iso: string) => {
    const d = new Date(iso);
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  };
  const formatDate = (iso: string) => new Intl.DateTimeFormat('en-US', {
    month: 'short', day: 'numeric', year: 'numeric',
  }).format(new Date(iso));

  return <div className="flex h-full flex-col">
    <div className="p-3">
      <PanelHeader title="Team Chat" onClose={onClose} />
    </div>

    <div
      ref={listRef}
      className="flex-1 overflow-y-auto px-3 pb-2"
      onScroll={handleScroll}
    >
      {loading && <p className="py-4 text-center text-xs text-[#6d716b]">Loading messages...</p>}
      {!loading && error && <p className="py-4 text-center text-xs text-red-600">{error}</p>}
      {!loading && !error && !messages.length && <p className="py-8 text-center text-xs text-[#6d716b]">No messages yet. Start the conversation.</p>}
      {!loading && !error && hasOlder && <button type="button" className="mx-auto mb-3 block text-xs font-medium text-[#6d716b] underline" disabled={loadingOlder} onClick={() => void loadOlder()}>{loadingOlder ? 'Loading…' : 'Load older messages'}</button>}
      {olderError && <p className="mb-3 text-center text-xs text-red-600" role="alert">Could not load older messages. Try again.</p>}

      {orderedMessages.map((msg, index) => {
        const isOwn = msg.senderId === currentUserId;
        const acked = msg.urgent && msg.acknowledgements.some(a => a.userId === currentUserId);
        const date = new Date(msg.createdAt).toDateString();
        const previousDate = index > 0 ? new Date(orderedMessages[index - 1].createdAt).toDateString() : null;
        return <div key={msg.id}>
          {date !== previousDate && <div className="my-4 flex items-center gap-2 text-center text-xs font-medium text-[#6d716b]" role="separator" aria-label={formatDate(msg.createdAt)}><span className="h-px flex-1 bg-[#d8d6ce]" /><span>{formatDate(msg.createdAt)}</span><span className="h-px flex-1 bg-[#d8d6ce]" /></div>}
          <div data-message-id={msg.id} className={`mb-2 flex ${isOwn ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-[85%] rounded-lg px-3 py-2 text-sm ${isOwn ? 'bg-[#1d211e] text-white' : 'bg-[#e8e6df] text-[#1d211e]'} ${msg.urgent ? 'border-l-2 border-orange-400' : ''}`}>
              {!isOwn && <div className="mb-0.5 text-[10px] font-medium opacity-60">{displayName(msg.senderId)}</div>}
              {msg.urgent && <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-orange-500">Urgent</div>}
              <div className="whitespace-pre-wrap break-words">{msg.text}</div>
              <div className="mt-1 flex items-center gap-2">
                <span className="text-[10px] opacity-50">{formatTime(msg.createdAt)}</span>
                {msg.urgent && !isOwn && !acked && (
                  <button
                    type="button"
                    className="text-[10px] font-medium text-orange-500 hover:text-orange-600"
                    onClick={() => void handleAck(msg)}
                  >
                    Acknowledge
                  </button>
                )}
                {msg.urgent && acked && <span className="text-[10px] text-green-600">Acknowledged</span>}
              </div>
            </div>
          </div>
        </div>;
      })}
      <div ref={bottomRef} />
    </div>

    <div className="border-t border-[#d8d6ce] p-3">
      {sendError && <p className="mb-2 text-xs text-red-600" role="alert">{sendError}</p>}
      <div className="flex gap-2">
        <input
          type="text"
          className="min-w-0 flex-1 rounded-lg border border-[#c7c5bd] bg-white px-3 py-2 text-sm outline-none focus:border-[#598573]"
          placeholder="Type a message..."
          value={text}
          onChange={e => setText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void handleSend(); } }}
          disabled={sending}
        />
        <button
          type="button"
          className="shrink-0 rounded-lg bg-[#1d211e] px-3 py-2 text-sm text-white disabled:opacity-40"
          disabled={!text.trim() || sending}
          onClick={() => void handleSend()}
        >
          Send
        </button>
      </div>
      <label className="mt-2 inline-flex cursor-pointer items-center gap-2 text-xs text-[#4d514b]">
        <input
          type="checkbox"
          checked={urgent}
          onChange={event => setUrgent(event.target.checked)}
          disabled={sending}
          className="accent-orange-500"
        />
        Urgent
      </label>
    </div>
  </div>;
}
