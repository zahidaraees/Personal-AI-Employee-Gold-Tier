# Live Demo Script
## Personal AI Employee — Hackathon Presentation

**Total demo time: 5–7 minutes**  
**Pre-requisite:** `python orchestrator.py` already running in a terminal. Vault open in a file explorer or Obsidian on the side.

---

## PRE-DEMO CHECKLIST (do this 10 min before)

- [ ] Terminal open at `Personal-AI-Employee/`, orchestrator running
- [ ] File explorer / Obsidian showing `Vault/` folder tree
- [ ] `Vault/Inbox/` empty
- [ ] `Vault/Pending_Approval/` empty
- [ ] `.env` has a valid `OPENAI_API_KEY`
- [ ] Font size bumped to 18+ for readability
- [ ] Browser tab open at `Vault/Dashboard.md` (preview mode)

---

## BEAT 1 — "It's already running" (30 sec)

**Show:** Terminal with orchestrator output.

**Say:**
> "The system is already live. Three watchers are running in the background —
> Gmail, WhatsApp, and a filesystem watcher. A watchdog monitors all three
> and restarts any that crash. And there's a WebSocket MCP server on port 8765
> so external agents can call any skill remotely."

**Point to:** the startup log lines showing each component coming online.

---

## BEAT 2 — Drop a task in the Inbox (60 sec)

**Action:** Create a new file `Vault/Inbox/launch_email_campaign.md` with this content:

```markdown
# Task: Email Campaign for Product Launch

We need to send an announcement email to our 2,000-person list about
the v2 launch next Friday. Include early-access offer, pricing change,
and new feature highlights.
```

**Say:**
> "I just dropped a task into the Inbox — same as forwarding an email or
> pasting a brief. Watch the terminal."

**Point to:** terminal showing `FilesystemWatcher` emitting the event, then `process_task` calling GPT-4o, then the decision coming back.

**Expected output:** a `plan_YYYYMMDD_HHMMSS.md` appears in `Vault/Plans/`

**Open the plan file and read the first two lines aloud.**

> "In about 3 seconds, the AI read the task, decided 'this needs a plan',
> called GPT-4o, and wrote a structured action plan with steps, timeline,
> and success criteria. Dashboard is already updated."

---

## BEAT 3 — LinkedIn post draft (60 sec)

**Action:** Create `Vault/Inbox/linkedin_idea.md`:

```markdown
# LinkedIn Post Request

Write a post about how AI is changing the way small businesses handle
operations. Key points: automation of repetitive tasks, human-in-the-loop
safety, Markdown-based simplicity.
```

**Say:**
> "Now a LinkedIn request. The AI recognises this as a social media task."

**Point to:** terminal — action routed to `draft_linkedin_post`.

**Open** `Vault/SocialMedia/LinkedInDrafts/draft_*.md`

**Read the hook line aloud.**

> "Professional, on-brand, under 1,300 characters. But it doesn't post it —
> it goes to the draft folder. Nothing ever publishes without a human saying yes."

---

## BEAT 4 — Approval workflow (45 sec)

**Say:**
> "Here's the safety model in action. Let's simulate a sensitive action —
> say the AI wants to send an email on your behalf."

**Action:** In a Python REPL or by creating a file, trigger `request_approval`:

```python
# run in a quick python -c or show the code
from skills.approval_manager import request_approval
request_approval("send_email", {"to": "client@example.com", "subject": "Follow-up"})
```

**Point to:** `Vault/Pending_Approval/approval_*.md` appearing.

**Open the file.**

> "The AI wrote a clear approval request — what action, what the details are,
> and instructions for how to approve or reject. You just move the file.
> No UI needed. No notification system to build. The filesystem is the interface."

**Move the file to `Vault/Approved/`.**

> "Approved. The AI can now proceed."

---

## BEAT 5 — Business audit (60 sec)

**Action:** Open a Python REPL:

```python
from audit.business_audit import run_business_audit
run_business_audit()
```

Or trigger via MCP:

```bash
# In another terminal (wscat or websocat)
echo '{"id":1,"method":"run_business_audit","params":{}}' | websocat ws://localhost:8765
```

**Say:**
> "The audit skill reads our bank transactions and business goals from the Vault,
> sends them to GPT-4o, and produces a structured briefing."

**Open** `Vault/Briefings/audit_*.md` and scroll through it quickly.

> "Key observations, progress vs goals, risks, and recommended next actions.
> That used to take a CFO half a day."

---

## BEAT 6 — Subscription analyser (30 sec)

```python
from audit.subscription_analyzer import analyze_subscriptions
analyze_subscriptions()
```

**Open** `Vault/Briefings/subscriptions_*.md`

> "It parsed the transaction history with regex, grouped recurring charges,
> flagged potential subscriptions — Adobe, LinkedIn Premium, Notion —
> and calculated total spend per vendor. No LLM needed for this one.
> Pure pattern matching, instant."

---

## BEAT 7 — The Dashboard (20 sec)

**Open** `Vault/Dashboard.md` in preview.

> "Every action updates this. Pending approvals, needs action count, recent items.
> This is the AI's live status board. Open it in Obsidian and it's your
> real-time ops dashboard."

---

## CLOSING LINE

> "One command to start. Watches everything. Acts on the simple stuff.
> Asks before it touches anything sensitive.
> That's the Personal AI Employee."

---

## IF SOMETHING BREAKS

| Issue | Recovery |
|---|---|
| OpenAI rate limit | Show the log — explain retry handler with exponential backoff |
| File not appearing | Check terminal, walk through the event flow verbally |
| Orchestrator crash | `python orchestrator.py` — it restarts clean in 2 sec |
| No internet | Fall back to showing pre-generated files in `Vault/` |

*Pre-generate sample files in Vault before the demo as insurance.*
