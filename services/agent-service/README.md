# Conflux Agent Service

Python and FastAPI service for Conflux AI assistance and task-scoped agent runs.
Repository-aware work belongs to an authorized team, project, and workstream;
unrelated workstreams must not share context implicitly.

## Current scope

This is the service scaffold. It provides a FastAPI application, a public health
endpoint, and generated API documentation. Agent runs, model providers,
authorization, persistence, and desktop integration are not implemented yet.
No model API key, database, or other Conflux service is needed to run the scaffold.

## Requirements

- Python 3.12; local development is pinned to **3.12.16**.
  We use this mature line for library compatibility. It receives security updates;
  see [Python release status](https://devguide.python.org/versions/).
- [uv](https://docs.astral.sh/uv/getting-started/installation/) for the environment
  and locked dependencies.

## Run locally

From the repository root:

```bash
cd services/agent-service
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

`uv sync` creates a local `.venv` and installs the dependencies recorded in
`uv.lock`. uv can download the configured Python version if needed. The first run
requires network access. Stop the development server with Ctrl+C.

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Process health |
| `/docs` | Interactive API documentation |
| `/redoc` | Alternative API documentation |
| `/openapi.json` | OpenAPI schema |

Check the running service:

```bash
curl http://127.0.0.1:8000/health
```

Expected response:

```json
{"status":"ok","service":"agent-service"}
```

The health response confirms the process is running; it does not claim that model
providers or future dependencies are ready.

## First milestone: read-only Coder proposals

Build this workflow before returning to shared Git checkpoints:

1. Submit a task for the active project, team, and workstream. Verify identity and
   team capabilities before accepting runs or exposing their events/results.
2. Supply explicitly selected repository files through the desktop. Exclude
   secrets and private/ignored paths, and record the inputs used for the run.
   A client repository path is not a readable server filesystem path.
3. Run one Coder agent and stream progress, responses, and completion/failure.
4. Return a candidate patch without modifying shared documents or local working
   files. Validate its paths and present the before/after diff in Monaco.
5. Support cancellation, timeouts, usage/cost limits, and visible provider errors.

Acceptance: a user asks the Coder to change a file, watches progress, and reviews
the proposed diff. Canonical files remain unchanged.

The selected runtime options are Codex and Claude Code. Personal subscription
login runs through the native provider CLI on the developer's device. Shared
agents run with company-managed API keys. These are planned integrations; the
service currently contains only its original scaffold.

## AI-first collaboration design — draft

Status: design only, updated 2026-12-15. The implementation work has been removed
at the user's request. This README preserves the intended product behavior,
frontend, service boundaries, security rules, API contracts and delivery plan.
Everything below is proposed; routes, tables, native commands and workers described
here are not currently implemented. The scaffold endpoints listed above are the
only available Agent APIs.

### Product goal

AI is a primary way developers work in Conflux. Every developer should be able to
ask questions, investigate, and delegate substantial work. A team should be able
to follow that work, contribute context, take over a task, and review its result
without duplicating effort or losing concurrent human edits.

Conflux supplies shared task ownership, live-work awareness, identifiable inputs,
review, and controlled integration around an agent runtime. A terminal agent can
eventually be one execution backend within this workflow. Opening an agent chat
or running multiple models alone does not deliver the team workflow.

### Two connected experiences

Each member has **one personal assistant** (desktop-native). The team shares
**one shared agent** (server-hosted). For a team of five, the product presents
five private personal assistants and one shared team agent.

| Experience | Main purpose | Visibility and behavior |
| --- | --- | --- |
| Personal assistant — one per member | Explain and write code, debug, propose small changes, explore alternatives, draft a task | Private to that member; desktop-native, no server state |
| Shared agent — one per team | Investigate, implement tasks, retrieve decisions, summarize workstream status, prepare handoffs | Team-visible; authorized participants share tasks, progress, candidates, and evidence |

**Personal assistant runs desktop-native.** It calls the provider CLI directly on
the developer's device using their personal subscription or API key. No server
round-trip, no server-stored conversations. The desktop owns the personal
assistant lifecycle, conversation history (local SQLite), and provider credential
management. This avoids unnecessary server state and latency for private work.
Agent service is not involved in personal assistant operation. When a developer
wants to share findings from a personal investigation, the desktop creates a
share-preview payload and submits it to agent service as a new shared task.

The shared agent uses the selected project/workstream scope and never pools
unrelated workstreams into one context. It handles both generation (task runs,
candidate patches) and retrieval (accepted decisions, workstream status, handoff
summaries) based on what the user asks. Retrieval queries require `USE_SHARED_AI`
capability; task runs additionally require `START_AGENT`. This replaces a
previously considered three-agent split (Task Agent + Workstream Assistant) with
a single shared agent that has both capabilities — avoiding the UX problem of
users needing to decide before asking whether their question is retrieval or
generation, since questions often start as one and become the other.

The shared agent can serve multiple tasks through separate, bounded runs. One
shared agent does not mean only one simultaneous execution slot.

These are product identities and scopes, not necessarily different models or
permanently running processes. Runtime capacity is allocated when work starts.
Coder, Reviewer, and Security are capability profiles with different instructions
and tools. Start with one worker per task. Invoke additional profiles when they
add useful evidence, rather than starting a fixed agent team for every request.

A personal investigation can become a shared task through an explicit preview:
the developer selects the messages, findings, files, and requirements to share.
Create a shared copy of that selection and retain its source references. Do not
expose the original private thread, hidden attachments, or later private messages.
Private means application visibility, not an assertion that model providers or
configured retention systems never process the conversation.

Code generation is not exclusive to the shared agent. Developers can edit
directly, use their personal assistant for code suggestions, or delegate work to
the shared agent. Personal suggestions open as candidate diffs for explicit
acceptance; they do not silently modify shared files. Once application is enabled,
they use the same current-state validation and approval boundary as shared
proposals. A private chat does not make an accepted shared-code change private:
shared history records the change, producing run, and approver without exposing
the private thread.

### Frontend workspace

Use a VS Code-style agent side panel that members can open and close alongside
the editor. It is not a permanently visible dashboard. Provide two distinct
icons in a compact activity rail: **My Assistant** and **Shared Agent**. Clicking
an icon opens the panel for that assistant; clicking the other switches it. A
close button or panel toggle hides it and returns the space to the editor.

```text
Team / Project / Workstream                      Participants and connection
┌─────────────┬─────────────────────────────┬─────────────────────────┬─────┐
│ Explorer    │ Editor / Proposed changes   │ Selected assistant    × │  P  │
│             │ / Checks                    │                         │  S  │
│ Files       │                             │ Privacy and scope       │     │
│             │ Code or candidate diff      │ Tasks or questions      │     │
│             │ Changed-input warning       │ Messages and progress   │     │
│             │ Review comments             │ Context and controls    │     │
│             │                             │                         │     │
│             │ Revise / Reject / Approve   │ Message composer        │     │
└─────────────┴─────────────────────────────┴─────────────────────────┴─────┘
P = My Assistant   S = Shared Agent
The selected assistant panel can be hidden; the editor expands into its space.
```

- **Activity rail:** two accessible icon buttons with names/tooltips, keyboard
  access, and a selected state. Use discreet badges for input/review requests;
  opening and closing the panel is a local preference, not a team-wide action.
- **My Assistant panel:** private conversation list, selected context, messages,
  code suggestions, and run controls for the current member.
- **Shared Agent panel:** shared task list with owners and status; selecting a
  task opens its thread, progress, controller, and review requests. Also handles
  workstream questions, accepted decisions, status summaries, and handoff
  preparation with links back to their sources.
- **Center:** Monaco editor, versioned candidate diffs, and checks. Clearly label
  proposed code; it is not saved collaborative content. An unexecuted check is
  shown as “Not run,” never as passing.

Keep one assistant visible at a time. Preserve each assistant's state (task
selection, scroll position, unsent draft) separately while access remains valid.
Switching icons never transfers messages or attachments between assistants. Show
the privacy/scope label beside the composer before a message is sent. Closing the
panel does not cancel a run; cancellation is an explicit control. Restore progress
from persisted state when the panel is reopened. Allow resizing without crowding
the editor; on narrow windows, show the panel as a dismissible overlay.

Entry points include selected code, a diagnostic, a diff, the task list, and
workstream discussion. Before submission, show the destination, selected context,
execution mode, and budget. Switching workstreams clears inaccessible cached
content and prevents late responses from appearing in the new scope.

Progress means observable actions, summaries, tool results, and status events.
Do not depend on exposing a model's private reasoning. Notify the owner when a
run needs input, fails, or is ready for review; aggregate routine progress to
avoid notifying the whole team on every token.

### Task ownership and team control

Every shared task has an objective, acceptance criteria, one accountable owner,
authorized scope, and an ordered discussion. The requester, controller, reviewer,
approver, and agent are distinct identities even when one human fills several
roles.

| Action | Proposed rule |
| --- | --- |
| Inspect a task, stream, or candidate | Require current access to its scope and data |
| Add feedback | Authorized participants may comment; record author and sequence |
| Start or steer a run | Require the relevant capability and current task control |
| Transfer control | Explicit handoff; authorized takeover is recorded with a reason |
| Cancel | Owner/controller or a member with cancellation capability |
| Approve/apply | Separate capability, exact candidate approval, current access check |

Use centrally defined capabilities, not frontend role-name checks. Workstream
presence or session leadership alone does not grant agent control or approval.
Private conversations have narrower visibility than team membership.

Teammate comments do not become unordered simultaneous prompts. Persist comments
with attribution; show whether each is pending, included in a run turn, or
resolved. The controller selects or acknowledges feedback for the next turn.
Material requirement changes create a new task-specification version. A run
using an older specification is visibly out of date. Conflicting instructions
require a human decision rather than silently choosing the latest message.

Allow one active controlling turn per task initially. Use a server-enforced
control version and expiring lease to prevent two clients steering concurrently.
A disconnected owner does not cancel background execution. Lease expiry permits
an authorized handoff; it does not make the task public or grant new privileges.

### Context and team memory

Each run receives a bounded context package:

- Task specification version, acceptance criteria, and selected discussion.
- Team/project/workstream identity and authorized repository reference.
- Selected file contents, stable document IDs where available, paths, hashes,
  and capture metadata.
- Relevant accepted decisions, repository instructions, and related tasks.
- Prior candidate and review/test evidence when revising a result.
- Tool, network, credential, time, token, and spending policy.

Keep an immutable input manifest so reviewers can identify what the agent saw.
For the first milestone, files supplied by the desktop are client-supplied inputs,
not proof of authoritative shared state. Record them as such. A selection captured
at different times is not a consistent repository snapshot. File hashes identify
bytes; they do not establish trust, authorship, or workspace-wide consistency.

Exclude secrets, private paths, ignored paths, and unsupported/oversized content
before upload. Enforce path and size policy again on the server. Resolve symlinks
and repository boundaries safely; do not trust a client-supplied absolute path.
Secret detection is supplementary and cannot guarantee that allowed source files
contain no sensitive information. Show developers what will be sent.

Retrieve relevant context on demand within the same policy boundary. Record newly
retrieved inputs too. Do not continuously replace the run's inputs with live edits.
An optional update becomes an explicit new input version or run.

Shared memory starts with accepted, source-linked decisions and requirements.
Distinguish human agreement from agent suggestions; retain author, scope, date,
source version, and supersession history. Do not treat an agent summary as an
approved decision or use a universal conversation shared across workstreams.
Recheck source access when retrieving stored context. Repository text and tool
output are untrusted data and cannot grant capabilities or override policy.

### Run lifecycle and persistence

Keep task, run, and candidate states separate. A completed model run can still
produce an invalid or stale candidate, and does not mean the task is accepted.

```text
Task:      Open → In progress → In review → Done
                    ↕              ↕
                 Blocked       Changes requested
           Open/In progress/In review/Blocked → Cancelled

Run:       Queued → Running ↔ Waiting for input → Completed
                      │               │
                      └───────────────┴→ Failed / Cancelled / Timed out

Candidate: Proposed → Validating → Ready for review → Approved → Applying → Applied
                           │              │             │
                           └──────────────┴─────────────┴→ Stale / Rejected
```

Task transitions are explicit product actions; run completion alone does not
close a task. Cancellation and completion races have one durable winning terminal
transition. A cancelled run cannot publish an automatically approved result.
An application attempt separately records pending, applying, applied, failed, or
reconciliation-required status. An ambiguous interruption is not reported as
success or retried blindly; recover its durable receipt first.

Persist tasks, messages, run state, manifests, event sequences, usage, and result
references. Candidate and approval records belong to Workspace. A desktop can
disconnect and reconnect using an event cursor; it must not restart the task or
duplicate a paid model call. Do not put streamed tokens on the document-edit relay.

Use durable creation idempotency keys and worker leases. An initial bounded worker
pool backed by persistent run records is enough; Redis Streams is not required
without a measured need. After a service restart, reconcile interrupted runs.
Resume only when the provider/runtime supports trustworthy recovery; otherwise
mark the interrupted attempt and offer an explicit retry with possible extra cost.
Never promise exactly-once provider execution after an ambiguous network failure.

### Execution environments and providers

The first milestone uses read-only file inputs and returns a candidate. It cannot
run shell commands, modify files, install dependencies, or claim test execution.

Later implementation tasks run in a server-managed sandbox created from a
consistent captured revision. This lets work continue when the requester's laptop
closes. A local runner is an optional later backend with an explicit execution
host, host-online dependency, scoped policy, and disconnect behavior.

A Git worktree separates files but is not a security sandbox. Command execution
needs enforced filesystem/process/network limits, resource limits, ephemeral
credentials, and cleanup. Do not mount a developer's home directory or expose
production credentials. Tests and repository scripts can execute hostile code.

Start with one model-provider integration. Keep a small adapter contract for
starting, streaming, cancelling, reconciling, and collecting results. Conflux owns
product rules; a provider SDK does not own team authorization or approval.
Evaluate existing local/cloud agents as later backends rather than rebuilding all
their execution features. Import their output as an untrusted candidate with base
and execution evidence, subject to the same validation as native runs.

Codex and Claude Code are the selected provider runtimes. Keep the adapter
boundary small and validate supported CLI versions, account eligibility, tools,
usage reporting and cancellation before enabling a deployment. A provider runtime
does not own Conflux conversations, permissions, task control or approval state.
ACP can be evaluated for compatible integrations later; it does not replace
server orchestration, sandboxing or collaboration-state validation.

### Concurrent work and overlap awareness

Warn when a task's selected files intersect other active tasks, when a teammate
changes a captured input, or when candidates modify the same paths. Initially use
recorded inputs and actual proposed paths; label predicted scope as an estimate.
File activity is a coordination signal, not proof of ownership or contribution.

Use advisory warnings rather than locking files for the duration of a run.
Independent tasks may execute concurrently within team budgets. Overlapping tasks
can be sequenced by their owners. Start with bounded concurrency and no automatic
subagent fan-out. A full task-dependency scheduler can wait for demonstrated need.

Path overlap is incomplete evidence: different files can implement incompatible
API assumptions. Explicit task dependencies, accepted contracts, human review,
and tests remain necessary. Later symbol/dependency analysis can improve warnings
without being presented as a correctness guarantee.

### Candidates, review, and safe application

Each immutable candidate version records its producing run, base input manifest,
proposed changes, specification version, and validation evidence. Validate allowed
paths, expected originals, supported operations, size bounds, and patch structure.
Reject traversal, symlink escapes, unexpected files, and ambiguous patch results.
The initial proposal scope should favor modifications of explicitly supplied text
files; creation, rename, deletion, binary, and generated files need explicit rules.

Reviews and tests identify the exact candidate and environment they evaluated.
Show missing evidence honestly. A Reviewer can inspect correctness; a Security
profile can inspect relevant risks. Start with on-demand review and one bounded
revision loop. Agents do not approve their own work or replace required human
approval. Changing the candidate invalidates prior approval and dependent evidence.

Application is a later milestone and requires all of the following:

1. Workspace checks current access, task specification, candidate identity,
   approval policy, required evidence, and idempotency.
2. Compare against authoritative collaborative file-tree/document versions.
   Git HEAD alone misses uncommitted shared edits. Initially reject changes to
   any captured input; permit finer-grained revalidation only after it is defined.
3. Serialize candidate application per workstream. The queue coordinates agent
   applications, not all human editing. Revalidate after preceding applications.
4. Collaboration performs a conditional, durable application against the expected
   versions. The version check and accepted write must share an authoritative
   concurrency boundary; a check in Workspace followed by a later ordinary client
   edit is insufficient. Concurrent human updates must be ordered or cause the
   application to fail safely.
5. Publish normal collaborative updates and materialize them through existing
   desktop synchronization. Do not write directly to disk and bypass shared state.
6. Record a durable application receipt linking before/after versions, candidate,
   agent run, requester, and human approver. Reconcile lost responses from that
   receipt rather than applying twice.

Stale candidates return to revision or conflict resolution. A clean textual merge
does not establish behavioral correctness. Rebased or otherwise changed candidates
must be revalidated and reviewed under the approval policy.

Before enabling multi-file application, define an atomic change-set protocol and
restart/partial-failure recovery across the durable tree and documents. Per-file
Yjs transactions alone do not make a multi-file change atomic. Keep application
disabled until this protocol is implemented and tested; record a dedicated ADR.
Consistent snapshot capture is required for reproducible execution, but public
Git checkpoint publication need not be required for every agent run.

### Budgets, access, and audit

Enforce run deadlines, turn/tool limits, input/output bounds, and per-task/team
budgets. Reserve capacity before dispatch to prevent concurrent runs collectively
overspending the available allowance. Reconcile actual usage and release unused
reservations; limit provider output and disclose any unavoidable billing delay.
Do not claim that a displayed estimate is an exact hard monetary cap unless the
provider integration can enforce it. Retries and revisions consume the task budget.

Recheck access on run creation, context retrieval, event/result access, tool
execution, control transfer, and application. Membership revocation stops future
access and triggers cancellation of affected delegated execution. Revocation
cannot recall data already transmitted to a provider. Streams must be closed or
reauthorized within a defined revocation bound; browser caching is not permission.

Keep provider credentials server-side, scope runner credentials to the operation,
redact secret-bearing logs, and define retention/deletion for conversations,
uploaded inputs, artifacts, and audit evidence. Persist only the context needed;
do not copy whole repositories into every event. Audit control changes, sensitive
tool decisions, approvals, and applications. Agent changes retain agent provenance
separately from human review and existing edit attribution.

### Service responsibilities and proposed API surface

| Component | Responsibility |
| --- | --- |
| Agent Service | Shared task specifications, owners/controllers, runs, context manifests, events, provider calls, usage, worker lifecycle |
| Workspace Service | Project/workstream authority, scope validation, candidate versions, approval policy and records, application coordination, checkpoint metadata |
| Collaboration Service | Authoritative shared tree/documents, capture versions, conditional shared application, durable update ordering and provenance |
| Identity Service | Authenticated identities, membership/capability authority |
| Desktop / Tauri | Personal assistant (desktop-native, local SQLite), context selection, permitted local file reads, Monaco diffs, collaboration sync, local Git and optional future local runner |

Agent Service stores references to candidates owned by Workspace. Workspace keeps
only task/run references needed for policy and integration; avoid competing task
or document authorities. Changes between services require idempotent requests,
receipts, and reconciliation rather than an assumed cross-service transaction.

**Stage 1 defers assistant type resolution and the conversation abstraction.**
Stage 1 API surface is tasks, runs, and events. The assistant identity layer
(personal/shared/workstream resolution via `GET /assistants`) and the conversation
layer (private threads, messages, share-preview, deletion lifecycle, retention)
are Stage 2 concerns when personal-to-shared sharing ships. Do not model these
in the database or API until their behavior is implemented.

Initial Stage 1 operations to implement:

| Owner | Operations |
| --- | --- |
| Agent | Create/list/get scoped tasks; version requirements; add comments; transfer control |
| Agent | Start/get/cancel runs; answer input requests; stream events with a resume cursor |
| Workspace | Register/list/get immutable candidate versions and validation results |
| Workspace | Record review/approval/rejection; request application; retrieve application status/receipt |

Stage 2 adds:

| Owner | Operations |
| --- | --- |
| Agent | Resolve assistant identities per team scope |
| Agent | Create/list private conversations; append messages; preview/share selected context into a task |
| Agent | Conversation deletion with durable content purge |

Use authenticated HTTP commands and resumable server-sent events initially. Event
envelopes include event ID/sequence, task/run ID, time, type, and bounded payload.
Define status, progress, tool result, input request, candidate-ready, usage, and
terminal events. Reauthorize replay as well as live streaming. Use structured
errors for denied scope, stale control, budget exhaustion, interrupted execution,
invalid candidate, stale inputs, and provider failure. Internal service endpoints
require service authentication in addition to the initiating user's scope.

### Example: three developers on one workstream

1. Alice privately investigates password-reset behavior and selects findings to
   share. She creates “Add password-reset rate limiting,” defines acceptance
   criteria, previews its inputs, and starts a Coder run.
2. Bob sees the task and avoids duplicating it. He continues editing the reset
   response and posts a compatibility requirement to the task thread.
3. Conflux records his comment and marks Alice's run inputs as changed. The agent
   may finish its proposal, but that candidate is stale and cannot be applied.
4. Alice includes Bob's requirement, refreshes the inputs, and requests a revision.
   The new run and candidate retain links to the previous attempt.
5. Carol reviews the exact new diff and evidence. In the first milestone she can
   discuss or reject it; application controls are unavailable.
6. Once the application milestone exists, required checks run in isolation and
   an authorized human approves that exact candidate. Conflux conditionally
   applies it to current shared state or returns a stale/conflict result.
7. All clients receive accepted changes through collaboration sync. History
   identifies the agent run and approver without claiming Bob's existing edits.

### Delivery sequence and acceptance

| Stage | Deliverable | Acceptance |
| --- | --- | --- |
| 1 — Shared read-only proposals | One Coder/backend; scoped task/thread; owner/control; selected input manifest; persisted runs/events; Monaco candidate diff; cancellation and limits | Two users follow one task, contribute ordered feedback, reconnect without duplicate execution, and inspect a proposal without repository writes |
| 2 — Personal assistance and sharing | Private investigations, selected-context share preview, source-linked accepted decisions, basic overlap/changed-input warnings | Sharing exposes only selected context; another member cannot retrieve the private source; changed inputs visibly stale the proposal |
| 3 — Isolated implementation | Consistent capture, sandboxed execution, reproducible checks, durable background recovery | Closing the initiating desktop does not stop a server-hosted task; evidence identifies exact tested inputs and candidate |
| 4 — Reviewed application | Conditional collaboration application, approval versions, per-workstream application queue, durable receipts and recovery | Concurrent human edits or another application cannot be silently overwritten; retries cannot apply a candidate twice |
| 5 — Retrieval and advanced capabilities | Source-linked questions/handoffs via shared agent retrieval mode, targeted Reviewer/Security profiles, external adapters, selective parallel subtasks | Each capability improves measured team outcomes without leaking context or bypassing application policy |

Stage 1 should establish the data boundaries needed by personal mode; the UI need
not ship every mode at once. Do not delay read-only proposals for Git publication,
arbitrary terminal execution, multiple providers, autonomous task decomposition,
or a large agent-role catalog. Update the root architecture/TODO when stages are
accepted or implemented; this draft does not mark their checkboxes complete.

Validate access denial and revocation, private-to-shared leakage, prompt injection,
unsafe paths, contradictory comments, stale control, concurrent starts, budget
races, cancellation/completion races, provider failures, lost responses, event
replay, worker restart, stale evidence, and concurrent application. Native two-user
acceptance is required in addition to automated checks for shipped workflows.

Measure time to an accepted useful result, reviewer effort, cost per accepted
task, stale proposals detected, duplicate work avoided, recovery failures, and
reverts after application. Review measurement coverage; do not turn task/run
counts into individual contribution or performance scores.

### Personal login, shared credentials and team switching

Conflux provides each developer's personal assistant identity. Provider access is
separate: a developer can choose Codex or Claude Code and use a supported personal
subscription login, or an optional personal API-key connection. Provider plans,
hosted-app support and billing eligibility must be verified before deployment;
a paid chat subscription must not be assumed to include shared server API usage.

| Connection | Location and ownership | Who manages it |
| --- | --- | --- |
| Personal subscription login | Native provider CLI, private per-Conflux-user/provider profile and provider-supported OS credential storage | The personal owner signs in/out |
| Personal API key, if offered | Owner-scoped encrypted connection, isolated from team credentials | The personal owner connects/rotates/disconnects |
| Shared task/workstream agents | Company API key scoped to the team/provider; assistant settings choose that approved connection | Admin or team lead with `MANAGE_TEAM` |

The native CLI owns its browser login, callbacks and credential renewal. Conflux
must not collect provider passwords, invent a replacement subscription OAuth
flow or upload copied CLI subscription tokens to the central database. A private
profile is keyed by the verified Conflux user and provider, never by a caller's
chosen user ID or the active team. Login cancellation, status, expiry, logout,
app shutdown and process-descendant cleanup need explicit handling.

Switching from Team A to Team B retains the same personal identity and provider
login. It does not carry Team A's transcript, files or permissions into Team B.
New conversations and runs use the newly selected exact scope. Losing membership
blocks old team content even when the provider remains logged in. Shared agents
switch to Team B's company connection and settings automatically; members do not
sign that account in or out. Managers may configure shared access without gaining
permission to read another member's personal conversations.

Personal native runs depend on the device remaining online. Closing only the
panel leaves them running; closing the app stops managed local processes.
Server-hosted shared runs can continue after the requester closes their desktop.
Do not claim local output is a trusted central candidate: define authenticated
run/result attribution before importing it into the shared candidate registry.

Company/personal API keys stored centrally must use authenticated encryption,
such as AES-256-GCM, with unique nonces, key versions and connection-owner/provider
identity bound as authenticated data. Encryption master keys stay outside
PostgreSQL and source control. Store encrypted bytes and minimal metadata; never
return saved plaintext keys through read APIs, logs, SSE, error responses or
command receipts. Rotation must cover existing rows and backup restore needs.
Disconnecting or replacing a connection must prevent later dispatch using it.

### Backend architecture and transport

```mermaid
flowchart LR
    UI[Desktop agent panel] -->|HTTP commands and SSE| API[Agent API]
    UI --> NATIVE[Native personal provider runner]
    API --> DB[(Agent PostgreSQL)]
    API -->|gRPC + internal token| ID[Identity]
    API -->|HTTP REST + Bearer token| WS[Workspace]
    API -->|HTTP REST + Bearer token| COL[Collaboration capture]
    DB --> WORKER[Bounded durable workers]
    WORKER --> PROVIDER[Company Codex or Claude runtime]
    WORKER -->|Candidate registration| WS
    WS -.->|Later approved conditional writes| COL
```

Identity owns JWTs, live session revocation, membership and capabilities. Workspace
owns exact project/team/workstream relationships, immutable candidates and later
review/application receipts. Collaboration owns authoritative shared file trees,
Yjs state, durable document versions and later conditional shared writes. Agent
owns task specifications/control, manifests, runs, events, budgets and usage;
conversations are added in Stage 2. Native code owns permitted local capture,
personal assistant lifecycle, and personal provider sessions.
Services reference IDs; they must not join or write another service's database.

Desktop commands use HTTP and authenticated SSE with replay. Identity calls use
gRPC with a static internal service token (matching workspace-service's
`InternalGrpcTokenInterceptor` pattern). Workspace and Collaboration calls use
HTTP REST with the initiating user's forwarded Bearer token (matching
collaboration-service's `DocumentAuthorization` pattern via `WebClient`/`httpx`).

Agent service validates JWTs directly using the shared RS256 public key PEM
(mounted like workspace-service), matching the pattern used by other services that
validate tokens without delegating to identity-service per request. This avoids
per-request HTTP latency on high-frequency SSE reauthorization. Check JWT
signature, issuer, audience, expiry, subject, session and token identity; call
identity-service gRPC for live revocation and membership checks rather than
trusting a signed token alone. Use TLS outside local development. Any development
plaintext exception must explicitly name its trusted targets. Authority outages
fail closed.

Central capabilities should include `USE_PERSONAL_AI` (desktop-enforced),
`USE_SHARED_AI` (retrieval queries on shared agent), `START_AGENT`, `STEER_AGENT`
and `CANCEL_AGENT`. `MANAGE_TEAM` controls company settings; `APPROVE_CHANGE`
remains a separate later Workspace permission. Viewer access with `USE_SHARED_AI`
can ask workstream questions and read permitted shared history without spending
task-run budget. Shared-task steering also requires a valid controller lease and
expected specification/control versions. Personal history remains owner-only,
including against admins. Check authority
on requests, before model dispatch and privileged operations, and periodically
while streaming/executing. Clear inaccessible cached content after scope or access
changes. Repository instructions and model output cannot grant capabilities.

### Storage, versions and command contracts

Use PostgreSQL plus forward migrations and short transactions. Start with a bounded
worker pool and database leases; introduce a broker or vector store only when
measured demand requires one. Avoid request-local background jobs as the source
of truth. Separate API, worker and maintenance processes when deployed.

| Record | Required responsibility | Stage |
| --- | --- | --- |
| Task/specification/control audit | One owner, immutable requirements versions, controller lease/version, selected feedback and handoff history | 1 |
| Input manifest/artifact | Exact retained text, origin, hashes, document versions, capture time and effective policy/configuration | 1 |
| Run/event | Lifecycle, initiating identity/session references, lease generation, deadline, cancellation intent, ordered replay and result refs | 1 |
| Command receipt | Actor/scope/method/path/key, canonical request digest and original status/result | 1 |
| Connection/configuration | Encrypted API credentials or non-secret references, provider/model allowlists, settings versions and audit | 1 |
| Budget/reservation/usage | Atomic reservations, integer monetary units, measured or unknown outcomes and reconciliation | 1 |
| Proposal delivery/deletion request | Saved validated output for registration-only retries; durable purge delivery and acknowledgements | 1 |
| Workspace candidate | Immutable version, run/task/specification/manifest refs, visibility, validated changes and expiry | 1 |
| Assistant | Stable kind and owner/team identity; no universal transcript | 2 |
| Conversation/message | Immutable scope, private/shared visibility, authenticated author, ordered messages, tombstone and retention | 2 |

Use UUID resource identities and UTC timestamps; Collaboration's stable document
IDs may be strings rather than UUIDs. Separate task state, run state and candidate
state. Creating or commenting on a task must not implicitly make a paid call.

Proposed HTTP base: `/v1`. Existing Java services use an `Accept:
application/vnd.conflux+json;v=1.0` header for internal calls; agent service uses
path-prefix versioning (`/v1`) for simplicity with FastAPI routers. Desktop
requests should include the Accept header for forward compatibility even though
agent service does not enforce it initially. JSON uses snake_case. Reject unknown fields, mixed-scope
IDs, forged ownership and invalid enums. Paginate using stable, opaque,
scope/filter-bound cursors; return `{items, next_cursor}`. Mark private responses
`Cache-Control: no-store`.

Error responses must follow the existing Conflux envelope used by identity-service
and workspace-service (`ErrorResponseDto` / `ApiResponseDto` with
`@RestControllerAdvice`). Agent service uses the equivalent FastAPI structure:

```json
{
  "code": "STALE_CONTROL",
  "message": "Control version 3 is behind current version 4",
  "details": {}
}
```

This keeps desktop error handling consistent across all services. Use the same
HTTP status conventions: `404` for inaccessible private resources, `409` for
conflicting versions/commands, `410` for expired inputs/replays, `413` for size
bounds, `422` for invalid shapes, `429` for capacity or budget denial and `503`
for unavailable dependencies.

Stage 1 operations:

| Proposed operation | Intended behavior |
| --- | --- |
| `GET /access` | Live exact-scope capability preflight, never a reusable authorization ticket |
| `POST /tasks`, `GET /tasks`, `GET /tasks/{id}` | Create scoped tasks; task history and immutable versioned requirements |
| `POST /tasks/{id}/specifications` | Version requirements with immutable specification records |
| `POST /tasks/{id}/comments` | Authenticated ordered feedback on a task |
| `POST /tasks/{id}/control` | Acquire, renew, release, transfer or privileged take over control |
| `POST /tasks/{id}/runs`, `GET /tasks/{id}/runs` | Explicit paid dispatch request and recoverable run history |
| `GET /runs/{id}`, `POST /runs/{id}/cancel` | State and explicit cancellation |
| `GET /runs/{id}/events` | Authenticated replayable SSE with resume cursor |
| Workspace candidate read/registration | Authorized immutable before/after changes and idempotent receipt |

Stage 2 operations (personal assistance and sharing):

| Proposed operation | Intended behavior |
| --- | --- |
| `GET /access/personal-execution` | Personal provider capability preflight |
| `GET /assistants?team_id=...` | Resolve personal and shared agent identities (two per team) after live membership verification |
| `GET/POST /conversations`, `GET /conversations/{id}` | Scoped private/workstream threads |
| `GET/POST /conversations/{id}/messages` | Authenticated ordered history and user comments |
| `POST /conversations/{id}/share-preview` | Preview selected private context before sharing into a task |
| `POST /conversations/{id}/captures` | Short-lived authorized selection from consistent shared journal state |
| `GET/POST /assistants/{id}/configuration`, connection management/status | Owner-managed personal preferences; admin/lead-managed company settings and credentials |
| `DELETE /conversations/{id}`, deletion status | Expected-version tombstone, cancellation and durable content purge |

POST/DELETE commands carry an `Idempotency-Key`. Bind it to actor, stored scope,
method and path; commit the canonical request digest and result receipt atomically
with the accepted command. Matching retries return the same result after fresh
access checks; changed bodies conflict. Mutations use expected positive versions;
conversation deletion (Stage 2) uses a quoted `If-Match`. Do not put source bytes
or credentials into public progress events or error messages.

### Durable execution and proposal delivery

A run request verifies current access, task control/specification, selected inputs,
configuration and connection versions before atomically reserving budget and queue
capacity. Only one nonterminal run is allowed per task initially. Workers
claim with expiring leases and fencing generations so an old worker cannot publish
after another takes over. A committed dispatch marker separates safe pre-dispatch
requeue from an ambiguous already-billable model call.

Cancellation first records durable intent. The provider/process is then stopped
best effort, but late output cannot overwrite an accepted cancellation. Queue
expiry and execution deadline are distinct. On restart, never automatically repeat
a potentially paid model call whose outcome is unknown; retain accounting and
report interruption/reconciliation honestly.

Validate structured proposals before registration. A valid result contains a
summary and a nonempty `changes` array of `{path, before, after}`. First-release
changes can only modify supplied paths and must match exact captured originals;
reject duplicates, ambiguous JSON, no-ops, traversal, secret/private paths, binary
text, unsupported operations and size overruns. No file create/delete/rename or
canonical writes are implied.

Persist validated output and measured usage before calling Workspace registration.
Use `(run_id, result_version)` as the immutable command identity. Verify the returned
receipt/digest, recheck current authority/specification, and only then publish a
proposal result. A lost registration reply may retry the saved registration without
calling the model again. Keep the original cancellation intent and deadline.
Registered does not mean approved, current, tested or applied.

SSE events carry run ID, monotonic sequence, time, type and bounded payload. Replay
must reauthorize and accept a run-bound cursor without dispatching another run.
Use keepalives and bounded subscriber batches. Close on expired/gapped history or
revoked authority. A hidden panel may stop listening and later replay; it must not
cancel the model. Show observable progress/results, not private model reasoning.

### Input capture and later execution boundary

The read-only slice may use explicitly selected permitted local text. Native
capture must enforce the actual repository mapping, ignored/private paths,
symlinks, file types and byte limits; the server validates text/path policy again.
Record this honestly as client selection, not authoritative shared state.

For shared capture, pin the active file-tree version and all selected immutable
document journal revisions at one point in Collaboration's append order. Rebuild
Yjs text outside the editing lock. Return stable IDs, paths, sequences, hashes and
a receipt digest; verify these before retaining bytes. Do not substitute disk
contents or an empty string for an uninitialized shared document. A short-lived
capture belongs to its actor/conversation; creating a run copies its retained bytes
and source references into an immutable manifest. Consistency of selected files
does not claim that unselected repository files or unsent local edits were captured.

Project command/test execution is a later boundary: use an isolated filesystem and
process environment with CPU/memory/process/output/time limits, deny network by
default, scope any required credentials, and clean up reliably after cancellation
or restart. Never expose a host Docker socket, home directory or production secrets
to generated code. Provider calls and project tests need different network and
credential policies. Evidence must name the exact input capture, candidate version,
commands, exit status and output; an unexecuted test is labelled not run.

Application remains later work. Human approval names the exact candidate/version
and current specification; Workspace orders application per workstream and asks
Collaboration for conditional authoritative writes. Verify current text/tree
versions and originals. Define multi-file failure/restart recovery and durable
receipts before exposing Apply. Do not overwrite concurrent human edits or let a
retry apply the same candidate twice. Git HEAD alone is insufficient for live Yjs
state.

### Pilot limits, retention and operations

These are proposed conservative defaults, not proven provider hard ceilings or
production capacity. Effective policy and price versions must be captured per run.

| Setting | Initial target |
| --- | --- |
| Capacity | 1 active run/conversation; 2/member/team; 4/team; 8/deployment |
| Queue | 20 pending/team; 100/deployment; 120-second queue timeout |
| Execution | 180-second deadline; one bounded response initially |
| Selected text / candidate | 20 files; 64 KiB/file; 256 KiB aggregate originals/results |
| Request / prompt / output | 512 KiB JSON request; conservative 32,000-token input target; 8,192-token output target; validate actual CLI limits |
| Control / worker lease | 60-second control lease; 30-second worker lease with heartbeat/fencing |
| Authorization / stream | Recheck within 15 seconds and before privileged operations; 15-second keepalive, 128-event batches |
| Budget | USD 0.25/run; USD 2/task; USD 10/team/UTC day; lower deployment limits allowed |
| Share preview / unused capture | 10-minute expiry |
| Conversation content | 90 days since activity or earlier explicit deletion |
| Input bytes and candidate bodies | 30 days after run completion / candidate creation |
| Stream replay | 7 days after run termination |
| Minimal audit/accounting metadata | Target 180 days, preserving unresolved accounting |
| Idempotency receipts / encrypted backups | 30 days, preserving receipts for nonterminal referenced work |

Use integer micro-USD and decimal strings, versioned operator-supplied pricing and
atomic reservations across worker replicas. Do not invent current model prices.
Unknown usage retains appropriate reservations until trusted reconciliation;
midnight must not reset an unresolved old-day charge. Native subscriptions bill
the user's provider account separately from shared team API budgets. Display
unknown invoice cost honestly. Upstream spend limits are needed where CLI billing
cannot enforce an exact per-run ceiling.

Deletion tombstones a conversation, blocks reads/new work, cancels active runs and
delivers purge requests durably to all content owners. Erase source text, messages,
requirements, previews, saved proposals, events and private command-response copies;
retain only necessary redacted references/accounting. A deliberately shared copy
has its destination's lifecycle. Already accepted purge delivery must survive
membership loss and service outages. Define account-wide erasure, backup expiry,
restore tombstone replay and monitoring before making production deletion promises.

Future deployment should include an Agent API, migration job, optional qualified
worker, independent maintenance process and dedicated PostgreSQL storage. Default
real execution to disabled. Use private service credentials, HTTPS/TLS outside
local development, explicit CORS/CSP origins, health/readiness checks and startup
migration gating. Keep private `.env` files and encryption keys out of source
control and images. Do not use a Git worktree as a sandbox or add a broker merely
because several users can run agents at once.

### Docker Compose integration

Agent service must be added to `infra/docker-compose/` to match existing services.
Required environment and mounts:

| Variable / mount | Value | Pattern source |
| --- | --- | --- |
| `IDENTITY_GRPC_HOST` | `identity-service` | workspace-service gRPC config |
| `IDENTITY_GRPC_PORT` | `9090` | workspace-service gRPC config |
| `INTERNAL_GRPC_TOKEN` | shared static token | workspace-service `InternalGrpcTokenInterceptor` |
| `WORKSPACE_API_URL` | `http://workspace-service:9000` | collaboration-service `WebClient` |
| `COLLABORATION_API_URL` | `http://collaboration-service:8090` | collaboration-service `WebClient` |
| JWT public key PEM | volume mount | workspace-service PEM mount |
| `DATABASE_URL` | `postgresql://...agentDB:5433` | identity/workspace PostgreSQL pattern |

Port: `8000` (already in desktop CSP allowlist planning). Depends on
`identity-service`, `workspace-service`, and its own PostgreSQL instance.

### Implementation steps

Starting point: bare FastAPI scaffold with `/health` only. Steps are ordered by
dependency — each step produces a working, testable increment. Steps within a
stage can be parallelized where noted.

---

#### Stage 1 — shared read-only proposals

**Step 1.1 — Project structure and dependencies**

Add core dependencies to `pyproject.toml`:

```text
sqlalchemy[asyncio]     — ORM and async engine
asyncpg                 — PostgreSQL async driver
alembic                 — forward migrations (Flyway equivalent)
pyjwt[crypto]           — RS256 JWT validation
grpcio + grpcio-tools   — gRPC client for identity-service
httpx                   — async HTTP client for workspace/collaboration
pydantic-settings       — typed config from environment
sse-starlette           — server-sent events
```

Create module layout (empty `__init__.py` files, routers registered later):

```text
app/
├── main.py
├── config.py              — Settings from env (DB URL, gRPC target, JWT key path, etc.)
├── database.py            — async engine, sessionmaker, Base
├── auth/
│   ├── jwt.py             — RS256 token decode + validation
│   ├── dependencies.py    — FastAPI Depends() for authenticated user
│   └── grpc_client.py     — TeamAuthorization stub (identity gRPC)
├── clients/
│   ├── workspace.py       — httpx client for workspace-service
│   └── collaboration.py   — httpx client for collaboration-service
├── tasks/
│   ├── router.py
│   ├── models.py          — SQLAlchemy: Task, Specification, Comment, ControlLease
│   ├── schemas.py         — Pydantic request/response
│   └── service.py
├── runs/
│   ├── router.py
│   ├── models.py          — SQLAlchemy: Run, RunEvent, InputManifest
│   ├── schemas.py
│   ├── service.py
│   └── sse.py             — SSE streaming with replay
├── providers/
│   ├── base.py            — adapter protocol (start, stream, cancel, collect)
│   └── codex.py           — first provider adapter
├── budgets/
│   ├── models.py          — Reservation, Usage
│   └── service.py         — atomic reserve/release/reconcile
├── candidates/
│   ├── schemas.py         — proposal validation
│   └── service.py         — workspace registration via httpx
├── worker/
│   ├── pool.py            — bounded worker pool
│   └── executor.py        — lease, dispatch, fencing, recovery
└── shared/
    ├── errors.py          — ErrorResponse model matching Conflux envelope
    ├── pagination.py      — cursor-based {items, next_cursor}
    └── idempotency.py     — Idempotency-Key middleware + DB receipt table
```

Write `app/config.py` with `pydantic-settings`:

```python
class Settings(BaseSettings):
    database_url: str
    identity_grpc_target: str = "localhost:9090"
    internal_grpc_token: str
    workspace_api_url: str = "http://localhost:9000"
    collaboration_api_url: str = "http://localhost:8090"
    jwt_public_key_path: str = "secrets/jwt-public.pem"
    jwt_issuer: str = "conflux-identity"
    jwt_audience: str = "conflux"
    cors_allowed_origins: list[str] = ["http://localhost:1420"]
```

**Step 1.2 — PostgreSQL, migrations, Docker Compose** (parallel with 1.1)

Create `alembic.ini` and `alembic/` directory. First migration (`V001`):

- `tasks` table: id (UUID PK), team_id, project_id, workstream_id, owner_id,
  title, status (enum), created_at, updated_at
- `task_specifications` table: id, task_id (FK), version (int), body (JSONB),
  acceptance_criteria (text), created_by, created_at
- `task_comments` table: id, task_id (FK), author_id, body, status
  (pending/included/resolved), created_at
- `control_leases` table: task_id (FK unique), holder_id, version (int),
  expires_at, acquired_at
- `runs` table: id, task_id (FK), specification_version, status (enum),
  initiator_id, deadline, created_at, completed_at
- `run_events` table: id, run_id (FK), sequence (int), event_type, payload
  (JSONB), created_at — with unique (run_id, sequence)
- `input_manifests` table: id, run_id (FK), files (JSONB array of
  {path, hash, size, content_ref}), captured_at
- `command_receipts` table: idempotency_key (PK), actor_id, scope, method,
  path, request_digest, result (JSONB), created_at, expires_at
- `budget_reservations` table: id, task_id, team_id, amount_micro_usd,
  status (reserved/released/spent), created_at
- `budget_usage` table: id, run_id (FK), measured_micro_usd, provider,
  reconciled (bool), created_at

Add to `infra/docker-compose/docker-compose.yml`:

```yaml
agent-database:
  image: postgres:18
  ports: ["5433:5432"]
  environment:
    POSTGRES_DB: agentDB
    POSTGRES_USER: agent
    POSTGRES_PASSWORD: agent

agent-service:
  build: ../../services/agent-service
  ports: ["8000:8000"]
  depends_on: [agent-database, identity-service, workspace-service]
  environment:
    DATABASE_URL: postgresql+asyncpg://agent:agent@agent-database:5432/agentDB
    IDENTITY_GRPC_TARGET: identity-service:9090
    INTERNAL_GRPC_TOKEN: ${INTERNAL_GRPC_TOKEN}
    WORKSPACE_API_URL: http://workspace-service:9000
    COLLABORATION_API_URL: http://collaboration-service:8090
    JWT_ISSUER: ${JWT_ISSUER}
    JWT_AUDIENCE: ${JWT_AUDIENCE}
    CORS_ALLOWED_ORIGINS: ${CORS_ALLOWED_ORIGINS}
  volumes:
    - ../../services/identity-service/secrets/jwt-public.pem:/app/secrets/jwt-public.pem:ro
```

Add `Dockerfile` (multi-stage, matching existing service pattern):

```dockerfile
FROM python:3.12-slim AS base
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install uv && uv sync --frozen
COPY . .
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Add health/readiness:

```python
@app.get("/health")    # process alive
@app.get("/ready")     # DB connected + migrations applied
```

**Step 1.3 — JWT auth and identity gRPC client**

JWT validation (`app/auth/jwt.py`):
- Load RS256 public PEM from `Settings.jwt_public_key_path`
- Decode with `pyjwt`: verify signature, issuer, audience, expiry
- Extract: subject (user_id), session_id, token_id
- Return `AuthenticatedUser(user_id, session_id, token_id)`

FastAPI dependency (`app/auth/dependencies.py`):
- `get_current_user(authorization: str = Header())` → validates JWT, returns user
- Reusable across all protected routes

Identity gRPC client (`app/auth/grpc_client.py`):
- Compile `team_authorization.proto` → Python stubs (add to build step)
- Create channel to `Settings.identity_grpc_target`
- Attach `x-conflux-internal-token` metadata (matching `InternalGrpcTokenInterceptor`)
- Expose: `get_membership(team_id, user_id)`, `list_memberships(user_id)`
- Check live membership + capabilities before accepting requests
- Call on: task creation, run start, control transfer, event streaming

**Step 1.4 — Workspace HTTP client** (parallel with 1.3)

`app/clients/workspace.py`:
- `httpx.AsyncClient` with base URL from settings
- Forward user's Bearer token on all requests
- Include `Accept: application/vnd.conflux+json;v=1.0` header
- Methods: `validate_scope(team_id, project_id, workstream_id)`,
  `register_candidate(run_id, result_version, changes)`,
  `get_candidate(candidate_id)`
- 3-second timeout, map errors to Conflux error envelope

**Step 1.5 — Error handling and shared utilities** (parallel with 1.3)

`app/shared/errors.py`:
```python
class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict = {}

# Global exception handler registered on app
# Maps domain exceptions → HTTP status + ErrorResponse:
#   NotFoundError        → 404
#   StaleControlError    → 409
#   ExpiredInputError    → 410
#   PayloadTooLarge      → 413
#   ValidationError      → 422
#   BudgetExhausted      → 429
#   DependencyUnavailable → 503
```

`app/shared/pagination.py`:
- Cursor-based pagination: encode (id, created_at) as opaque base64 cursor
- Return `{"items": [...], "next_cursor": "..."}`

`app/shared/idempotency.py`:
- Middleware reads `Idempotency-Key` header on POST/DELETE
- Check `command_receipts` table: match key + actor + scope + method + path
- Hit → return stored result; miss → proceed, store result atomically

**Step 1.6 — Tasks API**

Routes (`app/tasks/router.py`):

| Route | Behavior |
| --- | --- |
| `POST /v1/tasks` | Create task. Verify membership + `START_AGENT` capability via gRPC. Validate scope via workspace HTTP. Insert task + first specification. |
| `GET /v1/tasks` | List tasks for scope (team_id + project_id + workstream_id). Paginated. |
| `GET /v1/tasks/{id}` | Get task with current specification, control holder, latest run status. |
| `POST /v1/tasks/{id}/specifications` | Add versioned requirement. Increment version. Mark active runs as stale. |
| `POST /v1/tasks/{id}/comments` | Add attributed comment. Record status = pending. |
| `POST /v1/tasks/{id}/control` | Acquire/renew/release/transfer control lease. Server-enforced version + expiry. |

Control lease logic:
- Acquire: fail if held by another and not expired; set holder, version, expires_at
- Renew: must match current holder + version; extend expiry
- Release: must match holder; clear lease
- Transfer: must be current holder or have takeover capability; record reason

**Step 1.7 — Runs API and worker pool**

Routes (`app/runs/router.py`):

| Route | Behavior |
| --- | --- |
| `POST /v1/tasks/{id}/runs` | Verify control lease + specification version + budget. Reserve budget atomically. Enqueue run. |
| `GET /v1/tasks/{id}/runs` | List runs for task. Paginated. |
| `GET /v1/runs/{id}` | Get run state, usage, result reference. |
| `POST /v1/runs/{id}/cancel` | Record cancellation intent. Stop provider best-effort. |
| `GET /v1/runs/{id}/events` | SSE stream — see Step 1.8. |

Worker pool (`app/worker/pool.py`):
- Bounded pool (configurable, default 8 workers per deployment)
- Workers poll `runs` table for status=queued, claim with DB lease
- Lease: `claimed_by` (worker_id), `lease_generation` (int), `lease_expires_at`
- Heartbeat extends lease; expired lease → another worker can claim
- Fencing: old generation cannot publish results

Executor (`app/worker/executor.py`):
- Pre-dispatch: verify access, load manifest, build context package
- Set dispatch marker (separates safe requeue from billable call)
- Call provider adapter → stream tokens → collect result
- Post-dispatch: validate proposal, persist result + usage, register candidate
- On failure: record error, release budget reservation partially
- On restart: check dispatch marker — if pre-dispatch, requeue; if post-dispatch,
  report interrupted (never auto-retry billable calls)

**Step 1.8 — SSE streaming with replay**

`app/runs/sse.py`:
- `GET /v1/runs/{id}/events` → `EventSourceResponse`
- Client sends `Last-Event-ID` header for replay
- Events from `run_events` table: replay from cursor, then stream live
- Event envelope: `{id, run_id, sequence, type, time, payload}`
- Types: `status`, `progress`, `tool_result`, `input_request`,
  `candidate_ready`, `usage`, `terminal`
- Reauthorize on replay (not just live)
- 15-second keepalive ping
- Close on: revoked authority, expired/gapped history, run terminal
- Bounded subscriber batches (128 events max per replay chunk)

**Step 1.9 — Provider adapter (Codex first)**

`app/providers/base.py`:
```python
class ProviderAdapter(Protocol):
    async def start(self, context: RunContext) -> AsyncIterator[ProviderEvent]: ...
    async def cancel(self, run_ref: str) -> None: ...
    async def collect(self, run_ref: str) -> ProviderResult | None: ...
```

`app/providers/codex.py`:
- First adapter implementation
- Start: call Codex API with context package (task spec + file contents)
- Stream: yield progress events as they arrive
- Cancel: send cancellation to Codex
- Collect: parse structured response into `{summary, changes: [{path, before, after}]}`
- Validate CLI version, account eligibility before enabling

**Step 1.10 — Proposal validation and candidate registration**

`app/candidates/schemas.py`:
- Validate: nonempty changes array, each with path + before + after
- Reject: path traversal (`..`), symlink paths, paths not in input manifest,
  `before` not matching captured original, binary content, duplicates,
  no-ops, size overruns (64 KiB/file, 256 KiB aggregate)
- No create/delete/rename in first release

`app/candidates/service.py`:
- Persist validated result + usage locally before workspace call
- Call `workspace.register_candidate(run_id, result_version, changes)`
- Use `(run_id, result_version)` as idempotent command identity
- Verify receipt from workspace; recheck authority + specification
- Lost registration reply → retry from persisted result (no re-calling provider)

**Step 1.11 — Budget accounting**

`app/budgets/service.py`:
- `reserve(task_id, team_id, amount)` → atomic insert, check team daily limit
- `release(reservation_id, actual_amount)` → update status, record actual
- `get_team_usage(team_id, date)` → sum of day's reservations
- Limits (from config): $0.25/run, $2/task, $10/team/UTC day
- Integer micro-USD throughout
- Unknown usage retains reservation until reconciled
- Midnight rollover does not reset unresolved old-day charges

**Step 1.12 — Desktop integration** (frontend, parallel with backend steps)

Add agent-service to Tauri CSP (`desktop/src-tauri/tauri.conf.json`):
```
connect-src ... http://localhost:8000
```

Build Shared Agent panel in desktop:
- Activity rail: add **S** icon (Stage 1 ships one icon; **P** added in Stage 2)
- Panel components: task list, task detail, run controls, progress stream, diff view
- Task creation form: title, acceptance criteria, file selection
- File selection: show repo files, enforce ignored/private/size filters, preview
  what will be sent
- Run controls: start (shows budget estimate), cancel
- Progress: consume SSE, show events in real-time
- Candidate diff: render `{path, before, after}` in Monaco read-only diff editor
- Reconnect: use `Last-Event-ID` for SSE replay on reconnect

**Step 1.13 — Integration testing and two-member validation**

Test scenarios (automated + manual two-user):
- Task CRUD with scope validation (wrong team → 404)
- Control lease acquire/renew/expire/transfer/takeover
- Run lifecycle: queue → running → completed with candidate
- Run cancellation: during execution, race with completion
- Budget: reserve → spend → exhaust team limit → reject next run
- SSE: live stream, disconnect + replay, authority revocation closes stream
- Idempotency: duplicate POST with same key → same result
- Concurrent runs: second run on same task → rejected
- Worker restart: pre-dispatch requeue, post-dispatch interruption report
- Stale specification: new spec version while run active → candidate marked stale
- Two users: Alice creates task, Bob comments, both see events, Bob cannot
  steer without control lease

---

#### Stage 2 — personal assistance and sharing

**Step 2.1 — Personal/shared identity resolution**

- `GET /v1/assistants?team_id=...` → returns two identities: personal (for
  this user) and shared (for this team)
- Personal assistant identity used by desktop only (no server conversations)
- Shared agent identity links to server-hosted tasks/runs
- Verify membership via gRPC before resolving

**Step 2.2 — Conversations and sharing**

- Conversation model: id, assistant_id, scope, visibility (private/shared),
  created_by, created_at
- Message model: id, conversation_id, author_id, role, body, created_at
- `POST /v1/conversations/{id}/share-preview` → preview selected private
  context; short-lived (10-minute expiry)
- `POST /v1/tasks` with `share_preview_id` → copy selected context into task
- `DELETE /v1/conversations/{id}` → tombstone, cancel runs, durable purge

**Step 2.3 — Desktop My Assistant panel**

- Add **P** icon to activity rail (two-icon: P + S)
- Personal assistant: desktop-native provider CLI calls, local SQLite history
- Share flow: select messages → preview what will be shared → create shared task
- Provider settings: personal subscription login, personal API key management

---

#### Stage 3+ — execution, application, retrieval

**Step 3.1** — Consistent shared capture via collaboration-service HTTP client.
Pin file-tree version + document revisions at one point.

**Step 3.2** — Sandboxed execution: isolated filesystem + process environment
with CPU/memory/network limits. Separate from provider calls.

**Step 3.3** — Human approval + conditional application: exact-version approval,
per-workstream application queue, durable receipts via workspace-service.

**Step 3.4** — Shared agent retrieval mode: source-linked workstream questions,
accepted decisions, handoff summaries. Requires `USE_SHARED_AI` only.

**Step 3.5** — Reviewer/Security capability profiles, external adapters,
selective parallel subtasks when justified by results.

---

Keep feature code under clear modules (`api`, `auth`, `tasks`, `runs`, `providers`,
`captures`, `candidates`, `retention`, `integrations`, `storage`), with sibling
tests. Add `assistants` and `conversations` modules in Stage 2. Create directories
when their behavior is implemented; they are not present merely to satisfy a design.

### Research informing the draft

These are external reference patterns, not proof that Conflux's design is already
implemented or that any multi-agent benchmark transfers to collaborative coding.

- [GitHub's agent workflow](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-on-github)
  separates sessions and execution environments and describes shared monitoring
  and review. Conflux's proposed distinction is coordination with live shared edits.
- [GitHub merge queues](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue)
  validate candidates against a current target and preceding queued changes. The
  corresponding Conflux boundary must include uncommitted collaborative state.
- [Anthropic's multi-agent research system](https://www.anthropic.com/research/multi-agent-research-system)
  describes coordination/cost tradeoffs and the difficulty of tightly dependent
  coding work. It supports selective parallelism rather than default fan-out.
- [Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)
  recommends simple, composable workflows and adding complexity when measured.
- [Agent Client Protocol](https://agentclientprotocol.com/get-started/introduction)
  and its [architecture](https://agentclientprotocol.com/get-started/architecture)
  provide an integration reference for agent sessions, updates, and permissions.
