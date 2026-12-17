package com.conflux.chatservice.websocket.integration;

import com.conflux.chatservice.identity.client.TeamAuthorizationClient;
import com.conflux.chatservice.message.dto.MessageResponse;
import com.conflux.chatservice.websocket.ActiveSubscriptionRegistry;
import com.conflux.chatservice.websocket.ChatEventPublisher;
import com.conflux.chatservice.websocket.SessionDisconnector;
import com.conflux.chatservice.websocket.WebSocketAuthInterceptor;
import com.conflux.chatservice.websocket.WebSocketAuthInterceptor.ChatPrincipal;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.messaging.Message;
import org.springframework.messaging.converter.JacksonJsonMessageConverter;
import org.springframework.messaging.simp.SimpMessagingTemplate;
import org.springframework.messaging.simp.config.ChannelRegistration;
import org.springframework.messaging.simp.config.MessageBrokerRegistry;
import org.springframework.messaging.simp.stomp.StompCommand;
import org.springframework.messaging.simp.stomp.StompFrameHandler;
import org.springframework.messaging.simp.stomp.StompHeaders;
import org.springframework.messaging.simp.stomp.StompSession;
import org.springframework.messaging.simp.stomp.StompSessionHandlerAdapter;
import org.springframework.messaging.support.AbstractSubscribableChannel;
import org.springframework.messaging.support.ChannelInterceptor;
import org.springframework.messaging.support.MessageHeaderAccessor;
import org.springframework.messaging.simp.stomp.StompHeaderAccessor;
import org.springframework.web.socket.client.standard.StandardWebSocketClient;
import org.springframework.web.socket.config.annotation.EnableWebSocketMessageBroker;
import org.springframework.web.socket.config.annotation.StompEndpointRegistry;
import org.springframework.web.socket.config.annotation.WebSocketMessageBrokerConfigurer;
import org.springframework.web.socket.messaging.WebSocketStompClient;
import org.springframework.boot.autoconfigure.EnableAutoConfiguration;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Primary;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.web.SecurityFilterChain;

import java.lang.reflect.Type;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.*;

/**
 * Integration test: runs the real STOMP broker, connects two users via WebSocket,
 * then publishes through ChatEventPublisher and verifies only the verified member
 * receives the message through Spring's user-destination resolver.
 */
