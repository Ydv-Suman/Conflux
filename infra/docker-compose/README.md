# Local Compose stack

Run from the repository root:

```sh
docker compose -f infra/docker-compose/docker-compose.yml up -d --build
```

The desktop connects only to **Gateway Server**, at `http://localhost:9090`.
Set `VITE_GATEWAY_API_URL=http://localhost:9090` in `desktop/.env` and restart
Vite / the desktop dev process. `GATEWAY_PORT` in the Compose environment changes
the published port; update the desktop endpoint and native CSP accordingly.

Identity, workspace, collaboration, agent, and chat application ports (including
identity gRPC) are available only inside Compose. Their internal HTTP and gRPC
calls use service DNS directly. See [gateway routes and tests](../../services/gatewayserver/README.md).

PostgreSQL is bound to host loopback for local development:

- `identity-database`: `identityDB`, port 5432.
- `workspace-database`: `workspaceDB`, port 5431.
- `agent-database`: `agentDB`, port 5433.
- `chat-database`: `chatDB`, port 5434.

The `chat-service` starts on the internal Compose network, runs its initial
Flyway migration, and exposes health at `/actuator/health`. Its chat API remains
closed until team authorization and encryption are implemented. The gateway
reserves `/chat/api/**` for that future API.

Storage locations can be overridden using `POSTGRES_DATA_PATH`,
`WORKSPACE_POSTGRES_DATA_PATH`, `AGENT_POSTGRES_DATA_PATH`, and
`CHAT_POSTGRES_DATA_PATH`. Keep the existing
passwords when reusing database directories; changing an environment variable
does not change the password in an initialized database. Collaboration documents
and backups remain in named volumes. Do not run standalone database containers
against the same data directories while Compose is using them.

Set mail settings, JWT keys, `INTERNAL_GRPC_TOKEN`, and agent credential encryption
settings in the existing ignored Compose `.env`. Gateway needs no credentials.
Existing JWT issuer/audience values must remain consistent across services;
the gateway's routing does not change token identity.

For databases only:

```sh
docker compose -f infra/docker-compose/docker-compose.yml up -d identity-database workspace-database agent-database chat-database
```

For configuration validation without printing interpolated secrets:

```sh
docker compose -f infra/docker-compose/docker-compose.yml config --quiet
```
