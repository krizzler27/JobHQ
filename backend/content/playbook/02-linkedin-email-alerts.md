---
slug: linkedin-email-alerts
title: Set Up High-Signal LinkedIn & Job Board Email Alerts
subtitle: Configure LinkedIn's AI job search alerts for clean daily email delivery so JobHQ scores and organizes the best matches automatically.
category: Job Alerts
action_tab: alerts
action_label: Open Job Alerts
is_pinned: true
sort_order: 2
---

## Why LinkedIn Alert Setup Matters for JobHQ

LinkedIn's AI job search ranks listings by predicted relevance instead of strict posting time and does not offer a native "Most recent" sort dropdown. Generic "Jobs you might like" emails mix stale and off-target listings, which lowers your JobHQ match scores. Focused search alerts give JobHQ clean daily digests to score and organize.

## Step 1: Verify LinkedIn Email Delivery

LinkedIn will silently block or drop alert emails if your account email permissions are turned off.

1. **Check your primary email:** Open **Me -> Settings & Privacy -> Sign in & security -> Email addresses** and confirm your primary email is active.
2. **Enable job alert emails:** Go to **Settings & Privacy -> Notifications -> Searching for a job** (or **Job alerts**) and set **Email** to **On**.
3. **Keep alerts in your Inbox:** Create a mail filter for `from:jobs-noreply@linkedin.com` so LinkedIn alerts bypass Promotions or Updates tabs and land directly in your **Inbox**, where JobHQ's email sync picks them up automatically.

## Step 2: Build Tight AI Phrase Searches Before Toggling Alerts

LinkedIn copies whatever search phrase and filters are active at the exact moment you switch an alert on.

- **Write prompts like a hiring brief:** Include your role, core tech stack, location, exclusions, and `"most recent"` at the end to push newer listings higher.
  - *City-scoped example:* `"Python backend developer FastAPI PostgreSQL in Bengaluru excluding senior lead staff intern most recent"`
  - *Remote example:* `"Backend software engineer Python SQLAlchemy remote India excluding senior manager intern most recent"`
- **Split alerts by city and title cluster:** Combining multiple cities into one AI search can collapse results to a single city or mix in on-site roles. Create separate alerts for each target city and role variation (`Backend Engineer`, `Python Developer`).
- **Apply filters first:** Set **Date posted** to **Past 24 hours**, **Experience level**, and **Remote / On-site** before turning the alert on. *(Note: hourly URL filters currently round up into the 24-hour pool in LinkedIn's AI search.)*

## Step 3: Turn On Daily Email Alerts (20-Alert Cap)

LinkedIn limits each account to **20 active job alerts** and sends **Daily** or **Weekly** email digests (there is no real-time or hourly email option).

- **Desktop:** Run your search on LinkedIn Jobs, apply your filters, toggle **Job alert / Set alert** to **On**, click **Manage alerts**, and choose **Daily** + **Email**.
- **Mobile (iOS & Android):** Turning on **Job alerts** on a filtered search automatically defaults to **Daily** delivery via **Email** and notifications.
- **Company-page alerts:** Following a company's **Jobs tab -> Create job alert** mainly triggers in-app notifications rather than guaranteed daily emails, so rely on search-based alerts for JobHQ.

## Step 4: Manage, Prune, and Handle Quirks

- **Stay under 20 alerts:** Remove old alerts in **Jobs -> Preferences -> Job alerts** (mobile: **Jobs -> More -> Job alerts**). Alerts fail to save if email permissions are blocked, a phrase is flagged, or you hit the 20-alert cap.
- **Classic view URL trick:** If an email link opens a `/jobs/search-results/` page with older AI-ranked listings, replace `/search-results/` with `/search/` in your browser address bar to restore classic filter routing where available.

## Step 5: Triage Alerts Inside JobHQ

- Connect your mailbox in the sidebar footer so JobHQ syncs your daily LinkedIn digests automatically.
- Open **Job Alerts** to review listings ranked by match score against your Candidate Profile.
- Click **Track Application** to promote strong matches straight into your pipeline (JobHQ checks for duplicates automatically).
- Use **Skip Sender / Topic** on noisy newsletters so they stay out of future scans.
