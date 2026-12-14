# TheirStack API & Agent Integration Guide

Reference documentation for creating a TheirStack API key, authenticating requests, managing credits and rate limits, querying the Jobs API, and connecting AI agents via MCP or the CLI.

---

## 1. Creating & Managing an API Key

1. Sign in at [app.theirstack.com](https://app.theirstack.com/).
2. Go to **Settings > API Keys** ([app.theirstack.com/settings/api](https://app.theirstack.com/settings/api)).
3. Click **Create API key**.
4. Enter a descriptive name and select an expiration policy (a specific date or **Never**).
5. Copy and store the key immediately—**for security reasons, the full key is only shown once**.

**Revoking a key:** In **Settings > API Keys**, open the three-dots menu on the right of the key and select **Revoke**. Revocation is immediate and irreversible.

**Authentication header:** Send the key as an HTTP Bearer token over HTTPS on every request:

```http
Authorization: Bearer <YOUR_API_KEY>
```

> **Note:** An API key is bound to the workspace in which it was created and draws from that workspace's API credit pool.

---

## 2. Credits, Pricing & Metering

TheirStack separates **Company (UI) Credits** from **API Credits** ([Plans](https://theirstack.com/en/docs/pricing/plans), [Credits](https://theirstack.com/en/docs/pricing/credits)):

| Pool | Free Tier Monthly Allowance | Used By | Cost per Unit |
| :--- | :--- | :--- | :--- |
| **API Credits** | **200 / month** (free forever) | REST API, Webhooks, MCP Server, CLI | 1 credit / job returned; 3 credits / company |
| **Company (UI) Credits** | **50 / month** (free forever) | Web App UI & CSV/Excel exports | 1 credit / company revealed or exported (90-day re-view window) |

### Metering Rules & Response Headers
- **Pay only for returned records:** If a search returns `0` jobs, `0` API credits are charged.
- **No automatic deduplication:** Calling `POST /v1/jobs/search` twice with the same query charges credits again for the same records unless you filter them out with `discovered_at_gte` and/or `job_id_not`.
- **Free tier pagination cap:** Maximum `25` results per page and `5` pages ([Plans](https://theirstack.com/en/docs/pricing/plans)).
- **Preview mode (`blur_company_data`):** Deprecated and unavailable on new workspaces ([Preview Mode](https://theirstack.com/en/docs/api-reference/features/preview-data-mode)).
- **Spend tracking headers** returned on every billable response ([Rate Limit](https://theirstack.com/en/docs/api-reference/rate-limit)):
  - `X-Credits-Charged`: Credits billed for that specific response (`0` when no records are returned).
  - `X-Credits-Remaining`: Remaining API credits after that call.

---

## 3. Rate Limits

Rate limits apply per user across fixed UTC windows (`second`, `minute`, `hour`, `day`) on `POST /v1/jobs/search`, `POST /v1/companies/search`, and `POST /v1/companies/technologies` ([Rate Limit](https://theirstack.com/en/docs/api-reference/rate-limit)):

| Tier | Limits |
| :--- | :--- |
| **Free** | `4/second`, `10/minute`, `50/hour`, `400/day` |
| **Paid** | `4/second` |

- Exceeding any active window returns `HTTP 429 Too Many Requests` with retry wait information; retry with exponential backoff.
- Every response includes standard IETF headers: `RateLimit`, `RateLimit-Policy`, `RateLimit-Limit`, `RateLimit-Remaining`, and `RateLimit-Reset`.

---

## 4. Core REST API Endpoints

- **Base URL:** `https://api.theirstack.com`
- **OpenAPI Spec:** `https://api.theirstack.com/openapi`
- **Quickstart shortcut:** Build and test filters in the [TheirStack App](https://app.theirstack.com/), then click the **API** button in the top-right corner of the results to export the exact `cURL`, Make.com, or n8n payload ([Quickstart](https://theirstack.com/en/docs/api-reference/quickstart)).

### Search & Enrichment Endpoints

| Method & Path | Purpose | Credit Cost |
| :--- | :--- | :--- |
| `POST /v1/jobs/search` | Search real-time & historical job postings across 249 countries/regions | 1 credit / job returned |
| `POST /v1/jobs/search/count` | Return total matching job count without fetching records | 0 job record credits |
| `POST /v1/companies/search` | Search companies by tech stack, hiring signals, or firmographics | 3 credits / company returned |
| `POST /v1/companies/search/count` | Return total matching company count without fetching records | 0 company record credits |
| `POST /v1/companies/technologies` | Retrieve technologies detected for a company | 3 credits / company |

### Account & Billing Endpoints

| Method & Path | Purpose | Credit Cost |
| :--- | :--- | :--- |
| `GET /v0/billing/credit-balance` | Returns `api_credits`, `ui_credits`, `used_api_credits`, `used_ui_credits`, `earliest_expiration` | 0 credits |

---

## 5. `POST /v1/jobs/search` Reference

### Key Request Parameters
- **Pagination & Limits:**
  - `limit` (integer): Max records per request (hard-caps credit spend per call).
  - `page` (integer, 0-indexed) or `offset` (integer): Page/offset navigation.
  - `include_total_results` (boolean): Keep `false` for fast queries; use `POST /v1/jobs/search/count` if you only need totals ([Jobs API](https://theirstack.com/en/docs/api-reference/jobs/search_jobs_v1)).
- **Date & Deduplication Filters:**
  - `posted_at_max_age_days` (integer): Required date-window filter (e.g., `5`). Note: `discovered_at_gte` alone does not satisfy the API's mandatory date filter ([Periodic Fetching Guide](https://theirstack.com/en/docs/guides/fetch-jobs-periodically)).
  - `discovered_at_gte` (ISO-8601 UTC timestamp): Fetch only jobs discovered at or after the highest `discovered_at` from your previous run.
  - `job_id_not` (array of integers): Exclude previously seen job IDs (prune to `posted_at_max_age_days` so the list stays bounded).
- **Precision Filters:**
  - `is_closed` (boolean): Set `false` to exclude closed postings.
  - `company_type` (string): Set `"direct_employer"` to exclude staffing/recruiting agencies.
  - `job_title_or` / `job_title_not` (string arrays): Include/exclude title keywords.
  - `job_seniority_or` (string array): e.g., `["mid_level"]`.
  - `job_technology_slug_and` / `job_technology_slug_or` (string arrays): Technology slugs (e.g., `["python", "postgresql"]`).
  - `job_description_contains_or` / `job_description_contains_not` (string arrays): Keywords in the job description.
  - `job_country_code_or` (string array): ISO country codes (e.g., `["IN"]`).
  - `workplace_types_or` (string array): `["remote", "hybrid", "on_site"]`.
  - `property_exists_and` (string array): Require non-null fields, e.g., `["final_url"]` for direct apply links.

### Key Response Fields (per item in `data[]`)
- `id`: Unique integer job ID (use for `job_id_not`).
- `job_title`: Role title.
- `company` / `company_object`: Company name and structured firmographics (`domain`, `linkedin_url`, etc.).
- `date_posted`: Posting date (`YYYY-MM-DD`).
- `discovered_at`: UTC timestamp when TheirStack indexed the job (use for `discovered_at_gte`).
- `final_url`, `url`, `source_url`: Application/source links (`final_url` is typically the direct ATS/career-page URL).
- `location` / `short_location`: Job location string.
- `employment_statuses`: e.g., `["full_time"]`.
- `easy_apply`: Boolean.

### Example Payload (Daily Backend Role Fetch)

```json
{
  "limit": 10,
  "page": 0,
  "posted_at_max_age_days": 5,
  "discovered_at_gte": "2026-12-09T05:00:00Z",
  "job_id_not": [123456, 123457],
  "is_closed": false,
  "company_type": "direct_employer",
  "job_title_or": ["python developer", "backend engineer", "backend developer", "api developer"],
  "job_title_not": ["intern", "lead", "principal", "staff", "manager", "architect"],
  "job_seniority_or": ["mid_level"],
  "job_technology_slug_and": ["python", "postgresql"],
  "job_description_contains_or": ["FastAPI", "REST API", "SQL"],
  "job_country_code_or": ["IN"],
  "workplace_types_or": ["remote", "hybrid", "on_site"]
}
```

---

## 6. Connecting AI Agents (MCP Server & CLI)

### Option A: Remote MCP Server
Connect any MCP-compatible AI client to `https://api.theirstack.com/mcp` ([MCP Docs](https://theirstack.com/en/docs/mcp)). Using an API key header is recommended for agents and automations because OAuth tokens can expire.

**JSON config (Cursor, Windsurf, Gemini CLI, etc.):**

```json
{
  "mcpServers": {
    "theirstack": {
      "url": "https://api.theirstack.com/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_API_KEY>"
      }
    }
  }
}
```

*(Note: Gemini CLI uses `"httpUrl"` instead of `"url"`, and Windsurf uses `"serverUrl"`.)*

**Claude Code CLI:**

```bash
claude mcp add TheirStack --transport http https://api.theirstack.com/mcp \
  --header "Authorization: Bearer <YOUR_API_KEY>"
```

### Option B: TheirStack CLI (`theirstack`)
The CLI gives agents strict read/write separation and batch credit caps ([CLI Commands](https://theirstack.com/en/docs/cli/commands)):

- **Auth:** Set `THEIRSTACK_API_KEY` in the environment (skips browser OAuth), or run `theirstack login`. Run `theirstack doctor` to verify setup for `0` credits.
- **Discovery:** `theirstack tools`, `theirstack tools --search <text>`, `theirstack describe <tool>`.
- **Safe read-only execution:** `theirstack call <tool>` executes only read-only tools (refuses writes with exit code `4`).
- **Write execution:** `theirstack run <tool>` executes creates/updates/deletes (deletes require interactive confirmation).
- **Credit safety cap:** Pass `--max-credits N` (or set `THEIRSTACK_MAX_CREDITS`) to halt batches before overspending (exits with code `8`).
- **Agent setup helpers:**
  - `theirstack mcp install <client> --api-key`
  - `theirstack skill install` (or `theirstack skill show` to paste into `AGENTS.md`)

---

## 7. Webhooks (Optional Alternative for Real-Time Pushes)

If you later switch from a scheduled daily script to real-time event delivery ([Webhook Setup](https://theirstack.com/en/docs/webhooks/how-to-set-up-a-webhook)):
- **Supported events:** `job.new` (1 credit), `job.closed` (1 credit), `company.new` (3 credits).
- **Reliability & safety:** Automatic retries for 48 hours on delivery failures, plus configurable **daily event limits** in the dashboard to prevent unexpected credit spikes.
