---
name: jobhq-dev
description: Orchestrator-driven standard operating procedure for JobHQ features, bug fixes, and refactoring with isolated subagents, anti-spiral circuit breakers, self-healing corrective loops, and knowledge base extraction. Use when the user wants to implement a feature, fix a bug, refactor code in JobHQ, or explicitly asks for or mentions "jobhq-dev".
---

# JobHQ Development Skill: Orchestrator & Subagent SOP

This skill guides the **Orchestrator Agent** (the primary conversational agent) in managing development tasks interactively while delegating heavy execution to isolated subagents to prevent context rot, token waste, and rabbit holes.

```text
                     User (You)
                         │ (Chat, Clarifications, Approvals)
                         ▼
             ┌────────────────────────┐
             │   ORCHESTRATOR AGENT   │ <── Interactive Tech Lead
             │  (Reads KNOWLEDGE_BASE)│
             └───────────┬────────────┘
                         │
      ┌──────────────────┼──────────────────┐
      ▼                  ▼                  ▼
[Investigator]     [Implementer]       [QA Verifier]
- Root cause log   - Bottom-up code    - Runs npm/python
- Evidence gate    - Minimal diffs       test suites
```

---

## 1. Task Triage & User Interaction Protocol

Upon receiving any prompt, the Orchestrator classifies the task and determines the interaction path:

| Track | Definition | Orchestrator Action |
| :--- | :--- | :--- |
| **Bug Fix** | Broken behavior, errors, test failures. | **Autonomous start**. Gather evidence first. Consult relevant `KNOWLEDGE_BASE.md` section. Only ask user if ambiguous or if 2 fix attempts fail. |
| **Feature / Enhancement** | New capability, UI element, API, or data model. | **Interactive checkpoint**. Present a concise 1-screen plan (DB -> Service -> API/Worker -> UI). **Wait for user approval before coding**. |
| **Refactoring** | Code cleanup, extracting services (0 behavior change). | **Interactive checkpoint**. Verify baseline tests pass, present target seams. **Wait for user approval before coding**. |

---

## 2. Orchestrator Subagent Delegation Rules

The Orchestrator maintains dialogue with the user and delegates heavy work via `invoke_subagent`:

### A. Investigator Subagent (`type_name="research"`)
- **When to spawn**: Tricky bugs, deep log investigations, or surveying unfamiliar modules.
- **Why**: Operates in an isolated sandbox. Main chat context stays 100% clean (0 context rot).
- **Deliverable**: Returns a concise 3-line hypothesis and exact file/line reference (satisfies the **Evidence Gate**).

### B. Implementer Subagent (`type_name="self"`)
- **When to spawn**: Executing code changes bottom-up based on the approved plan or verified bug cause.
- **Rules**:
  1. Follows JobHQ 3-tier decoupling (`Worker` -> `Service` -> `Repository`).
  2. Applies minimal diffs; touches only target files.
  3. Never auto-formats unrelated lines.
  4. Returns: list of modified files and any **bold** out-of-scope debt spotted.

### C. QA Verifier Subagents (Parallel Verification)
- **When to spawn**: After changes are applied (for core features, bug fixes, refactoring).
- **Execution**: Run concurrently when appropriate to reduce wait time:
  - Subagent 1: Backend tests (`.venv\Scripts\python.exe -m unittest discover -s backend/tests -v`).
  - Subagent 2: Frontend lint/tests (`npm run lint` and `npm run test`).
- **For Simple Edits / Chores**: Skip full QA subagents entirely per `AGENTS.md` Section 6.A.

### D. Desktop Packager Subagent (`type_name="self"`)
- **When to spawn**: Packaging or building the desktop application (`npm run desktop:build` / PyInstaller + Tauri).
- **Why**: PyInstaller and Tauri/Rust compilation generate massive stdout/stderr logs. Running this in an isolated subagent prevents major context rot in the primary chat.
- **Execution**:
  1. Spawns with `role="Desktop Packager"`.
  2. Runs `npm run desktop:build` inside the subagent.
  3. Diagnoses any spec file, asset path, or Tauri manifest packaging errors in isolation.
  4. Returns **only** a concise 2-line summary with the output binary/installer path back to the Orchestrator.

### E. Leveraging Installed Engineering Skills (Matt Pocock Suite)
The Orchestrator and all subagents can dynamically load and apply installed specialized skills:
- **`tdd`**: When writing tests first for non-trivial bugs or core services.
- **`diagnosing-bugs`**: When an Investigator needs a formal hypothesis-elimination loop on stubborn bugs.
- **`codebase-design`**: When refactoring deep modules, defining clear seams, or untangling services.
- **`domain-modeling`**: When adding new core entities or terminology to the domain model.

---

## 3. Self-Healing & Corrective Prompting Loop

When an Implementer subagent's code fails verification on Attempt 1:

1. **Surgical Error Extraction**: The Orchestrator extracts ONLY the exact failing stack trace/assertion (never raw hundreds of log lines).
2. **Corrective Re-Prompt**:
   - If a simple syntax/typo/assertion failure: The Orchestrator re-prompts the Implementer with the surgical trace and concrete guidance.
   - If a fundamental logic flaw: The Orchestrator spawns an isolated `Investigator` subagent to critique the diff with fresh eyes.
3. **The 2-Attempt Circuit Breaker**:
   - If Attempt 2 also fails: **HALT IMMEDIATELY**.
   - Do NOT attempt a 3rd blind retry.
   - The Orchestrator reports directly to the user:
     - What was attempted in Attempt 1 and 2.
     - The persistent error / failure.
     - Proposes options: fresh investigator with alternative hypothesis, or user steering.

---

## 4. Self-Reflection & Knowledge Base Extraction

Before the Orchestrator marks a task complete and asks for your approval, it runs a 4-point reflection pass:

```text
Reflection Checklist:
1. Scope Check: Did we touch only target files? (Zero unrelated diff noise)
2. Architecture Check: Did we maintain Worker -> Service -> Repository decoupling?
3. Hygiene Check: Are all temporary print statements, debug logs, or scratch files removed?
4. Knowledge Extraction: Did we encounter a tricky runtime quirk, non-obvious bug, or new environment gotcha?
   -> If YES:
      a. Highlight the discovery prominently in BOLD in the response.
      b. Propose a 2-line entry to add to .agents/KNOWLEDGE_BASE.md under the matching section.
```

---

## 5. Final Review & Clean Handover

Before completing the turn:
1. Orchestrator summarizes the exact files changed.
2. If adjacent edge cases or untyped structures were noted, highlight them in **bold**:
   > ⚠️ **Out-of-Scope Tech Debt / Edge Case Detected**: `[path/to/file#Lxx]`: Description of issue.
3. Remind user that changes are ready for inspection and **explicitly wait for user approval before staging or committing to Git**.
