# Gateway Server

Java 25 / Spring Boot 4.1 / Spring Cloud Gateway WebFlux entry point for the
Conflux desktop. HTTP request bodies, bearer tokens, cookies, API version headers,
WebSocket frames, and agent SSE events are forwarded without aggregation.
Authorization remains enforced by each downstream service.

| Public route | Destination | Upstream path |
| --- | --- | --- |
| `/api/auth/**`, `/api/users/**`, `/api/teams/**`, `/api/invitations/**` | Identity | Unchanged |
| `/oauth2/**`, `/login/oauth2/**`, `/.well-known/**` | Identity | Unchanged |
| `/workspace/api/**` | Workspace | Remove `/workspace` |
| `/collaboration/api/**` | Collaboration HTTP | Remove `/collaboration` |
| `/collaboration/ws/**` | Collaboration WebSocket | Remove `/collaboration` |
| `/agent/v1/**` | Agent HTTP/SSE | Remove `/agent` |
| `/chat/api/**` | Chat (planned API; currently closed) | Remove `/chat` |
| `/actuator/health` | Gateway | Local health only |

The identity paths retain the refresh cookie's `/api/auth` scope. Unmatched
routes, downstream actuator endpoints, and internal APIs are not published.
External forwarding headers are discarded; the gateway constructs forwarding
information from the incoming connection. Compose enables forwarded-header
support on the private identity/workspace services for external URLs.

## Run

From the repository root:

```sh
docker compose -f infra/docker-compose/docker-compose.yml up -d --build
```

Only gateway application port 9090 is published. Desktop configuration:

```dotenv
VITE_GATEWAY_API_URL=http://localhost:9090
```

For local Java development, run `./mvnw spring-boot:run` here. Start identity on
port 8080, workspace on 9000,
collaboration on 8090, and agent on 8001. For non-Docker development, set
identity `GRPC_SERVER_PORT=9091` and its clients' `IDENTITY_GRPC_TARGET=localhost:9091`
to avoid occupying the gateway's host port 9090. Docker uses separate container
network namespaces, so identity gRPC stays on internal port 9090 there. Configure upstreams through
`IDENTITY_SERVICE_URL`, `WORKSPACE_SERVICE_URL`, `COLLABORATION_SERVICE_URL`,
`COLLABORATION_SERVICE_WS_URL`, and `AGENT_SERVICE_URL` when different.
`GATEWAY_PORT` defaults to 9090. `CORS_ALLOWED_ORIGINS` is a comma-separated
allowlist and should match the downstream services. TLS deployments must configure
the public HTTPS endpoint and the desktop's native CSP together.

Internal service-to-service HTTP and identity gRPC use Docker DNS directly;
they do not loop through the desktop gateway. Database ports remain available on
host loopback for local development. No database or credentials are needed by the
gateway itself.

## Verification

`./mvnw verify` runs real-network tests against temporary HTTP/WebSocket upstreams:
routing, request bodies/query strings, auth/version headers, refresh cookies,
upstream rejection/redirects, CORS, forwarding-header spoofing, streaming SSE,
and binary WebSocket updates larger than 64 KiB.

Gateway configuration follows the [Spring Cloud compatibility matrix](https://spring.io/projects/spring-cloud/)
and [Gateway WebFlux reference](https://docs.spring.io/spring-cloud-gateway/reference/spring-cloud-gateway-server-webflux.html).
