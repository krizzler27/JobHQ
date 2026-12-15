---
slug: theirstack-setup-quotas
title: Set Up TheirStack Job Discovery (Free & Paid Limits)
subtitle: Connect TheirStack to JobHQ to discover fresh direct-employer openings, with clear credit limits and local key encryption.
category: Job Search
action_tab: profile
action_label: Configure TheirStack
is_pinned: false
sort_order: 3
---

## What Is TheirStack?

[TheirStack](https://theirstack.com) is an external job-scouting and scraping platform that collects job postings and company hiring signals from across the web. Connecting your TheirStack API key to JobHQ lets you pull matching job listings directly into the **Jobs** tab on demand.

## Plans & Credit Limits

TheirStack uses a simple credit system where **1 credit equals 1 job listing returned** (company details are included at no extra cost, and credits are only used when matching jobs are actually found):

- **Free Plan:** Includes **350 free credits every month** with no credit card required. For an individual job seeker, fetching around **10 fresh jobs per day** lasts an entire month for free.
- **Paid Plans:** Start at **$19/month** for **1,500 credits** (and scale up for heavier usage), with unused paid credits rolling over for up to 12 months on top of your 350 monthly free credits.

## How to Get Your API Key

1. Create a free account or sign in at [app.theirstack.com](https://app.theirstack.com).
2. Open your account's **API** section and copy your **API Key**.

## How to Configure TheirStack in JobHQ

1. In JobHQ, go to **Settings -> TheirStack Jobs**.
2. Paste your API key and click **Save**. Your key is **encrypted and stored strictly on your own computer** so it is never exposed in plain text or shared anywhere else.
3. Set a conservative **Daily Credit Limit** (for example `5` or `10`) to control how many jobs a single fetch can pull.
4. Choose your default **Posted Within (Days)** window (such as `5` days) and optionally enable **Direct Employer Only** to skip recruiting agencies.
5. Toggle **Enable TheirStack Discovery** to **On**, and keep the automatic background schedule **Off** at first while you test your filters manually in the **Jobs** tab.
