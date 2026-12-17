# Conflux

> A local-first multiplayer development environment where developers and task-scoped AI agents collaborate within isolated feature workstreams.

Conflux is a collaborative desktop IDE designed for software teams working with AI.

Instead of giving every developer an isolated AI coding assistant, Conflux creates
a shared project with collaborative workstreams where team members and AI agents
can work on independent features. The long-term vision includes shared terminals,
AI-generated change review, and approval before consequential actions enter the
canonical workspace. These capabilities are at different stages of development.
The source repository remains on developers' machines.

## What works today

- A Tauri desktop editor opens local Git repositories, synchronizes documents with other team members, shows presence and cursors, and keeps local recovery state for interrupted edits.
- Projects and teams support invitations, shared workspace setup, repository downloads, file history, Git changes, and a Contributions view for authorized team managers.
- Team chat is available inside the editor. Messages appear in chronological order under date headings, with older history available on demand. Regular messages update unread counts; urgent messages interrupt the editor until opened in chat and can be acknowledged.
- A local terminal opens with Ctrl+backtick on macOS, Windows, and Linux. Personal CLI agents run on the developer's device; shared agents have team configuration, tasks, run history, and a terminal-style session view.
- Desktop HTTP, WebSocket, and agent event requests enter through Gateway Server. Identity, workspace, collaboration, agent, and chat services run behind it in the local Compose stack.

These features still depend on a running backend and a local Git checkout. The workstream model, multi-agent review pipeline, shared remote terminal, and automated AI patch application described below are product direction unless called out as implemented.

## Run locally

Requirements: Docker, Node.js 22, npm, Rust stable, and the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/) for your operating system.

1. Copy `infra/docker-compose/.env.example` to `infra/docker-compose/.env`. Replace the example passwords and tokens, set the PostgreSQL data paths for your machine, generate the chat encryption key with `openssl rand -base64 32`, and configure the required Identity Service JWT key files. See [local Compose setup](infra/docker-compose/README.md) and [Identity Service setup](services/identity-service/README.md).
2. Start the backend from the repository root:

   ```sh
   docker compose --env-file infra/docker-compose/.env -f infra/docker-compose/docker-compose.yml up -d --build
   ```

3. Start the desktop:

   ```sh
   cd desktop
   npm ci
   cp .env.example .env
   npm start
   ```

The desktop uses `VITE_GATEWAY_API_URL=http://localhost:9090` for local development. The gateway routes requests to the private services; it is the only published application port. Use an HTTPS gateway URL and update the native CSP when packaging for a remote backend. See [desktop setup](desktop/README.md) and [gateway routes](services/gatewayserver/README.md).

---

# Product Vision

Traditional AI coding tools generally follow this model:

```text
Developer A → AI Assistant A → Local Repository A

Developer B → AI Assistant B → Local Repository B

Developer C → AI Assistant C → Local Repository C
```

Each developer works independently with their own AI context.

Conflux uses a different model:

```text
                 CONFLUX WORKSPACE

       Alice          Bob          Charlie
         │             │              │
         └─────────────┼──────────────┘
                       │
                       ▼
              Shared Workspace
                       │
        ┌──────────────┼───────────────┐
        │              │               │
        ▼              ▼               ▼
      Code          Terminal          Chat
        │
        ▼
                Shared AI Team
                       │
          ┌────────────┼────────────┐
          ▼            ▼            ▼
        Coder       Reviewer      Security
        Agent         Agent         Agent
```

Humans and AI agents participate in the same logical development workspace.

Conflux synchronizes collaboration and workspace state while Git remains the durable source-control system.

---

# Updated Workstream Model

Conflux isolates parallel feature development while preserving team-wide visibility.

```text
Team -> Project -> Workstream -> Task -> Agent Runs
```

A workstream behaves like a collaborative feature branch. It owns a branch and base revision, active collaborative documents, participants, task and agent context, shared chat and terminal context, and a merge lifecycle.

A workstream represents a durable shared initiative, not every coding session or AI task. One active workstream owns a project branch; choosing an owned branch joins that workstream, while choosing an available local or remote branch can create one. Tasks and isolated AI runs remain inside the workstream. See [Workstream, Branch, and Agent Workflow](docs/workstream-workflow.md) for branch discovery, fast switching, base updates, rebase policy, and agent isolation.

```text
Project
├── Authentication workstream -> live collaboration -> Git branch/worktree
├── Payments workstream       -> live collaboration -> Git branch/worktree
└── Notifications workstream  -> live collaboration -> Git branch/worktree
```

Realtime CRDT synchronization occurs between collaborators in the same workstream. Other team members retain visibility into its status without automatically receiving every unfinished edit in their active working tree.

Workstream membership is not permanent or exclusive. An authorized project member may join, leave, switch between, or participate in multiple workstreams. A user's active workstream determines which branch, worktree, collaborative documents, terminal, and feature chat are active on that user's machine.

Suggested workstream states:

```text
CREATED -> ACTIVE -> REVIEWING -> READY_TO_MERGE -> MERGED
                        |               |
                        +-> BLOCKED     +-> CONFLICT
```

Each task creates independent Coder, Reviewer, and Security runs with workstream-specific context. An approved AI patch must be validated against the latest workstream revision before it is applied.

The collaboration scope is explicit:

| Feature | Scope |
| --- | --- |
| Members and capabilities | Team |
| Repository and Git history | Project |
| General chat | Team or project |
| Feature branch and worktree | Workstream |
| Realtime documents and presence | Workstream |
| Shared terminal and feature chat | Workstream |
| Task conversation | Task |
| Coder, Reviewer, and Security runs | Task |
| AI context | Task plus workstream |
| Merge | Workstream into project |

When a workstream merges into `main`, every project member can see that the project base has advanced. Other active workstreams are marked behind, but their files are not changed automatically. Their participants must explicitly review and update or rebase their workstream when ready.

---

# Core Principles

## Local First

Every developer maintains a local replica of the repository.

```text
Alice                         Bob

Local SSD                     Local SSD

payments-api/                 payments-api/
├── src/                      ├── src/
├── tests/                    ├── tests/
└── go.mod                    └── go.mod

          ↖               ↗
            realtime sync
          ↙               ↘

               Charlie

               Local SSD

               payments-api/
               ├── src/
               ├── tests/
               └── go.mod
```

