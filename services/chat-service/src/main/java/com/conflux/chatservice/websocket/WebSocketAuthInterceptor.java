package com.conflux.chatservice.websocket;

import com.conflux.chatservice.identity.client.TeamAuthorizationClient;
import org.springframework.messaging.Message;
import org.springframework.messaging.MessageChannel;
import org.springframework.messaging.simp.stomp.StompCommand;
import org.springframework.messaging.simp.stomp.StompHeaderAccessor;
import org.springframework.messaging.support.ChannelInterceptor;
import org.springframework.messaging.support.MessageHeaderAccessor;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtException;
import org.springframework.stereotype.Component;

import java.security.Principal;
import java.util.UUID;

@Component
public class WebSocketAuthInterceptor implements ChannelInterceptor {

    private final JwtDecoder jwtDecoder;
    private final TeamAuthorizationClient teamAuth;
    private final ActiveSubscriptionRegistry subscriptionRegistry;

    public WebSocketAuthInterceptor(JwtDecoder jwtDecoder,
                                     TeamAuthorizationClient teamAuth,
                                     ActiveSubscriptionRegistry subscriptionRegistry) {
        this.jwtDecoder = jwtDecoder;
        this.teamAuth = teamAuth;
        this.subscriptionRegistry = subscriptionRegistry;
    }

    @Override
    public Message<?> preSend(Message<?> message, MessageChannel channel) {
        StompHeaderAccessor accessor = MessageHeaderAccessor.getAccessor(message, StompHeaderAccessor.class);
        if (accessor == null) return message;

        if (StompCommand.CONNECT.equals(accessor.getCommand())) {
            String token = accessor.getFirstNativeHeader("Authorization");
            if (token == null || !token.startsWith("Bearer ")) {
                throw new IllegalArgumentException("Missing or invalid Authorization header");
            }
            try {
                Jwt jwt = jwtDecoder.decode(token.substring(7));
                UUID userId = UUID.fromString(jwt.getSubject());
                accessor.setUser(new ChatPrincipal(userId));
                String sessionId = accessor.getSessionId();
                if (sessionId != null) {
                    subscriptionRegistry.registerSession(sessionId, userId);
                }
            } catch (JwtException | IllegalArgumentException failure) {
                throw new IllegalArgumentException("Invalid token");
            }
        }

        if (StompCommand.SEND.equals(accessor.getCommand())) {
            String destination = accessor.getDestination();
            if (destination != null && (destination.startsWith("/topic/") || destination.startsWith("/user/"))) {
                throw new IllegalArgumentException("Direct publish to broker destinations is not allowed");
            }
        }

        if (StompCommand.SUBSCRIBE.equals(accessor.getCommand())) {
            String destination = accessor.getDestination();
            // Clients subscribe to /user/topic/team/{teamId} or /user/topic/team/{teamId}/urgent
            if (destination == null || !isTeamDestination(destination)) {
                throw new IllegalArgumentException("Subscription to non-team destinations is not allowed");
            }
            Principal principal = accessor.getUser();
            if (principal == null) {
                throw new IllegalArgumentException("Not authenticated");
            }
            UUID userId = ((ChatPrincipal) principal).userId();
            UUID teamId = extractTeamId(destination);
            if (!teamAuth.isMember(userId, teamId)) {
                throw new IllegalArgumentException("Not a member of this team");
            }
            String sessionId = accessor.getSessionId();
            if (sessionId != null) {
                subscriptionRegistry.addSubscription(sessionId, teamId);
            }
        }

        return message;
    }

    /** Accepts /user/topic/team/{id}[/urgent] or /topic/team/{id}[/urgent] */
    boolean isTeamDestination(String destination) {
        return destination.matches("/user/topic/team/[^/]+(/.+)?")
                || destination.matches("/topic/team/[^/]+(/.+)?");
    }

    UUID extractTeamId(String destination) {
        // /user/topic/team/{teamId}[/...] or /topic/team/{teamId}[/...]
        String[] parts = destination.split("/");
        // /user/topic/team/{id} → ["", "user", "topic", "team", "{id}", ...]
        // /topic/team/{id}      → ["", "topic", "team", "{id}", ...]
        for (int i = 0; i < parts.length - 1; i++) {
            if ("team".equals(parts[i]) && i + 1 < parts.length) {
                return UUID.fromString(parts[i + 1]);
            }
        }
        throw new IllegalArgumentException("Invalid team destination");
    }

    public record ChatPrincipal(UUID userId) implements Principal {
        @Override
        public String getName() {
            return userId.toString();
        }
    }
}
