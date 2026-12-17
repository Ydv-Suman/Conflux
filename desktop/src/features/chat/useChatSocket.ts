import { useEffect, useRef } from 'react';
import { CHAT_WS_URL } from '../../config';
import { getCollaborationToken } from '../auth/session';
import type { ChatMessage } from './api';

/**
 * Minimal STOMP 1.2 client over native WebSocket.
 * Subscribes to /user/topic/team/{teamId} for live messages.
 */
export function useChatSocket(
  teamId: string | null,
  onMessage: (msg: ChatMessage) => void,
) {
  const callbackRef = useRef(onMessage);
  callbackRef.current = onMessage;

  useEffect(() => {
    if (!teamId) return;
    let ws: WebSocket | null = null;
    let cancelled = false;

    const connect = async () => {
      let token: string;
      try { token = await getCollaborationToken(); } catch { return; }
      if (cancelled) return;

      const url = `${CHAT_WS_URL}/ws/chat`;
      ws = new WebSocket(url);

      ws.onopen = () => {
        // STOMP CONNECT frame with JWT in Authorization header
        ws!.send(
          `CONNECT\naccept-version:1.2\nhost:chat-service\nAuthorization:Bearer ${token}\n\n\0`,
        );
      };

      let connected = false;

      ws.onmessage = (event) => {
        const data = typeof event.data === 'string' ? event.data : '';
        if (!connected) {
          if (data.startsWith('CONNECTED')) {
            connected = true;
            // Subscribe to user destination
            ws!.send(
              `SUBSCRIBE\nid:sub-team\ndestination:/user/topic/team/${teamId}\n\n\0`,
            );
          }
          return;
        }
        // Parse MESSAGE frames
        if (data.startsWith('MESSAGE')) {
          const bodyStart = data.indexOf('\n\n');
          if (bodyStart === -1) return;
          const body = data.slice(bodyStart + 2).replace(/\0$/, '');
          try {
            callbackRef.current(JSON.parse(body));
          } catch { /* malformed payload */ }
        }
      };

      ws.onclose = () => {
        if (cancelled) return;
        // Reconnect after 3s
        setTimeout(() => { if (!cancelled) void connect(); }, 3000);
      };
    };

    void connect();

    return () => {
      cancelled = true;
      if (ws) {
        try { ws.send('DISCONNECT\n\n\0'); } catch { /* already closed */ }
        ws.close();
      }
    };
  }, [teamId]);
}