Code reads and local editing never need to wait for a remote filesystem.

The network is used to synchronize changes between local replicas.

---

## Multiplayer by Default

A workspace belongs to a team rather than an individual developer.

Members can:

* edit code simultaneously
* see remote cursors and selections
* observe active files
* communicate through team chat
* observe agent activity
* review AI proposals
* participate in approvals
* view shared terminal output
* coordinate tasks

---

## AI as a Team Member

Conflux does not give every developer independent agents.

The workspace owns a **shared AI engineering team**.

```text
Workspace

├── Coder
├── Reviewer
└── Security
```

All developers see the same logical agents and their activity.

Agent executions are task-specific, allowing multiple tasks to run concurrently without turning the workspace into one enormous AI conversation.

---

## Humans Remain in Control

Human edits can enter the collaborative workspace immediately.

AI-generated edits follow a different path:

```text
AI generates change
        │
        ▼
Candidate Patch
        │
        ▼
Automated Review
        │
        ▼
Security Review
        │
        ▼
Human Approval
        │
        ▼
Canonical Workspace
```

The AI therefore cannot silently modify the team's canonical workspace.

---

# User Workflow

## 1. Sign In

The developer launches the Conflux desktop application and authenticates.

```text
┌──────────────────────────────────────┐
│                                      │
│               CONFLUX                │
│                                      │
│    Multiplayer AI Development        │
│                                      │
│       [ Continue with GitHub ]       │
│                                      │
└──────────────────────────────────────┘
```

---

## 2. Create or Join a Team

A user can create a team or join an existing one.

Example:

```text
Team: Payments

Alice       ADMIN
Bob         TEAM_LEAD
Charlie     DEVELOPER
David       VIEWER
```

Team membership and permissions are managed by the Identity and Team Service.

---

# Team Hierarchy

Conflux supports hierarchical roles.

Example default hierarchy:

```text
ADMIN
  │
  ▼
TEAM_LEAD
  │
  ▼
SENIOR_DEVELOPER
  │
  ▼
DEVELOPER
  │
  ▼
VIEWER
```

Roles should not be hardcoded directly into every business rule.

Conflux uses:

```text
Role
+
Capabilities
+
Leadership Priority
```

Example capabilities:

```text
OPEN_WORKSPACE

EDIT_CODE

START_AGENT

CANCEL_AGENT

RUN_TERMINAL

CONTROL_TERMINAL

APPROVE_AGENT_CHANGE

MANAGE_MEMBERS

MANAGE_ROLES

CREATE_CHECKPOINT

MANAGE_WORKSPACE
```

---

# Session Leadership

The team Admin does not need to remain online for the workspace to function.

Conflux selects an eligible online member using leadership priority.

Example:

```text
Alice       ADMIN          OFFLINE

Bob         TEAM_LEAD      ONLINE

Charlie     DEVELOPER      ONLINE
```

Bob becomes:

```text
SESSION LEADER
```

Session leadership grants operational authority without transferring ownership.

A Session Leader may be able to:

```text
✓ approve agent operations

✓ start or stop agents

✓ control workspace operations

✓ transfer terminal control

✓ create checkpoints

✓ resolve session decisions
```

but cannot automatically:

```text
✗ remove the Admin

✗ transfer ownership

✗ promote themselves to Admin

✗ delete the organization
```

---

# Opening a Workspace

Suppose Alice opens:

```text
~/projects/payments-api
```

Conflux detects:

```text
Repository

payments-api

Branch
main

HEAD
abc123
```

Alice chooses:

```text
Share Workspace with Team
```

Alice creates or selects a workstream for the feature she is developing. Other online members receive:

```text
Alice opened:

payments-api

main @ abc123

[ Join Workstream ]
```

Each active workstream maps to its own Git branch and may use a dedicated Git worktree so unfinished changes do not interfere with unrelated features.

---

# Repository Distribution

Conflux does not require its backend to permanently store the source repository.

A new workspace participant needs an initial repository copy.

When possible, this can come from:

```text
Existing Git Remote

or

Authorized Peer
```

For peer transfer:

```text
Alice
Local Repository
       │
       │ encrypted peer transfer
       ▼
Bob
Local Repository
```

After the initial synchronization, each developer operates against their own local replica.

A fundamental limitation remains:

If the repository has no external Git remote and no authorized member containing a copy is online, a completely new member cannot obtain repository bytes until a source becomes available.

---

# Real-Time Code Synchronization

Conflux does not synchronize entire files after every keystroke.

Active collaborative documents within the same workstream use a CRDT-based document model.

Reference implementation:

**Yjs**

The editing path is:

```text
Alice types
     │
     ▼
Local Editor
     │
     ▼
Local CRDT Document
     │
     ▼
Realtime Sync
     │
     ├────────────► Bob
     │
     └────────────► Charlie
```

Bob and Charlie apply the operation to their own document replicas.

Local typing never waits for network acknowledgement.

```text
KEYPRESS
   │
   ├────────────► Local editor immediately
   │
   └────────────► asynchronous synchronization
                            │
                            ▼
                         peers
```

This provides low perceived latency even when collaborators are geographically separated.

---

# Concurrent Editing

Multiple developers may modify the same document simultaneously.

Example:

```text
auth.go

18 │ func authenticate() {
19 │
20 │   validateToken()       ← Alice
21 │
...
79 │
80 │   createSession()       ← Bob
81 │
82 │ }
```

The CRDT layer merges concurrent text operations and causes connected replicas to converge toward the same document state.

Conflux should not use last-write-wins for active collaborative source documents.

---

# Presence

Collaborators can see:

* online members
* active document
* cursor location
* selections
* typing state
* session leader
* agent activity

Example:

```text
auth.go

42 │ func ValidateToken(...) {
43 │
44 │     validateExpiry()
         ↑
         Bob
```

Presence information is ephemeral and does not need permanent database storage.

---

# Git and CRDT Have Different Responsibilities

CRDT synchronization does not replace Git.

```text
CRDT

milliseconds
     │
     ▼
Realtime collaboration
```

Git provides:

```text
Git

durable history
     │
     ▼
Version control
```

