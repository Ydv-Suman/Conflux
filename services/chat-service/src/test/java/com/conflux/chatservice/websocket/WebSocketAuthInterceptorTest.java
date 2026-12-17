package com.conflux.chatservice.websocket;

import com.conflux.chatservice.identity.client.TeamAuthorizationClient;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.messaging.Message;
import org.springframework.messaging.simp.stomp.StompCommand;
import org.springframework.messaging.simp.stomp.StompHeaderAccessor;
import org.springframework.messaging.support.MessageBuilder;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;

import java.time.Instant;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class WebSocketAuthInterceptorTest {

    private static final UUID USER_A = UUID.randomUUID();
    private static final UUID TEAM_1 = UUID.randomUUID();
    private static final UUID TEAM_2 = UUID.randomUUID();

    private JwtDecoder jwtDecoder;
    private TeamAuthorizationClient teamAuth;
    private ActiveSubscriptionRegistry registry;
    private WebSocketAuthInterceptor interceptor;

    @BeforeEach
    void setUp() {
        jwtDecoder = token -> Jwt.withTokenValue(token)
                .header("alg", "RS256")
                .subject(USER_A.toString())
                .claim("jti", UUID.randomUUID().toString())
                .claim("sid", UUID.randomUUID().toString())
                .issuedAt(Instant.now())
                .expiresAt(Instant.now().plusSeconds(300))
                .build();

        teamAuth = (userId, teamId) -> userId.equals(USER_A) && teamId.equals(TEAM_1);

        registry = new ActiveSubscriptionRegistry();
        interceptor = new WebSocketAuthInterceptor(jwtDecoder, teamAuth, registry);
    }

    private Message<?> connectMessage(String token) {
        StompHeaderAccessor accessor = StompHeaderAccessor.create(StompCommand.CONNECT);
        accessor.setSessionId("sess-1");
        accessor.setLeaveMutable(true);
        accessor.addNativeHeader("Authorization", token);
        return MessageBuilder.createMessage(new byte[0], accessor.getMessageHeaders());
    }

    private Message<?> subscribeMessage(String destination, UUID userId) {
        StompHeaderAccessor accessor = StompHeaderAccessor.create(StompCommand.SUBSCRIBE);
        accessor.setSessionId("sess-1");
        accessor.setLeaveMutable(true);
        accessor.setDestination(destination);
        accessor.setUser(new WebSocketAuthInterceptor.ChatPrincipal(userId));
        return MessageBuilder.createMessage(new byte[0], accessor.getMessageHeaders());
    }

    private Message<?> sendMessage(String destination) {
        StompHeaderAccessor accessor = StompHeaderAccessor.create(StompCommand.SEND);
        accessor.setSessionId("sess-1");
        accessor.setLeaveMutable(true);
        accessor.setDestination(destination);
        accessor.setUser(new WebSocketAuthInterceptor.ChatPrincipal(USER_A));
        return MessageBuilder.createMessage(new byte[0], accessor.getMessageHeaders());
    }

    // --- CONNECT ---

    @Test
    void connectWithValidTokenSetsUser() {
        Message<?> msg = connectMessage("Bearer valid-token");
        Message<?> result = interceptor.preSend(msg, null);
        assertNotNull(result);
    }

    @Test
    void connectWithoutTokenRejects() {
        assertThrows(IllegalArgumentException.class, () ->
                interceptor.preSend(connectMessage("Invalid"), null));
    }

    @Test
    void connectWithMissingHeaderRejects() {
        StompHeaderAccessor accessor = StompHeaderAccessor.create(StompCommand.CONNECT);
        accessor.setSessionId("sess-1");
        Message<?> msg = MessageBuilder.createMessage(new byte[0], accessor.getMessageHeaders());
        assertThrows(IllegalArgumentException.class, () ->
                interceptor.preSend(msg, null));
    }

    // --- SUBSCRIBE with /user/topic/team/ (primary client pattern) ---

    @Test
    void subscribeUserTopicMemberAllowed() {
        Message<?> msg = subscribeMessage("/user/topic/team/" + TEAM_1, USER_A);
        assertDoesNotThrow(() -> interceptor.preSend(msg, null));
    }

    @Test
    void subscribeUserTopicNonMemberRejected() {
        Message<?> msg = subscribeMessage("/user/topic/team/" + TEAM_2, USER_A);
        assertThrows(IllegalArgumentException.class, () ->
                interceptor.preSend(msg, null));
    }

    @Test
    void subscribeUserTopicUrgentMemberAllowed() {
        Message<?> msg = subscribeMessage("/user/topic/team/" + TEAM_1 + "/urgent", USER_A);
        assertDoesNotThrow(() -> interceptor.preSend(msg, null));
    }

    @Test
    void subscribeUserTopicUrgentNonMemberRejected() {
        Message<?> msg = subscribeMessage("/user/topic/team/" + TEAM_2 + "/urgent", USER_A);
        assertThrows(IllegalArgumentException.class, () ->
                interceptor.preSend(msg, null));
    }

    // --- SUBSCRIBE with /topic/team/ (also accepted) ---

    @Test
    void subscribePlainTopicMemberAllowed() {
        Message<?> msg = subscribeMessage("/topic/team/" + TEAM_1, USER_A);
        assertDoesNotThrow(() -> interceptor.preSend(msg, null));
    }

    @Test
    void subscribePlainTopicNonMemberRejected() {
        Message<?> msg = subscribeMessage("/topic/team/" + TEAM_2, USER_A);
        assertThrows(IllegalArgumentException.class, () ->
                interceptor.preSend(msg, null));
    }

    // --- SUBSCRIBE to non-team destinations ---

    @Test
    void subscribeNonTeamDestinationRejected() {
        Message<?> msg = subscribeMessage("/topic/something-else", USER_A);
        assertThrows(IllegalArgumentException.class, () ->
                interceptor.preSend(msg, null));
    }

    @Test
    void subscribeUserNonTeamDestinationRejected() {
        Message<?> msg = subscribeMessage("/user/topic/other", USER_A);
        assertThrows(IllegalArgumentException.class, () ->
                interceptor.preSend(msg, null));
    }

    // --- SEND blocking ---

    @Test
    void sendToTopicRejected() {
        Message<?> msg = sendMessage("/topic/team/" + TEAM_1);
        assertThrows(IllegalArgumentException.class, () ->
                interceptor.preSend(msg, null));
    }

    @Test
    void sendToUserDestinationRejected() {
        Message<?> msg = sendMessage("/user/topic/team/" + TEAM_1);
        assertThrows(IllegalArgumentException.class, () ->
                interceptor.preSend(msg, null));
    }

    @Test
    void sendToAppDestinationAllowed() {
        Message<?> msg = sendMessage("/app/chat");
        assertDoesNotThrow(() -> interceptor.preSend(msg, null));
    }

    // --- Team isolation ---

    @Test
    void teamIsolation_crossTeamSubscribeDenied() {
        Message<?> sub1 = subscribeMessage("/user/topic/team/" + TEAM_1, USER_A);
        assertDoesNotThrow(() -> interceptor.preSend(sub1, null));

        Message<?> sub2 = subscribeMessage("/user/topic/team/" + TEAM_2, USER_A);
        assertThrows(IllegalArgumentException.class, () ->
                interceptor.preSend(sub2, null));
    }

    // --- extractTeamId ---

    @Test
    void extractTeamIdFromUserTopicDestination() {
        assertEquals(TEAM_1, interceptor.extractTeamId("/user/topic/team/" + TEAM_1));
    }

    @Test
    void extractTeamIdFromUserTopicUrgentDestination() {
        assertEquals(TEAM_1, interceptor.extractTeamId("/user/topic/team/" + TEAM_1 + "/urgent"));
    }

    @Test
    void extractTeamIdFromPlainTopicDestination() {
        assertEquals(TEAM_1, interceptor.extractTeamId("/topic/team/" + TEAM_1));
    }

    @Test
    void extractTeamIdFromPlainTopicUrgentDestination() {
        assertEquals(TEAM_1, interceptor.extractTeamId("/topic/team/" + TEAM_1 + "/urgent"));
    }
}
