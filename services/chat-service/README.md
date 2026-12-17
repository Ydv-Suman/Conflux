# Conflux Team Chat

This directory contains the Spring Boot 4.1 / Java 25 chat service scaffold. The
service owns PostgreSQL `chatDB` and its Flyway migrations. **Team chat is not
available yet:** the service exposes `/actuator/health` and denies other requests
until authentication, membership authorization, message encryption, and delivery
are implemented. The gateway reserves `/chat/api/**` for the eventual chat API.

## Product goal and scope

A team member should be able to discuss work without leaving the editor or
repeatedly opening another app to check for changed requirements. The first
release has **one conversation per team**. Conversations belonging to different
teams must never be mixed, even when a user belongs to both. Workstream-specific
chat and agent mentions are future features described in the root README; they
are outside this first team chat implementation.

### Membership and permissions

- The Identity Service team roster is the only source of chat membership. Every
  current team member is included automatically; there is no separate chat
  invitation or member list.
- Existing team controls let admins and team leads add, remove, or update team
  members according to Identity Service's role rules. Chat access follows those
  changes automatically.
- A current member may view that team's history, send messages, and receive live
  events. A nonmember must not read, send, subscribe, see an unread count, or
  learn message content through an error or notification.
- The backend must validate the signed-in user and **current** team membership
  for each history, send, read-position, and acknowledgement request. It must
  validate before a live connection is accepted and close or reauthorize that
  connection when membership is revoked. A client-supplied team ID is never
  sufficient proof of access.
- A member who joins later can read the team's existing history while they
  remain a member. A removed member loses access to both old and new history.

### Where chat opens in the desktop

- In **Projects**, expand a project and select a team. Show a **Chat** action
  directly below that team, alongside the existing **Contributions** action.
  Contributions remains limited to admins and team leads; Chat is available to
  every current team member.
- Clicking Chat opens that team's conversation in the editor workspace. It must
  preserve the open file, cursor, unsaved edits, and active workstream. The chat
  icon in the editor also opens the active team's conversation.
- Show the team's unread badge on its Chat action and on the editor chat icon;
  both reflect the same server read position. A team switch changes the visible
  conversation and badge without mixing messages from different teams.
- The Chat view provides history, regular send, the Urgent toggle, and urgent
  acknowledgements. Admins and leads update membership through existing team
  controls, not a second chat-specific member manager.

### Messages and the composer

- Messages are **regular by default**. Sending one requires no priority choice.
- Put a small **Urgent** checkbox or toggle beside Send. Selecting it requires
  a brief confirmation that it will interrupt teammates in the editor. Reset
  it to off after a successful send; a failed send should keep the draft.
- Show sender, team, timestamp, message text, and an Urgent label where relevant.
  Prevent duplicate sends during retries with a client-generated idempotency ID.
- Store messages before publishing live events. Preserve a stable per-team
  ordering so history and reconnects show the same order to every member.
- Bound message length and history pages. Plain text is sufficient for the
  first release; render it as text, never executable HTML.

### Unread and urgent behavior

- Regular messages update the unread badge above the chat icon. Display `1`
  through `9`, then `9+`. Do not count the current user's own messages.
- Opening a team chat shows its unread messages and advances that member's
  read position only when the messages are actually visible. Persist read
  positions per member and team; multiple devices must converge on the server
  state. Delivering a live event alone does not mark it read.
- Urgent messages create a small, dismissible notice over the editor for other
  team members. Include sender, team, and a short preview. The notice must not
  steal editor focus or block typing. Clicking it opens the exact message;
  dismissing it does not mark the message read or acknowledged.
- An urgent message also remains in chat with its Urgent label. Provide an
  explicit **Acknowledge** action, separate from read status, so the sender and
  team can see that someone took notice. Store who acknowledged it and when.
- Limit urgent sends per member on the server to prevent repeated interruptions.
  Regular messages continue to work when this limit is reached. Reconnects and
  multiple devices must not generate duplicate editor notices.
