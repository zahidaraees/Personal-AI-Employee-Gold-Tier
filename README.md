# 🤖 Personal AI Employee

An autonomous AI-powered assistant that monitors your inboxes, processes tasks,
manages approvals, generates plans, runs business audits, and keeps your Vault
up to date — all with a human-in-the-loop safety layer.

---

## Architecture

```
orchestrator.py          ← Main entry point & event router
│
├── watchers/            ← Input sources (run as background threads)
│   ├── gmail_watcher        Poll Gmail for new emails
│   ├── filesystem_watcher   Watch Vault/Inbox for new .md files
│   └── whatsapp_watcher     Poll WhatsApp Business API
│
├── skills/              ← Actions the AI can take
│   ├── process_task         LLM decision-making on any event
│   ├── plan_generator       Draft structured plans → Vault/Plans/
│   ├── dashboard_updater    Rewrite Vault/Dashboard.md
│   ├── linkedin_post        Draft + publish LinkedIn posts
│   └── approval_manager     Route sensitive actions for human sign-off
│
├── audit/               ← Scheduled intelligence
│   ├── business_audit       LLM-powered P&L / goals analysis
│   └── subscription_analyzer  Detect recurring charges
│
├── mcp/                 ← WebSocket RPC server for external agents/UIs
│   └── mcp_server
│
├── watchdog/            ← Thread health monitor & auto-restart
│   └── watchdog
│
├── utils/               ← Shared helpers
│   ├── logger               Loguru-based structured logging
│   ├── retry_handler        Tenacity exponential-backoff decorator
│   └── safety               Content filtering & approval gating
│
└── Vault/               ← File-based knowledge base (Markdown)
    ├── Dashboard.md
    ├── Company_Handbook.md
    ├── Business_Goals.md
    ├── Bank_Transactions.md
    ├── Inbox/           ← Drop tasks here as .md files
    ├── Needs_Action/
    ├── Done/
    ├── Plans/
    ├── Logs/
    ├── Pending_Approval/
    ├── Approved/
    ├── Rejected/
    ├── Briefings/
    └── SocialMedia/LinkedInDrafts/
```

---

## Quick Start

### 1. Clone & install

```bash
git clone <your-repo>
cd Personal-AI-Employee
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and fill in your API keys
```

### 3. Gmail OAuth (first run only)

Place your `credentials.json` (from Google Cloud Console) in the project root.
On first run the browser will open for OAuth consent — a `token.json` will be
saved automatically for subsequent runs.

### 4. Run

```bash
python orchestrator.py
```

The orchestrator will:
- Start all watchers in background threads
- Render an initial `Vault/Dashboard.md`
- Start the MCP WebSocket server on `ws://localhost:8765`
- Begin consuming and routing events

---

## Vault Workflow

| Action                        | Where it lands             |
|-------------------------------|----------------------------|
| Drop a `.md` task in Inbox    | Picked up by FilesystemWatcher → processed |
| Sensitive action detected     | Written to `Pending_Approval/` |
| Human approves                | Move file to `Approved/`   |
| Human rejects                 | Move file to `Rejected/`   |
| Plan generated                | Saved in `Plans/`          |
| Audit / briefing report       | Saved in `Briefings/`      |
| LinkedIn draft                | Saved in `SocialMedia/LinkedInDrafts/` |

---

## MCP Server (WebSocket RPC)

Connect any agent or UI to `ws://localhost:8765` and send JSON-RPC calls:

```json
{ "id": 1, "method": "generate_plan", "params": { "task_description": "Launch new product" } }
{ "id": 2, "method": "run_business_audit", "params": {} }
{ "id": 3, "method": "analyze_subscriptions", "params": {} }
{ "id": 4, "method": "update_dashboard", "params": {} }
{ "id": 5, "method": "request_approval", "params": { "action": "send_email", "details": {} } }
{ "id": 6, "method": "check_approval", "params": { "task_id": "20260611_120000" } }
```

---

## Safety Model

All outbound / destructive actions are gated:

- `send_email`, `send_whatsapp`, `publish_linkedin`, `delete_file`,
  `bank_transfer`, `external_api_post` → routed to `Pending_Approval/`
- Content containing passwords, secrets, or financial PII → blocked outright
- Human moves file to `Approved/` or `Rejected/` to proceed or cancel

---

## Environment Variables

| Variable                  | Default        | Description                        |
|---------------------------|----------------|------------------------------------|
| `OPENAI_API_KEY`          | —              | Required                           |
| `OPENAI_MODEL`            | `gpt-4o`       | LLM model                          |
| `GMAIL_CREDENTIALS_FILE`  | `credentials.json` | Google OAuth credentials       |
| `GMAIL_POLL_INTERVAL`     | `60`           | Seconds between Gmail polls        |
| `WHATSAPP_API_URL`        | —              | WhatsApp Business API base URL     |
| `WHATSAPP_API_TOKEN`      | —              | WhatsApp Bearer token              |
| `LINKEDIN_ACCESS_TOKEN`   | —              | LinkedIn API token                 |
| `LINKEDIN_PERSON_URN`     | —              | LinkedIn person URN                |
| `APPROVAL_TIMEOUT_HOURS`  | `24`           | Hours before approval request expires |
| `MCP_HOST`                | `0.0.0.0`      | MCP server bind host               |
| `MCP_PORT`                | `8765`         | MCP server port                    |
| `LOG_LEVEL`               | `INFO`         | Logging verbosity                  |

---

## License

MIT
