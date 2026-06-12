# Personal AI Employee — Gold Tier Documentation

## Architecture Overview

```
Personal-AI-Employee/
├── core/                    ← Gold Tier orchestration layer
│   ├── orchestrator.py      Entry point (replaces root orchestrator.py)
│   ├── planner.py           Multi-step LLM task planner → Vault/Plans/
│   ├── executor.py          Sequential plan executor with error isolation
│   ├── memory.py            File-backed persistent memory (seen IDs, task queue, KV)
│   └── tools_router.py      Central action dispatch + dry-run mode
│
├── integrations/            ← Gold Tier external integrations
│   └── xero_client.py       Xero OAuth2: sync transactions, invoices, P&L
│
├── skills/
│   ├── social_media.py      Facebook, Instagram, Twitter drafting + weekly summary
│   └── [existing skills]    linkedin_post, plan_generator, approval_manager…
│
├── audit/
│   ├── ceo_briefing.py      Sunday-night CEO briefing (all data sources combined)
│   └── [existing]           business_audit, subscription_analyzer
│
├── utils/
│   └── safety.py            Upgraded: payment boundaries ($50/$100 thresholds)
│
├── config.py                All env vars (Xero, social, payment limits, DRY_RUN)
├── .env.example             Full Gold Tier template
└── requirements.txt         Added: tweepy, schedule
```

---

## Gold Tier vs Silver Tier

| Feature | Silver | Gold |
|---|---|---|
| Social media | LinkedIn only | LinkedIn + Facebook + Instagram + Twitter |
| Accounting | Manual Bank_Transactions.md | Xero auto-sync (transactions + invoices + P&L) |
| CEO Briefing | On-demand audit | Automated every Sunday 21:00 |
| Memory | In-memory (lost on restart) | File-persisted (Vault/.memory/) |
| Failed tasks | Dropped | Queued → retried every 30 min |
| Approval loop | Open (no auto re-execute) | Closed (Vault/Approved/ watcher re-executes) |
| Scheduler | None | schedule: briefing, sync, social, dashboard |
| Action router | Hardcoded if/elif | Registry pattern (register_tool) |
| Sandbox mode | None | --dry-run flag or DRY_RUN=true env var |
| Payment control | Block > $0 | Auto-approve recurring <$50, require approval >$100 |
| Planning | Single-step | Multi-step ExecutionPlan with JSON + Markdown |

---

## Deployment Instructions

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your real API keys
```

### 3. Gmail OAuth2 (one-time)

```bash
# Place credentials.json from Google Cloud Console in the project root
python -c "from watchers.gmail_watcher import GmailWatcher; from queue import Queue; GmailWatcher(Queue())._authenticate()"
# Follow browser prompt — token.json will be saved automatically
```

### 4. Xero OAuth2 (one-time)

```bash
python -c "from integrations.xero_client import sync_xero_accounts; sync_xero_accounts()"
# Or use the Xero developer portal to generate your initial refresh token
# then set XERO_REFRESH_TOKEN in .env
```

### 5. Run in sandbox mode (safe testing)

```bash
python -m core.orchestrator --dry-run
```

### 6. Run normally

```bash
python -m core.orchestrator
```

### 7. One-shot commands

```bash
# Generate CEO briefing now
python -m core.orchestrator --briefing

# Run business audit + subscription scan now
python -m core.orchestrator --audit
```

---

## Scheduled Jobs

| Time | Job |
|---|---|
| Sunday 21:00 | CEO Briefing → Vault/Briefings/ |
| Monday 08:00 | Xero account sync → Bank_Transactions.md |
| Friday 17:00 | Weekly social summary drafts (all 4 platforms) |
| Daily 07:00 | Dashboard refresh |
| Every 30 min | Drain persistent task queue (retry failed tasks) |

---

## Permission Boundaries

| Condition | Decision |
|---|---|
| Recurring payment < $50 | Auto-approved |
| Any payment $50–$100 | Flagged for review, not blocked |
| Any payment > $100 | Requires human approval |
| Publish to social media | Always requires approval |
| Send email / WhatsApp | Always requires approval |
| Delete file | Always requires approval |

---

## Approval Loop (closed in Gold Tier)

1. AI decides an action requires approval → writes `Vault/Pending_Approval/approval_<id>.md`
2. Human reviews and **moves file** to `Vault/Approved/` or `Vault/Rejected/`
3. The approval loop thread (polls every 15s) detects the file in `Approved/`
4. Re-executes the original action automatically
5. Moves the file to `Vault/Done/`

---

## MCP Server — Gold Tier Methods

Connect to `ws://localhost:8765` and send JSON-RPC:

