# JobHQ Agentic Knowledge Base

This document serves as the persistent memory and operational knowledge base for AI agents working on JobHQ. It captures discovered architectural quirks, non-obvious runtime behaviors, and environment-specific patterns.

## Knowledge Ingestion Rules
1. **Ultra-Concise Format**: Every entry must strictly follow:
   - `[Date | Area]` **Pattern/Quirk**: 1-line root cause or trap $\rightarrow$ 1-line solution.
2. **Category Boundaries**: Never dump unsorted notes. Group by domain to allow surgical reads.
3. **Hard Cap (30 Rules Total)**: To prevent context rot and token bloat, each section is capped at 10 items. When full, prune or merge obsolete rules.

---

## 1. Backend & SQLite
- `[2026-11 | SQLite]` **Database Locking**: SQLite runs in WAL mode with a 15-second busy timeout. Never use raw unmanaged connections; always use `db.session_scope()` to avoid `OperationalError: database is locked`.
- `[2026-11 | Imports]` **Direct Python Imports**: Always use direct module paths (e.g. `from backend.services.x import X`). Avoid package barrel re-exports in `__init__.py` to eliminate circular import chains.
- `[2026-11 | Architecture]` **Worker Decoupling**: Workers in `backend/workers/` must remain pure triggers. Zero SQL queries and zero business calculations allowed inside worker classes.

## 2. Frontend & Tooling
- `[2026-11 | TypeScript]` **Explicit Extensions**: Ensure frontend ESM imports use explicit extensions (`.tsx`, `.ts`) compatible with Vite and Node ESM resolution.
- `[2026-11 | UI Design]` **Design Tokens**: Foundation uses warm off-white canvas (`--canvas: #f6f5f2`), studio cards, and electric Cobalt Blue (`--accent: #234aff`). Format metrics/counters with tabular figures (`font-mono-tabular`).
- `[2026-11 | Feedback]` **User Mutations**: Every mutation (settings change, card move, alert dismissal) must emit immediate feedback via `useToast()`.

## 3. Tooling & Environment
- `[2026-11 | Packaging]` **Desktop Builds**: Always execute `npm run desktop:build` (PyInstaller + Tauri) inside an isolated subagent to prevent terminal log floods from blowing up the conversation context.
- `[2026-11 | Skills]` **Engineering Skills**: Subagents inherit installed engineering skills (`tdd`, `diagnosing-bugs`, `codebase-design`). Use them on demand for disciplined TDD and deep module refactoring.
- `[2026-11 | Filesystem]` **File Modifications**: Use native file editing/writing tools only. Avoid running shell/PowerShell file creation or deletion scripts to prevent Windows EPERM/access lockups.
- `[2026-11 | Tests]` **Tiered Execution**: For minor edits and chores, skip full test runs. Run full suites (`npm test` + `python unittest`) only when core services, models, or state managers are modified.
