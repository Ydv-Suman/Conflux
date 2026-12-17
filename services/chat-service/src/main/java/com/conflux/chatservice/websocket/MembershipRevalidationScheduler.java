package com.conflux.chatservice.websocket;

import com.conflux.chatservice.identity.client.TeamAuthorizationClient;
import com.conflux.chatservice.identity.exception.IdentityServiceUnavailableException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.messaging.simp.SimpMessageSendingOperations;
import org.springframework.messaging.simp.stomp.StompHeaderAccessor;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;
import org.springframework.web.socket.messaging.SessionDisconnectEvent;

import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Periodically revalidates team membership for all active WebSocket sessions.
 * Disconnects sessions whose user lost access to a subscribed team.
 */
@Component
public class MembershipRevalidationScheduler {

    private static final Logger log = LoggerFactory.getLogger(MembershipRevalidationScheduler.class);

    private final ActiveSubscriptionRegistry registry;
    private final TeamAuthorizationClient teamAuth;
    private final SessionDisconnector disconnector;

    public MembershipRevalidationScheduler(
            ActiveSubscriptionRegistry registry,
            TeamAuthorizationClient teamAuth,
            SessionDisconnector disconnector) {
        this.registry = registry;
        this.teamAuth = teamAuth;
        this.disconnector = disconnector;
    }

    @Scheduled(fixedDelayString = "${app.membership.revalidation-interval:30000}")
    public void revalidate() {
        Map<String, Set<UUID>> sessions = registry.allSessions();
        Map<String, UUID> users = registry.allSessionUsers();

        for (var entry : sessions.entrySet()) {
            String sessionId = entry.getKey();
            UUID userId = users.get(sessionId);
            if (userId == null) continue;

            for (UUID teamId : entry.getValue()) {
                try {
                    if (!teamAuth.isMember(userId, teamId)) {
                        log.info("Revoking session {} — user {} lost membership in team {}", sessionId, userId, teamId);
                        disconnector.disconnect(sessionId);
                        break; // session gone, no need to check other teams
                    }
                } catch (IdentityServiceUnavailableException ignored) {
                    // Keep session alive when identity service is temporarily down.
                    // Next cycle will retry.
                }
            }
        }
    }
}
