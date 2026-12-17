package com.conflux.chatservice.websocket;

import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

import org.springframework.stereotype.Component;

/**
 * Tracks which WebSocket sessions are subscribed to which teams,
 * enabling targeted disconnection when membership is revoked.
 */
@Component
public class ActiveSubscriptionRegistry {

    // sessionId -> set of teamIds
    private final Map<String, Set<UUID>> sessionTeams = new ConcurrentHashMap<>();
    // sessionId -> userId
    private final Map<String, UUID> sessionUsers = new ConcurrentHashMap<>();

    public void registerSession(String sessionId, UUID userId) {
        sessionUsers.put(sessionId, userId);
        sessionTeams.putIfAbsent(sessionId, ConcurrentHashMap.newKeySet());
    }

    public void addSubscription(String sessionId, UUID teamId) {
        sessionTeams.computeIfAbsent(sessionId, k -> ConcurrentHashMap.newKeySet()).add(teamId);
    }

    public void removeSession(String sessionId) {
        sessionTeams.remove(sessionId);
        sessionUsers.remove(sessionId);
    }

    public UUID getUserId(String sessionId) {
        return sessionUsers.get(sessionId);
    }

    /** Returns sessionId -> userId for every session subscribed to the given team. */
    public Map<String, UUID> sessionsForTeam(UUID teamId) {
        Map<String, UUID> result = new ConcurrentHashMap<>();
        for (var entry : sessionTeams.entrySet()) {
            if (entry.getValue().contains(teamId)) {
                UUID userId = sessionUsers.get(entry.getKey());
                if (userId != null) {
                    result.put(entry.getKey(), userId);
                }
            }
        }
        return result;
    }

    public Map<String, Set<UUID>> allSessions() {
        return Map.copyOf(sessionTeams);
    }

    public Map<String, UUID> allSessionUsers() {
        return Map.copyOf(sessionUsers);
    }
}
