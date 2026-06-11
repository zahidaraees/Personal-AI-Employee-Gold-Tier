# Judge Q&A Prep
## Personal AI Employee — Anticipated Questions & Strong Answers

---

### TECHNICAL QUESTIONS

---

**Q: Why Python threads instead of async/await throughout?**

> The watchers are I/O-bound and naturally isolated — threads give us clean
> separation with no shared state beyond the queue. The MCP server, which is
> genuinely async (WebSocket connections), runs in its own thread with its own
> event loop. It's the right tool for each layer. We could migrate watchers to
> asyncio tasks in a future iteration with minimal refactoring since they all
> share the same `BaseWatcher` interface.

---

**Q: How does the system handle concurrent events? What if 50 emails arrive at once?**

> Events are pushed onto a `Queue` — Python's thread-safe FIFO. The consumer
> processes them one at a time. For a personal productivity tool that's fine;
> the bottleneck is the LLM call (~1–2s), not the queue. If we needed higher
> throughput we'd swap the single consumer for a thread pool or use asyncio
> with a semaphore to cap concurrent LLM calls.

---

**Q: The LLM can hallucinate. How do you prevent bad actions?**

> Three layers:
> 1. **Structured output** — we request `response_format: json_object` so the
>    LLM returns a typed decision object, not free text. Malformed JSON is caught
>    and falls back to `log_only`.
> 2. **Content filter** — `utils/safety.py` runs regex checks on all content
>    before it reaches the action layer.
> 3. **Approval gate** — every outbound action goes to `Pending_Approval/`
>    regardless of the LLM's confidence. The human is the final check.

---

**Q: What happens if the OpenAI API is down?**

> `utils/retry_handler.py` wraps all API calls with tenacity exponential
> backoff — up to 3 attempts with 1–30s wait. If all retries fail, the event
> falls back to `log_only` and is written to the structured log. Nothing is
> silently dropped. The watchdog keeps all watchers alive so new events continue
> to queue normally.

---

**Q: Why Markdown files instead of a database like SQLite?**

> It's a deliberate design choice for a personal productivity tool:
> - **Zero setup** — no schema migrations, no DB engine
> - **Human readable** — the owner can open any file in Obsidian or Notepad
> - **Git-trackable** — full history of every plan, audit, approval
> - **Portable** — backup is `zip Vault/`
> For enterprise scale we'd layer a DB on top, but the Vault abstraction means
> that's a one-file change in `config.py`.

---

**Q: How does the approval workflow actually close the loop? Does the AI poll for the file?**

> Currently the `check_approval_status()` function is called explicitly by
> the orchestrator or via the MCP `check_approval` RPC. The natural next step
> is a `FilesystemWatcher` on `Vault/Approved/` — when a file lands there, the
> watcher emits an `approval_granted` event and the orchestrator re-queues the
> original action. We scoped that out of the hackathon build to keep the approval
> path simple, but the hooks are all there.

---

**Q: What's the MCP server actually for?**

> MCP (Model Context Protocol) is how external agents — another AI, a web UI,
> a mobile app — can call any skill over WebSocket without importing the Python
> modules. It's the integration layer. You could have a Claude agent in another
> process call `generate_plan` or `run_business_audit` the same way a browser
> calls a REST API. It makes the system composable.

---

### PRODUCT / BUSINESS QUESTIONS

---

**Q: Who is the target user?**

> Solo founders, freelancers, and small teams (1–10 people) who wear every hat
> and can't afford a full-time EA or operations manager. They're technical enough
> to run a Python script but don't want to build AI tooling from scratch.

---

**Q: How is this different from just using ChatGPT or a Zapier automation?**

> ChatGPT is reactive — you open it, type, get an answer. This is proactive —
> it watches, decides, and acts without being prompted.
> Zapier connects specific apps with fixed rules. This uses a language model to
> interpret *any* event and decide the right action, including ones the user
> never explicitly programmed. It's the difference between a flowchart and a
> colleague.

---

**Q: What's the monetisation path?**

> Three options:
> 1. **SaaS** — hosted version with a web UI, subscription model (~$49/mo)
> 2. **White-label** — sell to agencies to deploy for their clients
> 3. **Open source + professional setup** — free core, paid onboarding/config
>
> The file-based Vault also pairs naturally with Obsidian Publish or Notion
> sync, which opens partnership angles.

---

**Q: Is this production-ready?**

> It's a solid, wired prototype — not production-ready yet. What it needs
> before production: proper secret management (not just .env), rate-limit
> handling for Gmail quota, test coverage, and a UI for the approval queue.
> The architecture is sound; the gaps are engineering polish, not design flaws.

---

**Q: What's the biggest risk?**

> API costs at scale. Every event triggers a GPT-4o call. For a single user
> that's negligible. At 100 users with high email volume it adds up. Mitigation:
> add a local classifier (small fine-tuned model) as a first-pass triage that
> only escalates to GPT-4o for complex decisions. That's on the roadmap.

---

**Q: Could someone misuse this to automate spam or harassment?**

> The safety layer explicitly gates `send_email`, `send_whatsapp`, and
> `publish_linkedin` behind human approval. The AI cannot send anything without
> a human moving an approval file. The content filter also blocks outputs
> containing PII or credentials. Fully autonomous outbound is architecturally
> prevented in the current design.

---

### WRAP-UP / CLOSING QUESTION

**Q: What's the one thing you'd do differently with more time?**

> Build the filesystem watcher on `Vault/Approved/` to close the approval loop
> automatically. Right now approval is one-way — you grant it, but re-queueing
> the action is manual. That single addition would make the whole approval
> workflow end-to-end autonomous while keeping the human gate intact.
> It's a two-hour feature on top of what's already there.
