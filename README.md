# Personal AI Employee — Gold Tier

An autonomous AI-powered digital employee that monitors inboxes, processes tasks,
manages approvals, publishes social media, syncs accounting, generates CEO briefings,
and keeps your Obsidian Vault up to date — all with a human-in-the-loop safety layer.

---

## Architecture

```
core/                    <- Gold Tier orchestration layer
  orchestrator.py        Entry point (scheduler + approval loop + all integrations)
  planner.py             Multi-step LLM execution planner
  executor.py            Step runner with error isolation + retry queue
  memory.py              File-backed persistent memory (seen IDs, task queue, KV)
  tools_router.py        Action registry + dry-run sandbox mode

integrations/            <- External API clients
  facebook_client.py     Facebook Pages Graph API (publish, metrics, summaries)
  instagram_client.py    Instagram Graph API (publish, metrics, summaries)
  twitter_client.py      Twitter/X API v2 via tweepy (publish, metrics, AI recs)
  xero_client.py         Xero OAuth2 (transaction sync, invoices, P&L)

skills/                  <- Agent action units
  process_task.py        LLM decision engine for any WatcherEvent
  plan_generator.py      Draft structured plans -> Vault/Plans/
  dashboard_updater.py   Rewrite Dashboard.md (incl. social metrics section)
  approval_manager.py    Human-in-the-loop approval workflow
  linkedin_post.py       Draft + publish LinkedIn posts
  social_media.py        Draft-only: Facebook, Instagram, Twitter
  social_publisher.py    Full pipeline: generate -> approve -> publish -> log

audit/
  business_audit.py      LLM P&L + goals analysis
  subscription_analyzer  Detect recurring charges
  ceo_briefing.py        Sunday 21:00 CEO briefing (all data sources)

watchers/                <- Input sources (background threads)
  gmail_watcher.py       Poll Gmail (seen IDs persisted across restarts)
  filesystem_watcher.py  Watch Vault/Inbox for new .md files
  whatsapp_watcher.py    Poll WhatsApp Business API

watchdog/watchdog.py     Thread health monitor + auto-restart
mcp/mcp_server.py        WebSocket JSON-RPC server (18 methods)
utils/                   logger, retry_handler, safety (payment boundaries)

Vault/                   <- Obsidian Markdown knowledge base
  Inbox/                 Drop tasks here as .md files
  Pending_Approval/      Approval queue (POST_FACEBOOK/INSTAGRAM/TWITTER_*.md)
  Approved/              Move here to approve -> auto-executed
  Rejected/              Move here to reject
  Done/                  Completed tasks
  Plans/                 Execution plans + execution reports
  Briefings/             CEO_Briefing_*.md (auto every Sunday)
  Logs/                  agent_YYYY-MM-DD.log + social_YYYY-MM-DD.jsonl
  Social_Media/
    Facebook/            Facebook weekly/daily summary reports
    Instagram/           Instagram weekly/daily summary reports
    Twitter/             Twitter weekly summaries + AI recommendations
  SocialMedia/
    FacebookDrafts/      AI-generated Facebook post drafts
    InstagramDrafts/     AI-generated Instagram caption drafts
    TwitterDrafts/       AI-generated tweet drafts
    LinkedInDrafts/      AI-generated LinkedIn post drafts
  .memory/               Persistent agent state (JSON, not for human editing)
```

---

## Quick Start

```bash
# 1. Install
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
# Edit .env with your API keys

# 3. Run in sandbox (safe, no real API calls)
python -m core.orchestrator --dry-run

# 4. Run live
python -m core.orchestrator

# One-shot commands
python -m core.orchestrator --briefing   # generate CEO briefing now
python -m core.orchestrator --audit      # run business audit now
```

---

## Social Media Setup

### Facebook Setup