A development session may contain thousands of collaborative edits before the team creates a meaningful Git checkpoint.

---

# Ownership and Contribution History (Planned)

Conflux will distinguish **who authored a change**, **who submitted an update**, **who owns the task or module**, **who created a checkpoint**, and **who reviewed it**. Editing a file does not automatically assign its ownership, and creating a shared checkpoint does not make its creator the author of every included change.

The live document relay records authenticated update submitters, server timestamps, and document sequences. Its activity API is not an authorship ledger: initialization or reconnect snapshots can contain other people's changes. An internal validator and versioned journal now support durable account-bound writers, edit provenance, and retry-safe receipts. The desktop now negotiates attributed editing for eligible new documents and preserves pending operation identities through reconnects and reopening. Initial file contents remain unknown-author imports; eligible legacy files now migrate on a clean reconnect/reopen when no collaborators remain in the room. Old records remain unverified; only future edits receive attribution. An admin/lead Contributions dashboard now reports validated account edits and links to before/after snapshots. Shared file history now provides read-only version comparisons for authorized collaborators. Explicit ownership reports, self-records, and corrections remain planned. See [the attribution journal](services/collaboration-service/ATTRIBUTION_JOURNAL.md) for compatibility and remaining work.

The user has completed native attribution/history validation. Live file initials and named remote cursors/selections are now implemented; validate them in two native clients, then progress to coordinated shared checkpoints. A read-only Git Changes panel now lists local status and HEAD-to-disk diffs; native visual acceptance remains pending. Member self-records and audited corrections remain separate reporting work. Original edit attribution must survive concurrent editing, offline work, retries, reconnects, restarts, and file renames. Imported or historical content with unverified authorship must remain explicitly unknown. Corrections must preserve the original record and an audit trail; shared work and future agent-generated changes need explicit provenance.

### Planned visibility

| Information | Who can access it |
| --- | --- |
| Team-wide contribution dashboard, member comparisons, and ownership reports | Admins and team leads within their authorized team, projects, and workstreams |
| A member's own contribution records and correction requests | That member within their authorized scope; admins and team leads in scope |
| Ordinary shared file history and debugging diffs | Collaborators with access to that document; no restricted member analytics |

Identity supplies centrally managed capabilities; backend APIs enforce them on every request, including direct links and any future exports. Session leadership alone does not grant report access. Role or membership revocation must remove report access and clear restricted views and caches. The initial Contributions report and evidence endpoints enforce current Identity membership, ADMIN/TEAM_LEAD role, VIEW_PROJECT capability, and exact Workspace scope on every request. They send `Cache-Control: no-store`; the desktop rechecks every 30 seconds while active and on focus, retaining expanded details during successful refreshes and clearing reports on failure. Shared file history separately requires VIEW_PROJECT and exact Workspace scope on every request. Self-records and corrections remain planned; the submitter activity endpoint is separate.

### Lead/admin Contributions dashboard

In the editor’s **Projects** sidebar, select a project and team, then click **Contributions** beneath the team. Reports use the active workstream, or the team’s shared workstream when none is open. The button is visible only to that team's admins and team leads. Choose **All time** (default) or a custom UTC date range of up to 366 days. **All members** shows a brief clickable member list, including admins and members with only unverified history. Select a member for one row per file per UTC day, with cumulative added/removed totals. **View changes** expands beneath that row and lets you inspect each recorded edit’s before/after snapshots. Daily rows and underlying records are independently paged in groups of 100. The centered Contributions header stays visible while the contents scroll.

For a legacy file, finish synchronization on all devices, close its tabs for all collaborators, then reopen it. The server preserves the old history as an unverified baseline and starts attributing new edits. An offline device with pending legacy changes keeps its recovery data and is asked to save a local copy and reconcile; migration never silently credits or deletes that work. Unsupported histories remain editable in legacy mode.

Reports include current and deleted files known to the shared file-tree history, using their latest recorded paths. Imported baselines, legacy authorship, and files without history are labeled separately; retries and updates with no effective changes receive no credit. Files outside that tree, unsynchronized edits, Git authorship, tasks, reviews, and tests are not covered. Deploy the updated collaboration service and restart/rebuild the desktop to use this feature. Collaboration HTTP uses the same host as `VITE_COLLABORATION_WS_URL`; configure its `CORS_ALLOWED_ORIGINS` for the client origin (default `http://localhost:5173`; packaged desktop origins must be explicitly added).

### Shared file history

Open a shared file in the editor and click the **File history** clock icon beside its tabs. A changed file gets one visible version when its tab closes; typing, pasting, autosave, and time passing do not create versions. Each tab is independent, and closing an unchanged file creates no version. There is no manual Create version button or individual-edit view. Select a saved version to inspect its fixed, read-only before/after diff and contributing accounts. The member who closed the file is shown separately as the version's creator. Identical shared content does not create duplicate versions when collaborators close it. Close requests and their exact synchronization boundaries are saved locally before a tab is removed. Offline requests finish after their pending updates synchronize, including after app restart; failed local recovery saves keep the tab open. Crashes retain document recovery without inventing a close event. Earlier update records remain available internally for recovery and attribution, but are not retroactively treated as closed-file versions. Versions use stable file IDs through renames, and the API retains deleted-file history while access remains authorized. The current UI opens history from an existing file tab.

History is available to collaborators with VIEW_PROJECT and current access to the exact team/project/workstream, including archived workstreams. It contains no team contribution totals or member rankings. Every page and diff rechecks authorization and disables caching; the desktop rechecks on focus and every 30 seconds, clearing the view on access failure. Unsynchronized local work is excluded. Unsupported legacy versions remain listed, but their diff may be unavailable. Closing History preserves the editing tabs.

Member self-records, audited correction requests, checkpoint comparisons, and task/review/agent measures remain planned.

Measures must state their definition, scope, time window, and data coverage. Retries and replay must not inflate counts; missing records must not be presented as zero contribution. Keystrokes, online time, lines changed, and commit counts do not establish overall value. Conflux will not generate a universal contribution percentage, automatic performance score, or employment recommendation. Reports can support human review alongside task difficulty, role expectations, shared work, and the member's explanation. The last editor is not automatically responsible for a regression; that requires reproducible evidence tied to an exact version.

