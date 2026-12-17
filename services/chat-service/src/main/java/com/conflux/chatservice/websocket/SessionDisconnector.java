package com.conflux.chatservice.websocket;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.socket.CloseStatus;
import org.springframework.web.socket.WebSocketSession;

import java.io.IOException;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Tracks open WebSocket sessions and closes them on demand.
 */
@Component
public class SessionDisconnector {

    private static final Logger log = LoggerFactory.getLogger(SessionDisconnector.class);
    static final CloseStatus MEMBERSHIP_REVOKED = new CloseStatus(4001, "Team membership revoked");

    private final Map<String, WebSocketSession> sessions = new ConcurrentHashMap<>();

    public void register(WebSocketSession session) {
        sessions.put(session.getId(), session);
    }

    public void unregister(String sessionId) {
        sessions.remove(sessionId);
    }

    public void disconnect(String sessionId) {
        WebSocketSession session = sessions.remove(sessionId);
        if (session != null && session.isOpen()) {
            try {
                session.close(MEMBERSHIP_REVOKED);
            } catch (IOException failure) {
                log.warn("Error closing WebSocket session {}: {}", sessionId, failure.getMessage());
            }
        }
    }
}