```json
{"id": 1, "method": "run_ceo_briefing", "params": {}}
```

| Method | Params | Returns |
|---|---|---|
| `update_dashboard` | `notes?` | `{status}` |
| `generate_plan` | `task_description, context?` | `{plan_file}` |
| `run_business_audit` | — | `{report_file}` |
| `analyze_subscriptions` | — | `{report_file}` |
| `run_ceo_briefing` | — | `{briefing_file}` |
| `request_approval` | `action, details, task_id?` | `{request_file}` |
| `check_approval` | `task_id` | `{status}` |
| `draft_linkedin_post` | `topic, key_points?` | `{draft_file}` |
| `draft_facebook_post` | `topic, key_points?` | `{draft_file}` |
| `draft_instagram_post` | `topic, key_points?` | `{draft_file}` |
| `draft_twitter_post` | `topic, key_points?` | `{draft_file}` |
| `sync_xero_accounts` | — | `{transactions_file}` |
| `send_xero_invoice` | `contact_name, line_items, due_date?` | `{invoice}` |
| `get_xero_summary` | — | `{revenue_30d, expenses_30d, net_profit_30d}` |
| `get_queue_depth` | — | `{queue_depth}` |
| `list_vault_files` | `folder?` | `{files[]}` |

---

## Vault Structure

```
Vault/
├── .memory/                 ← Persistent agent memory (JSON files)
│   ├── seen_ids.json        Dedup IDs per watcher (survives restarts)
│   ├── task_queue.json      Failed tasks queued for retry
│   └── kv_store.json        General key-value agent state
├── Inbox/                   ← Drop .md files here to trigger agent
├── Needs_Action/            ← Bottlenecks flagged by the agent
├── Done/                    ← Completed tasks (input for CEO briefing)
├── Plans/                   ← Execution plans (.md + .json)
│   └── Reports/             ← Executor run reports
├── Logs/                    ← agent_YYYY-MM-DD.log (JSON, 30-day retention)
├── Pending_Approval/        ← Awaiting human decision
├── Approved/                ← Human approved → auto re-executed
├── Rejected/                ← Human rejected
├── Briefings/               ← CEO_Briefing_YYYYMMDD.md (Sunday nights)
├── SocialMedia/
│   ├── LinkedInDrafts/
│   ├── FacebookDrafts/
│   ├── InstagramDrafts/
│   └── TwitterDrafts/
├── Bank_Transactions.md     ← Auto-synced from Xero
├── Business_Goals.md        ← Edit manually — read by CEO briefing
├── Company_Handbook.md      ← Context for AI decisions
└── Dashboard.md             ← Auto-generated daily summary
```

---

## Security Notes

- All credentials live in `.env` — never committed to git (`.gitignore` covers it)
- `DRY_RUN=true` prevents any real API calls — safe for demos and testing
- Safety module blocks content containing passwords, keys, `rm -rf`, wire transfer instructions
- Audit logs retained 90 days in `Vault/Logs/` (loguru rotating JSON)
- Payment boundaries enforced in `utils/safety.py::check_payment_boundary()`

---

## Lessons Learned

1. **File-backed memory beats a database for solo agents** — zero infra, Obsidian-readable, git-diffable.
2. **Closing the approval loop was the #1 Silver gap** — agents are useless if approved tasks never execute.
3. **Persistent seen_ids is non-negotiable** — in-memory dedup means every restart re-processes every email.
4. **Dry-run mode should be built day one** — retrofitting sandbox mode is painful.
5. **Register pattern > if/elif chain** — the tools_router registry makes adding new skills a one-liner.
6. **Schedule > cron** — keeping the scheduler in Python keeps it portable and visible in code review.