- Offline members catch up on unread and urgent messages when they reconnect.
  On reconnect, fetch saved messages after the last known sequence; live events
  are a prompt to synchronize, not the durable source of truth.

## Service and data design

The chat service owns its database and schema. Identity Service owns membership;
chat must query or verify current membership rather than maintaining a second
roster. The first migration, `src/main/resources/db/migration/V1__chat_storage.sql`,
creates:

| Table | Purpose |
| --- | --- |
| `chat_messages` | Team and sender IDs, ordered sequence, encrypted body, nonce, key ID, urgent flag, timestamp |
| `chat_read_positions` | Last read sequence for each team and user |
| `chat_urgent_acknowledgements` | Member and timestamp for each acknowledged urgent message |

The message table deliberately has no plaintext body column. The sequence and
team index support paged history and reconnect catch-up. The chat database does
not store copies of Identity Service memberships. Database records remain the
source of truth when live connections disconnect or a server restarts.

Run HTTP and WebSocket traffic through Gateway Server. Internal chat port 8100
stays private to the Compose network; the gateway strips `/chat` from future
`/chat/api/**` requests. Add the desktop chat panel and badge only when the
backend can authorize and serve those requests. Keep file editing and unsaved
work active while opening and closing chat or urgent notices.

## Security and encryption requirements

- Use HTTPS and WSS for deployed gateway connections. Require authenticated
  requests and current team membership at the chat service, including live
  connections. Reject cross-team access at the server even if the UI hides it.
- Encrypt every message body **before writing it to PostgreSQL**, using an
  authenticated mode such as AES-256-GCM. Generate a fresh, unique nonce for
  each encryption. Bind the ciphertext to its team and message ID as additional
  authenticated data so a database row cannot be moved to another team.
- Keep encryption keys outside `chatDB` and outside source control. Use a key
  manager or secrets service, record a key ID, and support rotation without
  losing access to older messages. Protect backups with the same care as the
  primary database. Never log plaintext messages, keys, tokens, or full urgent
  previews.
- A database copy alone must not reveal message bodies. Server-managed
  encryption **does not** protect against an attacker who controls the running
  service and its keys. End-to-end encryption would require a separate device,
  membership-change, recovery, and urgent-preview design; it is not claimed by
  this scaffold.
- Tests must cover missing/invalid credentials, wrong-team access, immediate
  revocation, tampered ciphertext, key rotation, and absence of plaintext in
  stored rows and logs before enabling the chat API.

## Acceptance checks for the first release

1. Joining a team grants chat access automatically; leaving or removal revokes
   history and live access, including already-open connections.
2. Two teams' histories, unread counts, and urgent notices stay isolated.
3. Chat opens from the team's action beneath Projects or the editor chat icon,
   without changing the open file or unsaved work. A regular send updates another
   member's badge without interrupting editing;
   the badge displays `9+` after nine unread messages.
4. Urgent is opt-in, requires confirmation, produces one editor notice for each
   other online member, resets after send, and supports explicit acknowledgement.
5. Reconnect and restart recover ordered history, unread state, and urgent
   acknowledgements from PostgreSQL without duplicating messages or notices.
6. Stored messages and backups contain ciphertext rather than readable bodies;
   unauthorized requests and live subscriptions return no message content.

## Build and run the scaffold

From the repository root:

```sh
cd services/chat-service
./mvnw verify
```

Compose supplies `DB_URL`, `DB_USERNAME`, and `DB_PASSWORD`, starts `chatDB`
first, and applies Flyway migrations when chat-service starts:

```sh
docker compose -f infra/docker-compose/docker-compose.yml up -d --build chat-service
```

The database uses local host port 5434 and a persistent directory matching the
identity and workspace convention. Set `CHAT_POSTGRES_PASSWORD` and
`CHAT_POSTGRES_DATA_PATH` in the ignored `infra/docker-compose/.env` when needed.
The default path is `/Users/sumanyadav/Desktop/Database/conflux_chat/pgdata`.
The service has no public host port. Its health endpoint is available inside
Compose at `http://chat-service:8100/actuator/health`.
