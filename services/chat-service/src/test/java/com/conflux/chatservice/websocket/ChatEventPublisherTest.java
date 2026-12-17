package com.conflux.chatservice.websocket;

import com.conflux.chatservice.identity.client.TeamAuthorizationClient;
import com.conflux.chatservice.identity.exception.IdentityServiceUnavailableException;
import com.conflux.chatservice.message.dto.MessageResponse;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.messaging.simp.SimpMessagingTemplate;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.*;

class ChatEventPublisherTest {

    private static final UUID TEAM = UUID.randomUUID();
    private static final UUID USER_MEMBER = UUID.randomUUID();
    private static final UUID USER_REVOKED = UUID.randomUUID();

    private ActiveSubscriptionRegistry registry;
    private RecordingDisconnector disconnector;
    private RecordingSimpTemplate messaging;
    private ChatEventPublisher publisher;

    @BeforeEach
    void setUp() {
        registry = new ActiveSubscriptionRegistry();
        disconnector = new RecordingDisconnector();
        messaging = new RecordingSimpTemplate();

        TeamAuthorizationClient teamAuth = (userId, teamId) ->
                userId.equals(USER_MEMBER) && teamId.equals(TEAM);

        publisher = new ChatEventPublisher(messaging, registry, teamAuth, disconnector);
    }

    private MessageResponse regularMessage() {
        return new MessageResponse(
                UUID.randomUUID(), TEAM, 1L, USER_MEMBER,
                "hello", false, Instant.now(), List.of());
    }

    private MessageResponse urgentMessage() {
        return new MessageResponse(
                UUID.randomUUID(), TEAM, 2L, USER_MEMBER,
                "urgent!", true, Instant.now(), List.of());
    }

    @Test
    void memberReceivesMessageViaUserDestination() {
        registry.registerSession("s1", USER_MEMBER);
        registry.addSubscription("s1", TEAM);

        publisher.publishMessage(TEAM, regularMessage());

        assertEquals(1, messaging.userSends.size());
        var send = messaging.userSends.getFirst();
        assertEquals(USER_MEMBER.toString(), send.user);
        assertEquals("/topic/team/" + TEAM, send.destination);
        assertTrue(disconnector.disconnected.isEmpty());
    }

    @Test
    void revokedMemberDisconnectedAndReceivesNothing() {
        registry.registerSession("s1", USER_REVOKED);
        registry.addSubscription("s1", TEAM);

        publisher.publishMessage(TEAM, regularMessage());

        assertTrue(disconnector.disconnected.contains("s1"));
        assertTrue(messaging.userSends.isEmpty(), "Revoked user must not receive message");
    }

    @Test
    void mixedSubscribers_onlyMemberReceives() {
        registry.registerSession("member-sess", USER_MEMBER);
        registry.addSubscription("member-sess", TEAM);
        registry.registerSession("revoked-sess", USER_REVOKED);
        registry.addSubscription("revoked-sess", TEAM);

        publisher.publishMessage(TEAM, regularMessage());

        assertTrue(disconnector.disconnected.contains("revoked-sess"));
        assertFalse(disconnector.disconnected.contains("member-sess"));

        assertEquals(1, messaging.userSends.size());
        assertEquals(USER_MEMBER.toString(), messaging.userSends.getFirst().user);
    }

    @Test
    void urgentMessageSentToBothUserDestinations() {
        registry.registerSession("s1", USER_MEMBER);
        registry.addSubscription("s1", TEAM);

        publisher.publishMessage(TEAM, urgentMessage());

        assertEquals(2, messaging.userSends.size());
        var destinations = messaging.userSends.stream().map(s -> s.destination).toList();
        assertTrue(destinations.contains("/topic/team/" + TEAM));
        assertTrue(destinations.contains("/topic/team/" + TEAM + "/urgent"));
        // Both targeted at same user
        assertTrue(messaging.userSends.stream().allMatch(s -> s.user.equals(USER_MEMBER.toString())));
    }

    @Test
    void identityServiceDown_withholdDeliveryButKeepSession() {
        TeamAuthorizationClient failingAuth = (userId, teamId) -> {
            throw new IdentityServiceUnavailableException();
        };
        publisher = new ChatEventPublisher(messaging, registry, failingAuth, disconnector);

        registry.registerSession("s1", USER_MEMBER);
        registry.addSubscription("s1", TEAM);

        publisher.publishMessage(TEAM, regularMessage());

        assertTrue(messaging.userSends.isEmpty(), "Must not deliver when identity unavailable");
        assertTrue(disconnector.disconnected.isEmpty(), "Must not disconnect on identity outage");
        // Session stays registered — scheduler retries, client catches up via history
        assertNotNull(registry.getUserId("s1"), "Session must remain in registry");
    }

    @Test
    void noSubscribers_noErrors() {
        assertDoesNotThrow(() -> publisher.publishMessage(TEAM, regularMessage()));
    }

    @Test
    void multipleSessionsSameUser_deliveredOnce() {
        registry.registerSession("s1", USER_MEMBER);
        registry.addSubscription("s1", TEAM);
        registry.registerSession("s2", USER_MEMBER);
        registry.addSubscription("s2", TEAM);

        publisher.publishMessage(TEAM, regularMessage());

        // convertAndSendToUser is called once — it delivers to all sessions for that principal
        assertEquals(1, messaging.userSends.size());
    }

    // --- Test doubles ---

    static class RecordingDisconnector extends SessionDisconnector {
        final List<String> disconnected = new ArrayList<>();

        @Override
        public void disconnect(String sessionId) {
            disconnected.add(sessionId);
        }
    }

    record UserSend(String user, String destination, Object payload) {}

    static class RecordingSimpTemplate extends SimpMessagingTemplate {
        final List<UserSend> userSends = new ArrayList<>();

        RecordingSimpTemplate() {
            super((message, timeout) -> true);
        }

        @Override
        public void convertAndSendToUser(String user, String destination, Object payload) {
            userSends.add(new UserSend(user, destination, payload));
        }
    }
}