See [the attribution architecture](docs/architecture.md#contribution-attribution-and-ownership-planned) for the implementation contract, access boundaries, and first acceptance scenario.

---

# Shared AI Team

Each project has shared logical AI roles, instantiated as independent runs for each workstream task.

Initial agents:

```text
Coder

Reviewer

Security
```

An optional Test Agent may be introduced later.

---

# Agent Responsibilities

## Coder Agent

Responsible for:

* repository investigation
* understanding tasks
* implementation planning
* code generation
* candidate patch creation
* responding to reviewer feedback
* producing revised patches

The Coder is normally the only AI role allowed to generate candidate code modifications.

---

## Reviewer Agent

Responsible for:

* reviewing Coder patches
* identifying bugs
* checking maintainability
* checking architecture
* finding edge cases
* validating implementation quality

The Reviewer does not directly modify the canonical workspace.

It returns findings to the orchestration system.

---

## Security Agent

Responsible for:

* security review
* authentication concerns
* authorization concerns
* secret exposure
* unsafe input handling
* injection risks
* dependency concerns
* insecure configurations
* dangerous execution patterns

The Security Agent also does not directly modify the canonical workspace.

---

# Multi-Agent Workflow

A developer requests:

```text
@Coder Implement password reset.
```

Conflux creates:

```text
TASK #392

Implement password reset
```

The workflow becomes:

```text
User Request
     │
     ▼
Agent Orchestrator
     │
     ▼
Coder
     │
     ▼
Candidate Patch v1
     │
     ├───────────────┐
     ▼               ▼
Reviewer          Security
     │               │
     └───────┬───────┘
             ▼
          Findings
             │
             ▼
           Coder
             │
             ▼
      Candidate Patch v2
             │
             ▼
          Tests
             │
             ▼
      Human Approval
             │
             ▼
    Canonical Workspace
```

---

# Shared Agents, Task-Specific Runs

Developers share logical agents.

```text
@Coder

@Reviewer

@Security
```

Internally, executions belong to tasks.

```text
Coder Role

├── CoderRun(Task #101)
├── CoderRun(Task #102)
└── CoderRun(Task #103)
```

This allows Conflux to process independent work concurrently.

---

# Parallel Agent Tasks

Agent tasks should not directly mutate canonical collaborative documents.

Suppose:

```text
Task #101
Modify auth.go

Task #102
Modify auth.go
```

Each task produces an isolated candidate patch.

```text
                    Shared Workspace
                          │
             ┌────────────┴────────────┐
             │                         │
         Task #101                 Task #102
             │                         │
      Candidate Patch           Candidate Patch
             │                         │
      Review + Security         Review + Security
             │                         │
      Human Approval            Human Approval
             └────────────┬────────────┘
                          ▼
                 Canonical Workspace
```

Before an approved patch is applied, Conflux validates it against the current workspace version.

Conflicting patches must be resolved rather than silently overwriting current work.

---

# Human vs AI Editing

Human editing:

```text
Developer
    │
    ▼
Editor
    │
    ▼
CRDT
    │
    ▼
Shared Workspace
```

AI editing:

```text
Agent
    │
    ▼
Candidate Patch
    │
    ▼
Reviewer
    │
    ▼
Security
    │
    ▼
Approval Policy
    │
    ▼
Shared Workspace
```

This separation is a core security principle.

---

# Approval System

Consequential AI actions may require human approval.

Example:

```text
Candidate Patch #83

Task:
Implement password reset

Files changed:
6

+183
-12

Coder       ✓ Complete

Reviewer    ✓ Passed

Security    ✓ Passed

Tests       ✓ 47/47

Required approvals:
2

Alice       ✓ Approved

Bob         ○ Waiting
```

Only after the configured policy succeeds can the patch enter the canonical workspace.

---

# Shared Terminal

Each active workstream exposes one logical shared terminal rather than one terminal for the entire project.

The terminal executes on exactly one designated machine.

```text
Alice ─────┐
           │
Bob ───────┼────► Shared Terminal
           │
Charlie ───┘
                 │
                 ▼
           Execution Host
                 │
                 ▼
                PTY
                 │
                 ▼
               Shell
```

Example:

```text
Execution Host

Bob's MacBook
```

All authorized members can observe terminal output.

Only the active terminal controller can provide interactive input.

---

# Terminal Control

Example:

```text
Terminal Controller

Bob
```

Another user may request control:

```text
Bob is controlling the terminal.

[ Request Control ]
```

The controller or Session Leader can transfer control.

```text
Transfer Control

○ Alice

● Bob

○ Charlie
```

This prevents multiple developers from sending conflicting terminal input simultaneously.

---

# AI Terminal Access

AI agents do not receive unrestricted shell access.

Prefer structured operations:

```text
RunTests

RunBuild

RunLinter

GitStatus
```

over:

```text
ExecuteAnything(command)
```

Agent command requests pass through authorization and policy validation.

```text
Agent
   │
   ▼
Command Request
   │
   ▼
Policy Engine
   │
   ├──── DENY
   │
   └──── ALLOW
          │
          ▼
    Execution Host
```

---

# Team and Workstream Chat

Conflux separates broad coordination from feature-specific discussion.

## Team chat now

Each team has one conversation inside the editor. Current team members are added
automatically through the Identity Service roster; the chat service checks
membership for message history, sending, unread counts, acknowledgements, and
live delivery. Admins and leads update membership using the existing team
controls. The team Chat action and editor chat icon open the same conversation
without closing the active file.

Messages are regular by default. They display oldest to newest, grouped by local
calendar date, with a control to load earlier pages. Unread counts appear on the
chat icon as `1` through `9`, then `9+`. The composer has an optional **Urgent**
checkbox and confirmation. An urgent message opens a centered editor notice for
other members; **Open in chat** takes them to the message. Urgent messages also
have an **Acknowledge** action in the conversation.

The Spring Boot chat service stores messages, read positions, and acknowledgements
in its own PostgreSQL `chatDB`. It encrypts message bodies at rest with AES-GCM
using keys supplied outside the database. The gateway carries chat HTTP and
WebSocket traffic (`/chat/api/**` and `/chat/ws/**`). Deployed gateways need
HTTPS/WSS. Server-managed encryption protects a copied database, but it does not
protect messages from a compromised running service with access to the keys.

Workstream-specific chat, agent mentions, and the example below describe the
longer term product direction. See the [chat service design](services/chat-service/README.md)
for its data model and security requirements.

The proposed project and workstream chat layers would support announcements
across workstreams and feature discussions with agent mentions. Mentioning an
agent profile in workstream chat could create a task whose runs inherit that
workstream's context.

Example:

```text
┌───────────────────────────────────┐
│ TEAM CHAT                         │
│                                   │
│ Alice                             │
│ I'm updating the auth handler.    │
│                                   │
│ Bob                               │
│ I'll handle tests.                │
│                                   │
│ Charlie                           │
│ @Coder check token validation.    │
│                                   │
│ ────────────────────────────────  │
│ Message team...                   │
└───────────────────────────────────┘
```

```text
# authentication

Alice:
@Coder investigate refresh-token expiry.

David:
Also check session invalidation.

CoderRun #501:
Investigating in feature/auth-refresh.
```

Supported mentions may include:

```text
@Alice

@Bob

@team

@Coder

@Reviewer

@Security

@agents
```

---

# Desktop Experience

Conflux is a desktop development environment rather than a web application packaged as a desktop shell.

Reference UI:

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│ Conflux   payments-api    main ●       Alice Bob Charlie       Agents 3/3 │
├──────────────┬──────────────────────────────────────┬───────────────────────┤
│ EXPLORER     │ auth.go                              │ TEAM                  │
│              │                                      │                       │
│ ▼ src        │ 21 func Authenticate(...) {          │ Alice                 │
│   ▼ auth     │ 22                                   │ Working on auth        │
│     auth.go  │ 23   validateToken()                 │                       │
│     token.go │        ↑ Bob                         │ Bob                   │
│              │ 24                                   │ Check line 48          │
│ ▼ tests      │ 25   createSession()                 │                       │
│              │                                      │ Security Agent        │
│              │                                      │ Found 1 issue          │
│              │                                      │                       │
│              │                                      │ Message team...        │
├──────────────┴──────────────────────────────────────┴───────────────────────┤
│ TERMINAL                                                                    │
│                                                                             │
│ $ go test ./...                                                             │
│ ok   project/auth    0.241s                                                 │
│ ok   project/users   0.192s                                                 │
│                                                                             │
├─────────────────────────────────────────────────────────────────────────────┤
│ main ●   3 users online   Coder ●   Reviewer ●   Security ●   Bob: Leader │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

# Desktop Technology

Conflux uses:

```text
Tauri 2
+
Rust
+
React
+
TypeScript
```

Recommended desktop stack:

| Purpose                 | Technology     |
| ----------------------- | -------------- |
| Desktop framework       | Tauri 2        |
| Native runtime          | Rust           |
| UI                      | React          |
| Language                | TypeScript     |
| Build tooling           | Vite           |
| Styling                 | Tailwind CSS   |
| Components              | shadcn/ui      |
| Code editor             | Monaco Editor  |
| Collaborative documents | Yjs            |
| Terminal UI             | xterm.js       |
| Server/API state        | TanStack Query |
| UI state                | Zustand        |

---

# Local Runtime

Every Conflux installation contains a trusted native runtime implemented through Tauri/Rust.

```text
Conflux Desktop

React / TypeScript
       │
       ▼
Tauri Commands
       │
       ▼
Rust Local Runtime
       │
       ├── Filesystem
       ├── Git
       ├── PTY
       ├── Workspace
       ├── Local synchronization
       ├── Peer transport
       └── Secure credential storage
```

React should not receive unrestricted filesystem or shell access.

Sensitive native operations go through controlled Tauri commands.

---

# State Ownership

Different types of state require different synchronization mechanisms.

```text
Active source documents
        │
        ▼
       CRDT


Cursor / presence
        │
        ▼
Ephemeral realtime events


Team chat
        │
        ▼
PostgreSQL + realtime events


Repository history
        │
        ▼
       Git


Initial repository transfer
        │
        ▼
Git Remote / Peer Transfer


AI proposals
        │
        ▼
Structured Candidate Patches


Terminal
        │
        ▼
Per-Workstream Execution Host + PTY Stream


Authorization
        │
        ▼
RBAC + Policy Engine
```

---

# Backend Architecture

The current backend has a Java gateway, Java identity, workspace, collaboration,
and chat services, and a Python agent service. They remain separate because they
own different state and have different latency and scaling requirements.

```text
                         CONFLUX DESKTOP
                    Tauri + React + TypeScript
                              │
                  REST / WebSocket / SSE
                              │
                       GATEWAY SERVER
                              │
          ┌───────────┬───────┼────────┬───────────┐
          ▼           ▼       ▼        ▼           ▼
      IDENTITY    WORKSPACE   CHAT  COLLABORATION  AGENT
      auth/team   projects   team     Yjs and     tasks/runs
      membership  Git state  messages presence   AI providers
```

Internal gRPC supports authorization checks between services. Each backend owns
its data; the desktop connects through the gateway. See [gateway routes](services/gatewayserver/README.md)
and [Compose services](infra/docker-compose/README.md).

---

# Collaboration Service

**Language:** Java

**Framework:** Spring WebFlux with Reactor Netty

The Collaboration Service owns the latency-sensitive realtime path. It does not own durable team, project, task, or Git business rules.

Primary question:

> Which authorized clients are connected, and how do their live changes converge?

Responsibilities:

```text
Presence

WebSocket connections

Realtime workstream events

CRDT update relay

Active document sessions

Cursor synchronization

Reconnect / resynchronization

Workstream room membership after join authorization

Realtime workstream chat fanout

Terminal output fanout
```

Yjs updates use binary WebSocket frames and are treated as opaque data by the first server implementation. Database access and service-to-service calls never occur for each keystroke.

---

# Identity and Team Service

**Language:** Java

**Framework:** Spring Boot

The existing Java identity service provides the authentication foundation and grows to own team-level identity, authorization, and leadership rules.

Primary question:

> Who is this user, and what are they allowed to do?

Responsibilities:

```text
Authentication

User registration and verified email identities

Local and external identities

JWT sessions, refresh rotation, logout, and revocation

Authentication rate limiting and security cleanup

Teams, invitations, and membership

Capabilities and leadership priority

Team membership checks used by chat
```

The Collaboration Service consumes the authenticated identity and applies team/workstream authorization when a client joins a realtime room.

---

# Chat Service

**Language:** Java

**Framework:** Spring Boot

The Chat Service owns one conversation per team, message history, read positions,
urgent acknowledgements, and live delivery. It checks current membership through
Identity Service and stores encrypted message bodies in its dedicated PostgreSQL
database. The desktop reaches its REST and WebSocket endpoints through Gateway
Server. Workstream chat and agent mentions are future extensions.

---

# Agent Service

**Language:** Python

**Framework:** FastAPI with an asynchronous HTTP/event-streaming runtime

The current service exposes team-scoped shared agent configuration, tasks, runs,
event streams, and provider integration. The desktop also hosts personal CLI
agents and interactive terminal sessions. The reviewed patch and approval
pipeline below is a target design, not a completed workflow.

The Agent Service owns AI execution and orchestration.

Primary question:

> What should the AI engineering team do next?

Responsibilities:

```text
Agent profiles for Coder, Reviewer, and Security

Task-scoped CoderRun, ReviewerRun, and SecurityRun instances

Task lifecycle

Parallel agent execution

LLM integration

Context management

Tool selection

Tool calls

Worker pools

Retries

Timeouts

Cancellation

Agent event streaming

Usage accounting

Cost controls

Prompt-injection protection
```

Agent runs are scoped to a task and its workstream. Runs in unrelated workstreams do not share conversation or repository context. Redis Streams may be added only when in-process execution no longer meets measured durability or scaling needs.

---

# Workspace Service

**Language:** Java

**Framework:** Spring Boot

The Workspace Service owns durable workspace and development-operation semantics.

Primary question:

> What is the current development workspace, and how can it safely be manipulated?

Responsibilities:

```text
Workspace metadata

Projects and workstreams

Workstream lifecycle and participants

Repository metadata

Repository synchronization metadata

Git state

Branches

Local worktree mapping and policy

Git checkpoints

File metadata

Document metadata

Workspace versions

Workspace snapshots

Diff generation

Candidate patches

Patch validation

Patch application

Approval workflows

Approval quorum

Build definitions

Test definitions

Command policies

Terminal control permissions

Terminal-session metadata

Execution-host coordination

Workspace consistency checks

Cross-workstream path and line-range overlap detection

Update-from-base and merge lifecycle
```

The Java Workspace Service records shared metadata and policy. The trusted Tauri/Rust runtime performs filesystem, Git-worktree, and PTY operations on each developer machine. The Workspace Service is not placed in the realtime keystroke path.

---

# Critical Realtime Path

Typing must remain extremely lightweight.

Do not route every keystroke through all backend services.

Correct path:

```text
Alice
 │
 ▼
Local Yjs
 │
 ▼
Realtime Collaboration Service
 │
 ▼
Local Yjs
 │
 ▼
Bob
```

Avoid:

```text
Alice
 │
 ▼
Collaboration
 │
 ▼
Workspace Java
 │
 ▼
Database
 │
 ▼
Collaboration
 │
 ▼
Bob
```

The second architecture adds unnecessary latency and failure points.

---

# Data Layer

Development may use one PostgreSQL server with isolated service databases or schemas.

```text
PostgreSQL

├── collaboration_db
│
├── identity_db
│
├── agent_db
│
└── workspace_db
```

Each service owns its data.

Services must not directly query another service's tables. When a cross-service call is required, it uses an explicit versioned contract; gRPC is introduced only when its operational cost is justified.

Redis is used for:

```text
Presence

Pub/Sub

Realtime fanout

Agent queues

Redis Streams

Short-lived distributed state

Caching
```

Redis is not the primary source of durable business data.

---

# Protocol Buffers

Reference structure:

```text
proto/

├── collaboration/
│   └── v1/
│       └── collaboration.proto
│
├── identity/
│   └── v1/
│       └── identity.proto
│
├── agent/
│   └── v1/
│       └── agent.proto
│
├── workspace/
│   └── v1/
│       └── workspace.proto
│
└── common/
    └── v1/
        ├── user.proto
        ├── workspace.proto
        ├── task.proto
        ├── patch.proto
        └── error.proto
```

Buf is used for:

```text
Proto linting

Code generation

Breaking-change detection

Java generation

Python generation
```

---

# Repository Layout

The current top-level layout is:

```text
desktop/                 Tauri and React editor
services/
  gatewayserver/         Desktop API and WebSocket entry point
  identity-service/      Accounts, teams, invitations, authorization
  workspace-service/     Projects, workstreams, repository metadata
  collaboration-service/ Realtime documents and presence
  agent-service/         Shared agent tasks and runs
  chat-service/          Encrypted team messages and live delivery
infra/docker-compose/    Local service and database stack
docs/                    Design and workflow documents
```

The expanded tree below is a **proposed architecture**, not a literal listing of
directories in this checkout.

```text
conflux/
│
├── desktop/
│   │
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── layouts/
│   │   │
│   │   ├── editor/
│   │   │   ├── monaco/
│   │   │   ├── collaboration/
│   │   │   ├── cursors/
│   │   │   └── documents/
│   │   │
│   │   ├── explorer/
│   │   ├── terminal/
│   │   ├── chat/
│   │   ├── agents/
│   │   ├── teams/
│   │   ├── workspace/
│   │   ├── approvals/
│   │   ├── presence/
│   │   ├── hooks/
│   │   ├── stores/
│   │   ├── api/
│   │   └── types/
│   │
│   ├── src-tauri/
│   │   ├── src/
│   │   │   ├── filesystem/
│   │   │   ├── git/
│   │   │   ├── terminal/
│   │   │   ├── workspace/
│   │   │   ├── sync/
│   │   │   ├── peer/
│   │   │   ├── security/
│   │   │   ├── credentials/
│   │   │   └── commands/
│   │   │
│   │   ├── Cargo.toml
│   │   └── tauri.conf.json
│   │
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts
│
├── services/
│   │
│   ├── collaboration/
│   │   ├── src/
│   │   │   ├── main/java/conflux/collaboration/
│   │   │   │   ├── presence/
│   │   │   │   ├── realtime/
│   │   │   │   ├── documents/
│   │   │   │   └── rooms/
│   │   │   └── test/
│   │   ├── pom.xml
│   │   └── Dockerfile
│   │
│   ├── identity/
│   │   ├── src/
│   │   │   ├── main/
│   │   │   │   ├── java/
│   │   │   │   │   └── conflux/
│   │   │   │   │       ├── auth/
│   │   │   │   │       ├── teams/
│   │   │   │   │       ├── members/
│   │   │   │   │       ├── roles/
│   │   │   │   │       ├── leadership/
│   │   │   │   │       ├── chat/
│   │   │   │   │       └── grpc/
│   │   │   │   └── resources/
│   │   │   └── test/
│   │   ├── pom.xml
│   │   └── Dockerfile
│   │
│   ├── agent/
│   │   ├── src/
│   │   │   └── conflux_agent/
│   │   │       ├── orchestrator/
│   │   │       ├── profiles/
│   │   │       ├── runs/
│   │   │       ├── tasks/
│   │   │       ├── llm/
│   │   │       ├── context/
│   │   │       ├── tools/
│   │   │       ├── policies/
│   │   │       └── usage/
│   │   ├── tests/
│   │   ├── pyproject.toml
│   │   ├── uv.lock
│   │   └── Dockerfile
│   │
│   └── workspace/
│       ├── src/
│       │   ├── main/
│       │   │   ├── java/
│       │   │   │   └── conflux/
│       │   │   │       ├── workspace/
│       │   │   │       ├── repository/
│       │   │   │       ├── documents/
│       │   │   │       ├── git/
│       │   │   │       ├── patches/
│       │   │   │       ├── tests/
│       │   │   │       ├── terminal/
│       │   │   │       ├── execution/
│       │   │   │       ├── policy/
│       │   │   │       └── grpc/
│       │   │   │
│       │   │   └── resources/
│       │   │
│       │   └── test/
│       │
│       ├── pom.xml
│       └── Dockerfile
│
├── proto/
│   ├── collaboration/
│   │   └── v1/
│   │       └── collaboration.proto
│   │
│   ├── identity/
│   │   └── v1/
│   │       └── identity.proto
│   │
│   ├── agent/
│   │   └── v1/
│   │       └── agent.proto
│   │
│   ├── workspace/
│   │   └── v1/
│   │       └── workspace.proto
│   │
│   └── common/
│       └── v1/
│           ├── user.proto
│           ├── workspace.proto
│           ├── task.proto
│           ├── patch.proto
│           └── error.proto
│
├── infrastructure/
│   ├── docker/
│   ├── postgres/
│   ├── redis/
│   ├── monitoring/
│   │   ├── prometheus/
│   │   ├── grafana/
│   │   └── tempo/
│   │
│   └── scripts/
│
├── docs/
│   ├── architecture/
│   ├── adr/
│   ├── api/
│   ├── security/
│   └── diagrams/
│
├── .github/
│   └── workflows/
│       ├── desktop.yml
│       ├── collaboration.yml
│       ├── identity.yml
│       ├── agent.yml
│       ├── workspace.yml
│       └── proto.yml
│
├── buf.yaml
├── buf.gen.yaml
├── docker-compose.yml
├── Makefile
├── README.md
└── LICENSE
```

---

# Technology Stack (Current and Planned)

This table includes target components discussed in the architecture sections.
Consult each service manifest for its current dependencies.

| Area                    | Technology                   |
| ----------------------- | ---------------------------- |
| Desktop                 | Tauri 2                      |
| Native desktop runtime  | Rust                         |
| Frontend                | React                        |
| Frontend language       | TypeScript                   |
| Build tooling           | Vite                         |
| Code editor             | Monaco Editor                |
| Collaborative documents | Yjs / CRDT                   |
| Terminal UI             | xterm.js                     |
| Styling                 | Tailwind CSS                 |
| Components              | shadcn/ui                    |
| UI state                | Zustand                      |
| API state               | TanStack Query               |
| Realtime collaboration  | Java / Spring WebFlux       |
| Agent backend           | Python / FastAPI             |
| Initial agent runtime   | OpenAI Agents SDK for Python |
| Identity and team       | Java / Spring Boot           |
| Workspace backend       | Java / Spring Boot           |
| Java framework          | Spring Boot                  |
| Internal RPC            | gRPC                         |
| Contracts               | Protocol Buffers             |
| Proto tooling           | Buf                          |
| Desktop API             | REST                         |
| Realtime transport      | WebSockets                   |
| Database                | PostgreSQL                   |
| Cache / ephemeral state | Redis                        |
| Async jobs              | Redis Streams                |
| Authentication          | GitHub OAuth                 |
| Source control          | Git                          |
| Java Git integration    | JGit / controlled native Git |
| Containers              | Docker                       |
| Local infrastructure    | Docker Compose               |
| CI/CD                   | GitHub Actions               |
| Telemetry               | OpenTelemetry                |
| Metrics                 | Prometheus                   |
| Dashboards              | Grafana                      |
| Distributed tracing     | Tempo                        |

---

# Example Complete Workflow

Alice, Bob, and Charlie belong to the same team.

```text
Alice       ADMIN

Bob         TEAM_LEAD

Charlie     DEVELOPER
```

Alice opens:

```text
payments-api
```

Alice selects the Authentication workstream, backed by its own branch/worktree.

Bob joins the Authentication workstream while Charlie continues in the independent Payments workstream.

Alice and Bob synchronize active Authentication documents without receiving Charlie's unfinished Payments edits.

Bob asks:

```text
@Coder Implement password reset.
```

Conflux creates:

```text
Task #392
```

Coder investigates the current Authentication workstream.

Meanwhile Alice continues editing another file.

Her changes propagate to Bob and become visible to the agent through the latest Authentication workstream state.

Coder produces:

```text
Candidate Patch v1
```

Reviewer analyzes it.

Security analyzes it.

Reviewer finds an edge case.

Security finds no critical vulnerability.

Coder creates:

```text
Candidate Patch v2
```

Tests run on the designated execution host.

```text
47 / 47 tests passed
```

Conflux requests two approvals.

```text
Alice       ✓

Bob         ✓
```

The patch is validated against the latest workspace state.

If no conflicting changes exist, it enters the current collaborative workstream.

The CRDT synchronization layer propagates affected document changes.

```text
                    Approved Patch
                          │
                          ▼
              Authentication Workstream
                          │
                  ┌───────┴───────┐
                  ▼               ▼
                Alice            Bob
```

Every participant in the Authentication workstream now sees the accepted code.

A Git checkpoint captures the durable workstream state, which can later enter review and merge into `main`.

---

# Security Model

Conflux treats AI output as untrusted.

Important principles:

```text
No unrestricted AI filesystem access

No unrestricted AI shell access

Human approval for consequential changes

Explicit tool capabilities

RBAC

Workspace path validation

Patch validation

Repository isolation

Command policies

Audit logging

Secure credential storage

Least-privilege OAuth scopes

Rate limiting

LLM cost limits

Agent cancellation

Agent timeouts

Prompt-injection defenses
```

Repository contents themselves must also be treated as potentially hostile input to agents.

Instructions contained inside source files must never override Conflux's system policies or tool authorization rules.

---

# Failure Scenarios

Conflux must eventually handle:

```text
Member disconnects

Session Leader disconnects

Execution Host disconnects

Network partition

WebSocket reconnect

CRDT resynchronization

Concurrent edits

Agent cancellation

Agent failure

LLM timeout

Peer unavailable

Patch conflicts

Workspace version mismatch

Terminal process failure

Redis failure

Service restart
```

These should be treated as normal distributed-system states rather than exceptional edge cases.

---

# Development Strategy

The first milestone should contain **no AI**. The milestones below describe the overall product progression; attribution and close-triggered file history are implemented, and live cursors/file initials are ready for native validation, followed by shared Git checkpoints, terminals, and agents. Advanced contribution reporting depends on the relevant task, review, and checkpoint workflows.

## Milestone 1 - Multiplayer Editor

Build:

```text
Two desktop clients

        ↓

Join same hardcoded workstream

        ↓

Open same document

        ↓

Alice types

        ↓

Bob sees change

        ↓

Bob types simultaneously

        ↓

Alice sees change

        ↓

Both documents converge

        ↓

Both local files persist correctly
```

Reconnect synchronization, attribution, and close-triggered file history are implemented. Live remote cursors, selections, and file initials are implemented; validate them in two native clients before shared Git checkpoints.

If this layer is unreliable, AI agents will only make the system harder to debug.

---

## Milestone 2 - Team System

Implement:

```text
Authentication

Teams

Membership

RBAC

Hierarchy

Session leadership

Presence

Team chat
```

---

## Milestone 3 - Projects and Workstreams

Implement:

```text
Repository detection

Project registration

Workstreams mapped to Git branches/worktrees

Workstream switching and isolation

Git state

Repository metadata

Workstream versions

Initial repository synchronization

File explorer

Git checkpoints
```

---

## Milestone 4 - Shared Terminal

Implement:

```text
xterm.js

Local PTY

Execution Host

Terminal streaming

Terminal controller

Control transfer

Disconnect handling
```

---

## Milestone 5 - Agent Foundation

Implement:

```text
Agent Service

Task lifecycle

LLM provider

Tool calling

Agent events

Coder Agent

Candidate patches
```

---

## Milestone 6 - Multi-Agent Pipeline

Add:

```text
Reviewer Agent

Security Agent

Parallel execution

Review findings

Patch revision

Testing pipeline
```

---

## Milestone 7 - Human-in-the-Loop

Implement:

```text
Approval policies

Approval quorum

RBAC integration

Patch validation

Conflict detection

Canonical workspace application

Audit history
```

---

## Milestone 8 - Production Engineering

Add:

```text
Distributed tracing

OpenTelemetry

Prometheus

Grafana

Structured logging

Rate limiting

Retry policies

gRPC deadlines

Circuit breaking where appropriate

Idempotency

Load testing

Integration testing

Security testing

CI/CD

Production deployment
```

---

# Non-Goals for the Initial Version

The first version should not attempt to implement:

```text
Full VS Code replacement

Every programming language

Fully decentralized P2P infrastructure

Arbitrary AI shell access

Automatic synchronization of every repository file on every keystroke

Custom CRDT implementation

Custom Git implementation

Unlimited autonomous agents

Automatic merge of every patch conflict
```

Conflux should initially synchronize **active collaborative documents** and expand workspace synchronization carefully.

---

# Project Goals

Conflux is intended to explore production-grade engineering concepts including:

```text
Distributed systems

Realtime systems

Collaborative editing

CRDTs

Microservices

Java concurrency, virtual threads, and reactive streams

Java / Spring Boot

Python async agent orchestration

Rust native development

Tauri

React

TypeScript

gRPC

Protocol Buffers

WebSockets

Peer-to-peer networking

PostgreSQL

Redis

Git internals

Authentication

RBAC

Leader coordination

Human-in-the-loop AI

Multi-agent orchestration

LLM tool calling

Secure code execution

Observability

Containerization

CI/CD
```

---

# What Makes Conflux Different

Conflux is not intended to be another single-user AI coding assistant.

Its core model is:

```text
Humans
   +
Shared Code
   +
Per-Workstream Terminal
   +
Shared Communication
   +
Shared AI Engineering Team
```

All operating inside isolated collaborative workstreams with project-wide visibility.

The goal is not simply:

```text
AI writes code.
```

The goal is:

```text
Developers and AI agents
collaborate on the same codebase,
at the same time,
with shared context,
shared visibility,
controlled execution,
and human authority.
```

---

# Status

**Active development.** The desktop, gateway, and five downstream services are present.
Authenticated collaborative editing, durable receipts, SQLite recovery, team
presence, invitations, shared workspace setup, repository download, file history,
Git Changes, and the manager Contributions view are implemented. Team chat now
provides encrypted storage, live delivery, unread counts, urgent editor notices,
acknowledgements, chronological messages, and date-grouped history.

The desktop includes a local terminal, personal CLI agents, and shared agent
configuration, tasks, runs, and interactive terminal sessions. The larger
workstream lifecycle, shared remote terminal, multi-agent review pipeline,
approval flow, and safe automated patch application described above remain
design goals. Consult each service's code and tests for the exact currently
supported API surface.

---

# Conflux
