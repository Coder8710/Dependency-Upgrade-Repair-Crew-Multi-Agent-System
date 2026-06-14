# DURC Project: AI Assistant Context Guide

Welcome, fellow AI Assistant (Cursor, Copilot, Cline, Antigravity, etc.)! 
This document provides the critical context you need to assist the human developer with the Dependency Upgrade Repair Crew (DURC) project. Please read this entirely before modifying any project files.

## 🎯 Project Goal
DURC is an autonomous CrewAI system that runs in GitHub Actions. It is triggered by Dependabot PRs. When a dependency upgrade breaks the code, DURC searches the web for migration guides, fixes the broken APIs, verifies the tests, and pushes the fix back to the PR.

## 📂 Directory Structure
- `.github/workflows/durc.yml`: The CI pipeline. Triggers the agent.
- `Agentic_AI_POC_main/cra_poc.py`: The CrewAI orchestration script. Contains the Master Agent, Python Repair Agent, and JS Repair Agent.
- `dummy_project/`: A sandboxed application (`main.py`, `app.js`) with legacy API usage. The agent runs tests here to find and fix errors.

## ⚠️ Critical Quirks & Gotchas (DO NOT IGNORE)

### 1. Python Environment Restrictions
- **Version**: We strictly use **Python 3.11**. Do NOT upgrade the CI to Python 3.12. Older packages (like `pandas==1.5.3`) lack precompiled wheels for 3.12 and fail to build from source because modern setuptools removed `pkg_resources`.
- **Global Dependencies**: The CI pipeline installs *both* the agent's dependencies and the `dummy_project` dependencies into the same global runner environment.
- **Rule**: NEVER add an old test dependency to `dummy_project/requirements.txt` that conflicts with the agent's modern dependencies (e.g., `PyJWT`, `pydantic`). This will crash the agent on boot.

### 2. CrewAI Tool Execution
- **Caching**: The `RunTargetCommandTool` runs `pytest` and `npm test`. Tool caching MUST remain disabled (`cache_function = lambda *_, **__: False`). If caching is enabled, the agent will receive stale test results and enter an infinite failure loop.
- **Logging**: We intercept `sys.stdout` via `_TeeStream` to write LLM thoughts to `crew_run.log`. It explicitly strips ANSI codes. Do not modify the teardown safety check (`if getattr(self._fh, "stream", None) and not self._fh.stream.closed`) or Python will throw an `AttributeError` on exit.

### 3. Agent Capabilities
The agents have access to:
- `TavilySearchTool`: For web searches.
- `ScrapeWebsiteTool`: For reading full migration guides (essential, as search snippets are too short).
- `FileReadTool` / `FileWriterTool`: For code modification.
- `RunTargetCommandTool`: For test verification.

## 🛠️ How to Add a New Test Case
If the user asks you to add a new breakage scenario to `dummy_project/`:
1. Find a library with a known breaking API change (e.g., pandas `append` to `concat`).
2. Add the *old* version to `requirements.txt` or `package.json`.
3. Write legacy code using the old syntax.
4. Write a unit test that currently passes.
5. Push the code. Dependabot will bump the library, breaking the test and triggering the agent to fix it.
