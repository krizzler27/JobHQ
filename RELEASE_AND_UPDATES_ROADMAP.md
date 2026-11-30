# JobHQ: CI/CD, Releases & Global Notifications Architecture

This document records the architectural plans for CI/CD automation, cross-platform releases, and the remote update/broadcast notification mechanism for JobHQ.

---

## 1. CI/CD Quality Checks (`.github/workflows/ci.yml`)

### Goals
- Automatically run linting, TypeScript typechecks, frontend unit tests, and backend unit tests on every commit and Pull Request.
- Block broken code from merging into `main`.
- 100% free using standard GitHub Actions runners (`ubuntu-latest`).

### Workflow Triggers
- `pull_request` targeting `main`
- `push` directly to `main`

### Structure
```yaml
name: CI Quality & Test Suite

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  test-frontend:
    name: Frontend Quality & Tests
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: 22
          cache: 'npm'
      - run: npm ci
      - run: npm run lint      # tsc --noEmit
      - run: npm run test      # tsx unit tests

  test-backend:
    name: Backend Quality & Tests
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
          cache: 'pip'
      - run: pip install -r requirements.txt
      - run: python -m unittest discover -s backend/tests -v
```

---

## 2. Multi-Platform Packaging & Release Distribution (`.github/workflows/release.yml`)

### Goals
- PyInstaller cannot cross-compile across operating systems (Windows cannot compile Linux or macOS binaries).
- GitHub Actions provides Windows, macOS, and Linux virtual machines to build native desktop installers in parallel.
- Automatically bundle installers and upload them to a GitHub Release draft or published tag.

### Workflow Trigger
- Git tags matching `v*` (e.g. `git tag v0.1.0 && git push --tags`)
- Manual trigger via `workflow_dispatch`

### Architecture Matrix
| OS Runner | Python PyInstaller Output | Tauri Packaging Output |
| :--- | :--- | :--- |
| `windows-latest` | `jobhq-backend-x86_64-pc-windows-msvc.exe` | `.exe` (NSIS) and `.msi` |
| `macos-latest` | `jobhq-backend-x86_64-apple-darwin` / `aarch64` | `.dmg` and `.app` bundle |
| `ubuntu-22.04` | `jobhq-backend-x86_64-unknown-linux-gnu` | `.deb` and `.AppImage` |

---

## 3. Remote Notifications & Updates in Local-First Architecture

### The Challenge
JobHQ stores data locally in SQLite (`~/.jobhq/job_tracker.db`). There is no central server pushing WebSocket or push notifications.

### The Solution: Static JSON Manifest (Serverless & Free)
Host a lightweight JSON file in the GitHub repository (e.g., on GitHub Pages or raw GitHub URL):
```json
{
  "latest_version": "0.1.1",
  "min_required_version": "0.1.0",
  "download_url": "https://github.com/your-username/JobHQ/releases/latest",
  "broadcasts": [
    {
      "id": "notice-2026-11-20-01",
      "severity": "info",
      "title": "New Update Available",
      "message": "Gmail sync performance has been enhanced. Upgrade to v0.1.1 for faster scanning.",
      "link": "https://github.com/your-username/JobHQ/releases/tag/v0.1.1",
      "created_at": "2026-11-20T00:00:00Z"
    }
  ]
}
```

### In-App Consumption
1. **Background Check**: On startup (or via a daily worker), fetch the static JSON manifest over HTTPS.
2. **Dismissal State**: Track dismissed announcement IDs in local settings or SQLite (`dismissed_announcements`).
3. **UI Display**: Render active, un-dismissed announcements as a top banner or toast.
4. **Auto-Updater Integration**: Wire `@tauri-apps/plugin-updater` with GitHub Releases to offer one-click background updates.
