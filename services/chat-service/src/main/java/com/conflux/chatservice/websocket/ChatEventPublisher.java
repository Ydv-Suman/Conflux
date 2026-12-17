package com.conflux.chatservice.websocket;

import com.conflux.chatservice.identity.client.TeamAuthorizationClient;
import com.conflux.chatservice.identity.exception.IdentityServiceUnavailableException;
import com.conflux.chatservice.message.dto.MessageResponse;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.messaging.simp.SimpMessagingTemplate;
import org.springframework.stereotype.Component;

import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

/**
 * Publishes chat events to WebSocket subscribers after verifying each
 * subscriber's current team membership. Uses per-user destinations
 * (convertAndSendToUser) so only the verified user receives the message.
 *
 * <p>Confirmed non-members are disconnected immediately. When the identity
 * service is unavailable, delivery is withheld but the session stays open
 * so the scheduler can retry once the service recovers.</p>
 *
 * <p>Clients subscribe to {@code /user/topic/team/{teamId}} and optionally
 * {@code /user/topic/team/{teamId}/urgent}. Spring resolves the {@code /user}
 * prefix to the authenticated principal set during STOMP CONNECT.</p>
 */
@Component
public class ChatEventPublisher {

    private static final Logger log = LoggerFactory.getLogger(ChatEventPublisher.class);

    private final SimpMessagingTemplate messaging;
    private final ActiveSubscriptionRegistry registry;
    private final TeamAuthorizationClient teamAuth;
    private final SessionDisconnector disconnector;

    public ChatEventPublisher(SimpMessagingTemplate messaging,
                              ActiveSubscriptionRegistry registry,
                              TeamAuthorizationClient teamAuth,
                              SessionDisconnector disconnector) {
        this.messaging = messaging;
        this.registry = registry;
        this.teamAuth = teamAuth;
        this.disconnector = disconnector;
    }

    public void publishMessage(UUID teamId, MessageResponse message) {
        Map<String, UUID> subscribers = registry.sessionsForTeam(teamId);

        Set<UUID> delivered = new HashSet<>();

        for (var entry : subscribers.entrySet()) {
            String sessionId = entry.getKey();
            UUID userId = entry.getValue();

            MembershipStatus status = checkMembership(userId, teamId);

            switch (status) {
                case DENIED -> {
                    log.info("Revoking session {} — user {} removed from team {}", sessionId, userId, teamId);
                    disconnector.disconnect(sessionId);
                    registry.removeSession(sessionId);
                }
                case UNAVAILABLE -> {
                    // Withhold delivery but keep session alive.
                    // The message is in the DB; the client will catch up via history
                    // once the scheduler revalidates or the client reconnects.
                    log.warn("Identity service unavailable — withholding delivery for user {} session {}", userId, sessionId);
                }
                case CONFIRMED -> {
                    if (delivered.add(userId)) {
                        String userDest = "/topic/team/" + teamId;
                        messaging.convertAndSendToUser(userId.toString(), userDest, message);
                        if (message.urgent()) {
                            messaging.convertAndSendToUser(userId.toString(), userDest + "/urgent", message);
                        }
                    }
                }
            }
        }
    }

    private MembershipStatus checkMembership(UUID userId, UUID teamId) {
        try {
            return teamAuth.isMember(userId, teamId)
                    ? MembershipStatus.CONFIRMED
                    : MembershipStatus.DENIED;
        } catch (IdentityServiceUnavailableException failure) {
            return MembershipStatus.UNAVAILABLE;
        }
    }

    enum MembershipStatus { CONFIRMED, DENIED, UNAVAILABLE }
}
