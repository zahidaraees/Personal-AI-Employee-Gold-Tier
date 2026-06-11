# Personal AI Employee
### One-Pager — Hackathon 2026

---

## The Problem

Small business founders spend **20+ hours per week** on low-value operational
tasks: triaging emails, drafting posts, chasing sign-offs, reconciling finances.
Existing tools automate single tasks in isolation. Nothing connects them into a
coherent back-office that *thinks* about what to do next.

---

## The Solution

**Personal AI Employee** is an autonomous, event-driven agent that runs
continuously in the background. It monitors your inboxes, reads your company
knowledge base, makes decisions using GPT-4o, and acts — while always routing
sensitive actions through a human-approval gate.

```
Watch  →  Think  →  Act  →  Audit  →  Report
```

---

## How It Works

| Component | Role |
|---|---|
| **Watchers** | Monitor Gmail, WhatsApp, and a local Inbox folder 24/7 |
| **Orchestrator** | Routes every event through the LLM decision engine |
| **Skills** | Execute actions: plan, draft, post, approve, update |
| **Vault** | Plain Markdown file system — the AI's memory and your dashboard |
| **Safety Layer** | Blocks unsafe content; gates all outbound actions for human approval |
| **Watchdog** | Auto-restarts any crashed watcher thread |
| **MCP Server** | WebSocket RPC endpoint — any external agent can call any skill |

---

## Key Capabilities

- **Email triage** — summarises and categorises incoming emails, creates action items
- **Plan generation** — turns a brief into a structured Markdown plan with steps & timeline
- **LinkedIn ghostwriting** — drafts on-brand posts, saves for approval before publishing
- **Business audit** — reads bank transactions + goals, produces a written briefing
- **Subscription scanner** — detects recurring charges from transaction history
- **Approval workflow** — file-based human-in-the-loop: move a file to approve or reject
- **Live dashboard** — `Vault/Dashboard.md` auto-updated after every action

---

## Safety First

Every action that touches the outside world — sending emails, posting to
LinkedIn, deleting files — is intercepted and written to `Vault/Pending_Approval/`.
The human moves the file to `Approved/` or `Rejected/`. The AI never fires
without a green light. Content containing credentials or financial PII is
blocked at the content-filter layer before reaching any action.

---

## Tech Stack

Python 3.11 · GPT-4o · watchdog · tenacity · loguru · httpx ·
Google API Client · WebSockets · plain Markdown

**~900 lines of code. Zero database. Zero cloud infrastructure.**

---

## What We Built in 48 Hours

```
21 Python files across 7 modules
14 Vault directories  
4 seed knowledge base documents
1 WebSocket MCP server
3 live input watchers
5 AI skills
2 audit engines
Full safety + retry + logging stack
```

---

## What's Next

1. Scheduled briefings (daily 8am digest)
2. Slack / Teams watcher
3. Web UI for the approval queue
4. Multi-agent delegation (specialist sub-agents)
5. Direct bank API integration

---

> *"One AI Employee per small business. Handles the ops. Humans handle the strategy."*

---

**GitHub:** `github.com/your-repo/personal-ai-employee`  
**Run it:** `pip install -r requirements.txt && python orchestrator.py`
