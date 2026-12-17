package com.conflux.gatewayserver;

import java.net.URI;
import java.time.Duration;
import java.util.Arrays;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.HttpHeaders;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.reactive.server.WebTestClient;
import org.springframework.web.reactive.socket.client.ReactorNettyWebSocketClient;
import reactor.core.publisher.Flux;
import reactor.core.publisher.Mono;
import reactor.netty.DisposableServer;
import reactor.netty.http.server.HttpServer;
import reactor.netty.http.server.WebsocketServerSpec;
import static org.assertj.core.api.Assertions.assertThat;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class GatewayRoutingTests {
    static DisposableServer backend(String service) {
        return HttpServer.create().host("127.0.0.1").port(0).handle((request, response) -> {
            if (request.uri().startsWith("/ws/")) {
                return response.sendWebsocket((in, out) -> out.send(in.receive().retain()),
                    WebsocketServerSpec.builder().maxFramePayloadLength(2097152).build());
            }
            if (request.uri().endsWith("/stream")) {
                response.header("Content-Type", "text/event-stream");
                return response.sendString(Flux.concat(Mono.just("data: first\n\n"), Mono.never()));
            }
            if (request.uri().equals("/api/auth/refresh")) {
                response.addHeader("Set-Cookie", "refresh=test; Path=/api/auth; HttpOnly; SameSite=Strict");
            }
            if (request.uri().equals("/api/auth/denied")) response.status(401);
            if (request.uri().startsWith("/oauth2/")) {
                response.status(302).header("Location", "https://provider.example/authorize");
            }
            response.header("X-Service", service);
            response.header("X-Upstream-Path", request.uri());
            for (String header : new String[]{"Authorization", "Accept", "Cookie", "Idempotency-Key", "Last-Event-ID", "X-Forwarded-Host", "X-Forwarded-Proto"}) {
                String value = request.requestHeaders().get(header);
                if (value != null) response.header("Echo-" + header, value);
            }
            return response.send(request.receive().retain());
        }).bindNow();
    }

    static final DisposableServer IDENTITY = backend("identity");
    static final DisposableServer WORKSPACE = backend("workspace");
    static final DisposableServer COLLABORATION = backend("collaboration");
    static final DisposableServer AGENT = backend("agent");

    @DynamicPropertySource
    static void upstreams(DynamicPropertyRegistry properties) {
        properties.add("IDENTITY_SERVICE_URL", () -> "http://127.0.0.1:" + IDENTITY.port());
        properties.add("WORKSPACE_SERVICE_URL", () -> "http://127.0.0.1:" + WORKSPACE.port());
        properties.add("COLLABORATION_SERVICE_URL", () -> "http://127.0.0.1:" + COLLABORATION.port());
        properties.add("COLLABORATION_SERVICE_WS_URL", () -> "ws://127.0.0.1:" + COLLABORATION.port());
        properties.add("AGENT_SERVICE_URL", () -> "http://127.0.0.1:" + AGENT.port());
    }

    @Value("${local.server.port}") int port;
    WebTestClient client() {
        return WebTestClient.bindToServer().baseUrl("http://127.0.0.1:" + port)
            .responseTimeout(Duration.ofSeconds(5)).build();
    }

    @AfterAll static void stopBackends() {
        for (var server : new DisposableServer[]{IDENTITY, WORKSPACE, COLLABORATION, AGENT}) server.disposeNow();
    }

    @Test void routesServicesAndPreservesPayloadQueryAndAuthentication() {
        for (String[] route : new String[][]{
            {"/api/users/me", "/api/users/me", "identity"},
            {"/api/invitations/123/accept", "/api/invitations/123/accept", "identity"},
            {"/workspace/api/projects", "/api/projects", "workspace"},
            {"/collaboration/api/projects/p/teams/t/workstreams/w/contributions", "/api/projects/p/teams/t/workstreams/w/contributions", "collaboration"},
            {"/agent/v1/tasks", "/v1/tasks", "agent"}
        }) {
            client().post().uri(URI.create("http://127.0.0.1:" + port + route[0] + "?cursor=a%2Fb"))
                .header("Authorization", "Bearer fixture")
                .header("Accept", "application/vnd.conflux+json;v=1.0")
                .header("Idempotency-Key", "fixture-id")
                .header("Last-Event-ID", "7")
                .bodyValue("payload")
                .exchange().expectStatus().isOk()
                .expectHeader().valueEquals("X-Service", route[2])
                .expectHeader().valueEquals("X-Upstream-Path", route[1] + "?cursor=a%2Fb")
                .expectHeader().valueEquals("Echo-Authorization", "Bearer fixture")
                .expectHeader().valueEquals("Echo-Accept", "application/vnd.conflux+json;v=1.0")
                .expectHeader().valueEquals("Echo-Idempotency-Key", "fixture-id")
                .expectHeader().valueEquals("Echo-Last-Event-ID", "7")
                .expectBody(String.class).isEqualTo("payload");
        }
    }

    @Test void preservesRefreshCookiePathAndBackendRejections() {
        client().post().uri("/api/auth/refresh").header("Cookie", "refresh=fixture").exchange()
            .expectStatus().isOk().expectHeader().valueEquals("Echo-Cookie", "refresh=fixture")
            .expectHeader().valueEquals("Set-Cookie", "refresh=test; Path=/api/auth; HttpOnly; SameSite=Strict");
        client().get().uri("/api/auth/denied").exchange().expectStatus().isUnauthorized();
        client().get().uri("/oauth2/authorization/google").exchange().expectStatus().isFound()
            .expectHeader().valueEquals("Location", "https://provider.example/authorize");
    }

    @Test void stripsSpoofedForwardingHeaders() {
        client().get().uri("/api/users/me")
            .header("Forwarded", "host=attacker.example;proto=https")
            .header("X-Forwarded-Host", "attacker.example")
            .header("X-Forwarded-Proto", "https").exchange().expectStatus().isOk()
            .expectHeader().valueEquals("Echo-X-Forwarded-Host", "127.0.0.1:" + port)
            .expectHeader().valueEquals("Echo-X-Forwarded-Proto", "http");
    }

    @Test void handlesCorsPreflightAndRejectsUntrustedOrigin() {
        client().options().uri("/agent/v1/tasks").header("Origin", "http://localhost:5173")
            .header("Access-Control-Request-Method", "DELETE")
            .header("Access-Control-Request-Headers", "authorization,idempotency-key")
            .exchange().expectStatus().isOk()
            .expectHeader().valueEquals("Access-Control-Allow-Origin", "http://localhost:5173")
            .expectHeader().valueEquals("Access-Control-Allow-Credentials", "true");
        client().options().uri("/workspace/api/projects").header("Origin", "https://attacker.example")
            .header("Access-Control-Request-Method", "GET").exchange().expectStatus().isForbidden();
    }

    @Test void hidesInternalRoutesAndExposesOnlyGatewayHealth() {
        for (String path : new String[]{"/internal/test", "/workspace/actuator/env", "/agent/docs", "/actuator/gateway/routes", "/unmapped"}) {
            client().get().uri(path).exchange().expectStatus().isNotFound();
        }
        client().get().uri("/actuator/health").exchange().expectStatus().isOk();
    }

    @Test void streamsEventsBeforeUpstreamCompletes() {
        var first = client().get().uri("/agent/v1/runs/run/stream").exchange().expectStatus().isOk()
            .returnResult(String.class).getResponseBody().next().block(Duration.ofSeconds(5));
        assertThat(first).isEqualTo("first");
    }

    @Test void proxiesLargeBinaryWebsocketFrames() {
        byte[] payload = new byte[128 * 1024];
        Arrays.fill(payload, (byte) 42);
        var websocket = new ReactorNettyWebSocketClient(reactor.netty.http.client.HttpClient.create(),
            () -> reactor.netty.http.client.WebsocketClientSpec.builder().maxFramePayloadLength(2097152));
        var headers = new HttpHeaders();
        headers.setOrigin("http://localhost:5173");
        websocket.execute(URI.create("ws://127.0.0.1:" + port + "/collaboration/ws/projects/p/workstreams/w/documents/doc"),
            headers, session -> session.send(Mono.just(session.binaryMessage(factory -> factory.wrap(payload))))
                .then(session.receive().next().doOnNext(message -> {
                    byte[] received = new byte[message.getPayload().readableByteCount()];
                    message.getPayload().read(received);
                    assertThat(received).isEqualTo(payload);
                }).switchIfEmpty(Mono.error(new AssertionError("Missing websocket reply"))).then())
        ).block(Duration.ofSeconds(5));
    }
}
