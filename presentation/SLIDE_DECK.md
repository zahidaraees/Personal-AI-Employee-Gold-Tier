# Personal AI Employee — Hackathon Slide Deck

> Presenter notes are in *italics* beneath each slide.

---

## SLIDE 1 — Title

```
┌─────────────────────────────────────────────────────┐
│                                                     │
│         🤖  Personal AI Employee                   │
│                                                     │
│   Your autonomous back-office, built in a weekend  │
│                                                     │
│              [ Team Name ]  •  Hackathon 2026       │
│                                                     │
└─────────────────────────────────────────────────────┘
```

*Open with: "What if you could hire a brilliant employee who never sleeps, never misses an email, and always asks before doing something risky?"*

---

## SLIDE 2 — The Problem

### Every founder wastes hours every day on:

| Pain Point | Time Lost / Week |
|---|---|
| Triaging emails | 5–8 hrs |
| Writing LinkedIn posts | 2–3 hrs |
| Chasing approvals | 2–4 hrs |
| Financial reconciliation | 3–5 hrs |
| Status updates & planning | 2–3 hrs |

**That's up to 23 hours — more than half a working week.**

*"This isn't a productivity problem. It's an infrastructure problem. There's no system doing the grunt work."*

---

## SLIDE 3 — The Solution

```
┌──────────────────────────────────────────────────────────┐
│                                                          │
│   Personal AI Employee                                   │
│                                                          │
│   An autonomous agent that watches your inboxes,         │
│   thinks about what to do, acts on routine tasks,        │
│   and asks a human before doing anything risky.          │
│                                                          │
│   Monitors → Decides → Acts → Audits                     │
│                                                          │
└──────────────────────────────────────────────────────────┘
```

*"It's not a chatbot you talk to. It's an employee that runs in the background and surfaces only what needs your eyes."*

---

## SLIDE 4 — Architecture (30-second tour)

```
  INPUTS                 BRAIN                   OUTPUTS
  ──────                 ─────                   ───────
  Gmail          →                         →   Plans
  WhatsApp       →    Orchestrator          →   Dashboard
  Vault/Inbox    →    + GPT-4o              →   LinkedIn Drafts
                      + Safety Layer        →   Audit Reports
                                            →   Approval Queue
                            ↕
                       MCP Server
                    (WebSocket RPC)
```

*Walk through left to right. "Events come in from three channels. The orchestrator processes every event through GPT-4o to decide the action. The safety layer intercepts anything outbound. Results land in the Vault — a plain Markdown file system."*

---

## SLIDE 5 — The Vault (File-First Design)

### Why Markdown files, not a database?

- **Zero infrastructure** — runs offline, no cloud dependency
- **Human readable** — open any file in Obsidian, VS Code, Notion
- **Git-friendly** — full audit trail with `git log`
- **Portable** — zip it, email it, back it up instantly

```
Vault/
├── Dashboard.md          ← live status board
├── Inbox/                ← drop tasks here
├── Pending_Approval/     ← AI pauses, human decides
├── Approved/ Rejected/   ← human moves file to proceed
├── Plans/                ← AI-generated action plans
├── Briefings/            ← audit & financial reports
└── SocialMedia/          ← LinkedIn drafts
```

*"The Vault is the AI's memory. It's also how the human stays in control — you approve by moving a file."*

---

## SLIDE 6 — Safety Model

```
          ┌─────────────────────────────────┐
          │   Every outbound action goes:   │
          │                                 │
          │   AI decides → writes to        │
          │   Pending_Approval/             │
          │         ↓                       │
          │   Human moves to               │
          │   Approved/ or Rejected/        │
          │         ↓                       │
          │   AI executes (or cancels)      │
          └─────────────────────────────────┘
```

### Gated actions
`send_email` · `send_whatsapp` · `publish_linkedin`
`delete_file` · `bank_transfer` · `external_api_post`

### Content filter
Blocks any output containing passwords, secrets, or financial PII before it reaches the action layer.

*"The AI never sends, posts, or deletes anything without a human saying yes. That's not a limitation — that's the product."*

---

## SLIDE 7 — Live Demo Flow

### What you're about to see:

1. **Email arrives** → AI triages, writes summary to `Needs_Action/`
2. **Task dropped in Inbox** → AI generates a structured plan
3. **LinkedIn request** → AI drafts post, routes to `Pending_Approval/`
4. **Business audit** → AI reads bank transactions + goals, produces report
5. **Subscription scan** → AI flags recurring charges in seconds

*Keep this slide visible during the demo as a map.*

---

## SLIDE 8 — Technical Stack

| Layer | Technology |
|---|---|
| LLM | GPT-4o via OpenAI API |
| Language | Python 3.11 |
| Concurrency | Threading + asyncio |
| File watching | watchdog library |
| Retries | tenacity (exponential backoff) |
| Logging | loguru (structured JSON) |
| Gmail | Google API Python Client |
| HTTP | httpx |
| MCP Server | WebSockets (JSON-RPC) |
| Vault | Plain Markdown files |

**Lines of code: ~900**  
**External services required to run: 1 (OpenAI)**

*"Deliberately minimal stack. No Docker, no Kubernetes, no database. A solo founder can run this on a laptop."*

---

## SLIDE 9 — What We Built in 48 Hours

| Module | What it does |
|---|---|
| `orchestrator.py` | Event loop, routing, graceful shutdown |
| `watchers/` | Gmail, WhatsApp, filesystem — all threading |
| `skills/` | 5 skills: task processing, planning, dashboard, LinkedIn, approvals |
| `audit/` | Business audit + subscription analyser |
| `mcp/` | WebSocket RPC server — extensible by any agent |
| `watchdog/` | Auto-restarts dead threads |
| `utils/` | Logger, retry handler, safety guardrails |
| `Vault/` | 14 folders + 4 seed knowledge files |

**Total: 21 Python files, fully wired end-to-end**

---

## SLIDE 10 — What's Next

### Short term (next sprint)
- [ ] Scheduled audit runs (daily digest at 8am)
- [ ] Slack / Teams watcher
- [ ] Web UI for the approval queue

### Medium term
- [ ] Multi-agent: delegate sub-tasks to specialist agents
- [ ] Calendar awareness (block time for approved plans)
- [ ] Bank API integration (replace manual Markdown)

### Long term vision
> One AI Employee per small business.
> Handles the ops. Humans handle the strategy.

---

## SLIDE 11 — Closing

```
┌─────────────────────────────────────────────────────┐
│                                                     │
│   "Hire" it with one command:                       │
│                                                     │
│       python orchestrator.py                        │
│                                                     │
│   It starts watching in seconds.                    │
│   It never calls in sick.                           │
│   It always asks before it acts.                    │
│                                                     │
│              github.com / your-repo                 │
│                                                     │
└─────────────────────────────────────────────────────┘
```

*Land on this slide before Q&A. Let the tagline breathe.*

---

*End of slide deck — see DEMO_SCRIPT.md for the live walkthrough.*