@SpringBootTest(
        classes = StompDeliveryIntegrationTest.TestConfig.class,
        webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class StompDeliveryIntegrationTest {

    private static final UUID TEAM = UUID.randomUUID();
    private static final UUID USER_MEMBER = UUID.randomUUID();
    private static final UUID USER_REVOKED = UUID.randomUUID();

    /** Mutable membership set — remove a user to simulate revocation. */
    private static final Set<UUID> MEMBERS = ConcurrentHashMap.newKeySet();

    @LocalServerPort
    private int port;

    @org.springframework.beans.factory.annotation.Autowired
    private ChatEventPublisher publisher;

    @org.springframework.beans.factory.annotation.Autowired
    private ActiveSubscriptionRegistry subscriptionRegistry;

    private WebSocketStompClient stompClient;
    private StompSession memberSession;
    private StompSession revokedSession;

    @Configuration
    @EnableAutoConfiguration(excludeName = {
            "org.springframework.boot.jdbc.autoconfigure.DataSourceAutoConfiguration",
            "org.springframework.boot.hibernate.autoconfigure.HibernateJpaAutoConfiguration",
            "org.springframework.boot.flyway.autoconfigure.FlywayAutoConfiguration"})
    @EnableWebSocketMessageBroker
    static class TestConfig implements WebSocketMessageBrokerConfigurer {

        @Override
        public void configureMessageBroker(MessageBrokerRegistry registry) {
            registry.enableSimpleBroker("/topic");
            registry.setApplicationDestinationPrefixes("/app");
        }

        @Override
        public void registerStompEndpoints(StompEndpointRegistry registry) {
            registry.addEndpoint("/ws/chat").setAllowedOriginPatterns("*");
        }

        @Override
        public void configureClientInboundChannel(ChannelRegistration registration) {
            // Inject principal based on a custom header (no JWT needed in test)
            registration.interceptors(new ChannelInterceptor() {
                @Override
                public Message<?> preSend(Message<?> message, org.springframework.messaging.MessageChannel channel) {
                    StompHeaderAccessor accessor = MessageHeaderAccessor.getAccessor(message, StompHeaderAccessor.class);
                    if (accessor != null && StompCommand.CONNECT.equals(accessor.getCommand())) {
                        String userId = accessor.getFirstNativeHeader("X-User-Id");
                        if (userId != null) {
                            accessor.setUser(new ChatPrincipal(UUID.fromString(userId)));
                        }
                    }
                    return message;
                }
            });
        }

        @Bean
        SecurityFilterChain testSecurity(HttpSecurity http) throws Exception {
            return http.csrf(c -> c.disable())
                    .authorizeHttpRequests(a -> a.anyRequest().permitAll())
                    .build();
        }

        @Bean
        @Primary
        TeamAuthorizationClient testTeamAuth() {
            return (userId, teamId) -> MEMBERS.contains(userId);
        }

        @Bean
        ActiveSubscriptionRegistry activeSubscriptionRegistry() {
            return new ActiveSubscriptionRegistry();
        }

        @Bean
        SessionDisconnector sessionDisconnector() {
            return new SessionDisconnector();
        }

        @Bean
        ChatEventPublisher chatEventPublisher(SimpMessagingTemplate messaging,
                                               ActiveSubscriptionRegistry registry,
                                               TeamAuthorizationClient teamAuth,
                                               SessionDisconnector disconnector) {
            return new ChatEventPublisher(messaging, registry, teamAuth, disconnector);
        }
    }

    @BeforeEach
    void setUp() throws Exception {
        MEMBERS.clear();
        MEMBERS.add(USER_MEMBER);
        MEMBERS.add(USER_REVOKED);

        stompClient = new WebSocketStompClient(new StandardWebSocketClient());
        stompClient.setMessageConverter(new JacksonJsonMessageConverter());

        String url = "ws://localhost:" + port + "/ws/chat";

        memberSession = connectAs(url, USER_MEMBER);
        revokedSession = connectAs(url, USER_REVOKED);
    }

    @AfterEach
    void tearDown() {
        if (memberSession != null && memberSession.isConnected()) memberSession.disconnect();
        if (revokedSession != null && revokedSession.isConnected()) revokedSession.disconnect();
        if (stompClient != null) stompClient.stop();
    }

    private StompSession connectAs(String url, UUID userId) throws Exception {
        StompHeaders headers = new StompHeaders();
        headers.add("X-User-Id", userId.toString());
        return stompClient.connectAsync(url, (org.springframework.web.socket.WebSocketHttpHeaders) null, headers, new StompSessionHandlerAdapter() {})
                .get(5, TimeUnit.SECONDS);
    }

    @Test
    void onlyVerifiedMemberReceivesMessage() throws Exception {

        BlockingQueue<MessageResponse> memberMessages = new LinkedBlockingQueue<>();
        BlockingQueue<MessageResponse> revokedMessages = new LinkedBlockingQueue<>();

        subscriptionRegistry.registerSession(memberSession.getSessionId(), USER_MEMBER);
        subscriptionRegistry.addSubscription(memberSession.getSessionId(), TEAM);
        subscriptionRegistry.registerSession(revokedSession.getSessionId(), USER_REVOKED);
        subscriptionRegistry.addSubscription(revokedSession.getSessionId(), TEAM);

        memberSession.subscribe("/user/topic/team/" + TEAM, frameHandler(memberMessages));
        revokedSession.subscribe("/user/topic/team/" + TEAM, frameHandler(revokedMessages));

        // Wait for subscriptions to register
        Thread.sleep(500);

        // Revoke USER_REVOKED
        MEMBERS.remove(USER_REVOKED);

        // Publish a message
        MessageResponse msg = new MessageResponse(
                UUID.randomUUID(), TEAM, 1L, USER_MEMBER,
                "hello", false, Instant.now(), List.of());
        publisher.publishMessage(TEAM, msg);

        // Member should receive
        MessageResponse received = memberMessages.poll(3, TimeUnit.SECONDS);
        assertNotNull(received, "Member should receive the message");
        assertEquals("hello", received.text());

        // Revoked user should NOT receive
        MessageResponse leaked = revokedMessages.poll(1, TimeUnit.SECONDS);
        assertNull(leaked, "Revoked member must not receive the message");
    }

    private StompFrameHandler frameHandler(BlockingQueue<MessageResponse> queue) {
        return new StompFrameHandler() {
            @Override
            public Type getPayloadType(StompHeaders headers) {
                return MessageResponse.class;
            }

            @Override
            public void handleFrame(StompHeaders headers, Object payload) {
                queue.add((MessageResponse) payload);
            }
        };
    }
}