1. Go to [developers.facebook.com](https://developers.facebook.com) and create an app
2. Add the **Pages API** product
3. Generate a **Page Access Token** with `pages_manage_posts` + `pages_read_engagement` permissions
4. Find your **Page ID** in your Facebook Page settings → About
5. Set in `.env`:
   ```
   FACEBOOK_PAGE_ACCESS_TOKEN=your_page_access_token
   FACEBOOK_PAGE_ID=your_page_id
   ```

### Instagram Setup

Instagram requires a **Business or Creator account** connected to a Facebook Page.

1. In your Facebook App, add **Instagram Graph API**
2. Connect your Instagram Business account to your Facebook Page
3. Get your **Instagram Business Account ID**:
   ```
   GET https://graph.facebook.com/v19.0/me/accounts?access_token=PAGE_TOKEN
   # Then: GET /{page-id}?fields=instagram_business_account&access_token=PAGE_TOKEN
   ```
4. Set in `.env`:
   ```
   INSTAGRAM_ACCESS_TOKEN=your_page_access_token
   INSTAGRAM_BUSINESS_ACCOUNT_ID=your_ig_business_account_id
   # For caption-only posts (no image), set a placeholder image URL:
   INSTAGRAM_PLACEHOLDER_IMAGE_URL=https://your-cdn.com/placeholder.jpg
   ```

### Twitter / X Setup

1. Go to [developer.twitter.com](https://developer.twitter.com) → Create a project + app
2. Enable **OAuth 1.0a** with **Read and Write** permissions
3. Generate all four tokens from the Keys and Tokens tab
4. Set in `.env`:
   ```
   TWITTER_API_KEY=your_api_key
   TWITTER_API_SECRET=your_api_secret
   TWITTER_ACCESS_TOKEN=your_access_token
   TWITTER_ACCESS_TOKEN_SECRET=your_access_token_secret
   TWITTER_BEARER_TOKEN=your_bearer_token
   ```

### Gmail OAuth (first run only)

Place `credentials.json` from Google Cloud Console in the project root.
On first run the browser opens for consent — `token.json` is saved automatically.

---

## Social Media Workflow

### Approval Mode (default, `SOCIAL_AUTO_APPROVE=false`)

```
create_and_queue_post("New product launch", post_type="product_update")
  -> AI generates platform-specific content
  -> Drafts saved to Vault/SocialMedia/{Platform}Drafts/
  -> Approval files created in Vault/Pending_Approval/
     POST_FACEBOOK_2026_01_01_*.md
     POST_INSTAGRAM_2026_01_01_*.md
     POST_TWITTER_2026_01_01_*.md
  -> Move file to Vault/Approved/ to publish
  -> Approval loop detects it every 15 seconds -> publishes -> moves to Done/
```

### Auto-Post Mode (`SOCIAL_AUTO_APPROVE=true`)

```
create_and_queue_post(...) -> generates content -> publishes immediately
```

### Supported Post Types

- `product_update` — product launches and feature announcements
- `business_announcement` — company news and milestones
- `educational` — tips, how-tos, and insights
- `marketing` — promotions and campaigns
- `ceo_insight` — thought leadership and CEO perspectives

---

## Scheduled Jobs

| Time | Job |
|------|-----|
| Sunday 21:00 | CEO Briefing -> Vault/Briefings/ |
| Monday 08:00 | Xero account sync -> Bank_Transactions.md |
| Monday 09:00 | Weekly social summaries (Facebook, Instagram, Twitter) |
| Friday 17:00 | Weekly social draft posts for all platforms |
| Daily 07:00 | Dashboard refresh |
| Every 30 min | Drain persistent retry queue |
| Every 15 sec | Approval loop scan |

---

## MCP Server — All Methods

Connect to `ws://localhost:8765` with JSON-RPC:

```json
{"id": 1, "method": "queue_social_post", "params": {"topic": "Product launch", "post_type": "product_update", "platforms": ["facebook","twitter"]}}
{"id": 2, "method": "get_social_summary", "params": {"platform": "twitter", "period": "weekly"}}
{"id": 3, "method": "run_ceo_briefing", "params": {}}
{"id": 4, "method": "sync_xero_accounts", "params": {}}
{"id": 5, "method": "draft_linkedin_post", "params": {"topic": "...", "key_points": "..."}}
```

| Method | Description |
|--------|-------------|
| `update_dashboard` | Refresh Dashboard.md |
| `generate_plan` | Create multi-step execution plan |
| `run_business_audit` | Run LLM business audit |
| `analyze_subscriptions` | Detect recurring charges |
| `run_ceo_briefing` | Generate CEO briefing now |
| `request_approval` | Queue any action for human approval |
| `check_approval` | Check approval status by task_id |
| `draft_linkedin_post` | Generate LinkedIn draft |
| `draft_facebook_post` | Generate Facebook draft |
| `draft_instagram_post` | Generate Instagram caption draft |
| `draft_twitter_post` | Generate tweet draft |
| `queue_social_post` | Full pipeline: generate + approve + publish |
| `get_social_summary` | Generate platform performance summary |
| `sync_xero_accounts` | Pull Xero transactions |
| `send_xero_invoice` | Create and send Xero invoice |
| `get_xero_summary` | Get P&L snapshot |
| `get_queue_depth` | Check persistent retry queue depth |
| `list_vault_files` | Browse Vault directory |

---

## Permission Boundaries

| Condition | Decision |
|-----------|----------|
| Recurring payment < $50 | Auto-approved |
| Payment $50-$100 | Flagged for review |
| Payment > $100 | Requires human approval |
| Publish to any social platform | Requires approval (unless SOCIAL_AUTO_APPROVE=true) |
| Send email / WhatsApp | Always requires approval |
| Delete file | Always requires approval |

---

## All Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `OPENAI_API_KEY` | — | Required |
| `OPENAI_MODEL` | `gpt-4o` | LLM model |
| `GMAIL_CREDENTIALS_FILE` | `credentials.json` | Google OAuth |
| `GMAIL_POLL_INTERVAL` | `60` | Seconds between Gmail polls |
| `WHATSAPP_API_URL` | — | WhatsApp Business API URL |
| `WHATSAPP_API_TOKEN` | — | WhatsApp Bearer token |
| `LINKEDIN_ACCESS_TOKEN` | — | LinkedIn token |
| `LINKEDIN_PERSON_URN` | — | LinkedIn person URN |
| `FACEBOOK_PAGE_ACCESS_TOKEN` | — | Facebook Page token |
| `FACEBOOK_PAGE_ID` | — | Facebook Page ID |
| `INSTAGRAM_ACCESS_TOKEN` | — | Instagram token |
| `INSTAGRAM_BUSINESS_ACCOUNT_ID` | — | Instagram Business ID |
| `INSTAGRAM_PLACEHOLDER_IMAGE_URL` | — | Image URL for caption-only posts |
| `TWITTER_API_KEY` | — | Twitter consumer key |
| `TWITTER_API_SECRET` | — | Twitter consumer secret |
| `TWITTER_ACCESS_TOKEN` | — | Twitter access token |
| `TWITTER_ACCESS_TOKEN_SECRET` | — | Twitter access token secret |
| `TWITTER_BEARER_TOKEN` | — | Twitter bearer token |
| `XERO_CLIENT_ID` | — | Xero app client ID |
| `XERO_CLIENT_SECRET` | — | Xero app client secret |
| `XERO_TENANT_ID` | — | Xero organisation ID |
| `XERO_REFRESH_TOKEN` | — | Xero OAuth2 refresh token |
| `APPROVAL_TIMEOUT_HOURS` | `24` | Hours before approval expires |
| `PAYMENT_AUTO_APPROVE_LIMIT` | `50` | Recurring payment auto-approve ceiling |
| `PAYMENT_REQUIRE_APPROVAL_LIMIT` | `100` | Payment approval threshold |
| `SOCIAL_AUTO_APPROVE` | `false` | Skip approval for social posts |
| `DRY_RUN` | `false` | Sandbox mode — no real API calls |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `MCP_HOST` | `0.0.0.0` | MCP server host |
| `MCP_PORT` | `8765` | MCP server port |
| `WATCHDOG_HEALTH_INTERVAL` | `120` | Seconds between watchdog checks |

---

## Troubleshooting

**Facebook posts not publishing**
- Confirm `pages_manage_posts` permission is granted on the access token
- Page Access Tokens expire — use a long-lived token or system user token for production
- Check `Vault/Logs/social_YYYY-MM-DD.jsonl` for API error details

**Instagram "image required" error**
- Instagram Graph API requires an image for feed posts
- Set `INSTAGRAM_PLACEHOLDER_IMAGE_URL` to a public HTTPS image URL for caption-only testing
- For production, always pass `image_url` to `publish_instagram_post()`

**Twitter rate limits**
- Free tier allows 1,500 tweets/month and limited reads
- `tweepy` handles rate limiting automatically (`wait_on_rate_limit=True`)
- Metrics endpoints require Basic or Pro tier — `get_twitter_metrics()` returns zeros on free tier

**Xero token expired**
- The system auto-refreshes access tokens using `XERO_REFRESH_TOKEN`
- If refresh fails, re-run the initial OAuth2 flow and update `XERO_REFRESH_TOKEN` in `.env`

**Approval files not being processed**
- The approval loop polls every 15 seconds
- Ensure `core/orchestrator.py` is the entry point (not the legacy `orchestrator.py`)
- Check `Vault/Logs/agent_YYYY-MM-DD.log` for `[approval_loop]` entries

**Agent not restarting after crash**
- The watchdog monitors watcher threads only, not the main process
- Use a process manager like `supervisord` or `pm2` for production deployments:
  ```bash
  # pm2 example
  pm2 start "python -m core.orchestrator" --name ai-employee
  ```

---

## License

MIT
