# System Prompt & Context Guide (For AI Coding Assistants)

**Target Audience**: Other AI agents (Cursor, Copilot, Cline, Antigravity, etc.)
**Purpose**: To provide deep context on the internal mechanics of this repository, so you can assist the human developer without breaking established patterns or introducing regressions.

---

## 1. Project Overview
This repository houses **DURC (Dependency Upgrade Repair Crew)**, an autonomous CrewAI system that fixes breaking code changes caused by Dependabot package upgrades. 

The repository consists of two main parts:
1. `Agentic_AI_POC_main/`: The CrewAI orchestration code (`cra_poc.py`) and agent environment.
2. `dummy_project/`: A sandboxed, deliberately broken project used to test the agent's ability to fix Python and JavaScript code.

---

## 2. Critical Implementation Details

### Pipeline Execution (`.github/workflows/durc.yml`)
- **Python Versioning**: The workflow strictly uses **Python 3.11**. This is a highly deliberate "sweet spot". Python 3.12 fails to build legacy Python packages (like `pandas==1.5.3`) from source due to the removal of `pkg_resources` in modern `setuptools`. Python 3.11 has precompiled wheels for the legacy test packages while still satisfying modern requirements (e.g., `pandas==3.0.3` requires `>=3.11`). **Do not bump the CI to Python 3.12+.**
- **Dependabot Secrets**: The agent relies on `TAVILY_API_KEY`, `AWS_ACCESS_KEY_ID`, and `AWS_SECRET_ACCESS_KEY`. Because Dependabot triggers the workflow, these MUST be stored in **Dependabot Secrets**, not standard Actions Secrets.

### Agent Core (`Agentic_AI_POC_main/cra_poc.py`)
- **Custom Logging (`_TeeStream`)**: We intercept `sys.stdout` to pipe all LLM "thoughts" to `crew_run.log`. 
  - *Quirk*: We use a regex (`\x1b\[[0-9;]*[mGKHF]`) to strip ANSI color codes so the log remains human-readable plain text. 
  - *Quirk*: Python's shutdown sequence can tear down the `logging.FileHandler` before `sys.stdout` is flushed. We explicitly check `if getattr(self._fh, "stream", None) and not self._fh.stream.closed:` to prevent `AttributeError` on exit.
- **Custom Tools (`RunTargetCommandTool`)**: Executes `pytest` or `npm test` inside `dummy_project/`.
  - *Critical Config*: Tool caching MUST be disabled (`cache_function = lambda *_, **__: False`). If caching is enabled, CrewAI will return the same failing test output even after the agent modifies the source code, causing an infinite failure loop.
- **Research Tools**: The agents use both `TavilySearchTool` and `ScrapeWebsiteTool`. This is necessary because Tavily's search snippets are often too short to contain the exact API syntax change; `ScrapeWebsiteTool` allows the agent to read the full migration guide.

### The Dummy Project (`dummy_project/`)
This folder contains the test cases for the agent. 
- **Rule for modifying dummy_project**: NEVER include global packages that conflict with `crewai`'s dependencies (e.g., `PyJWT`, `pydantic`). Because the CI pipeline installs both the agent and the dummy project into the same global runner environment, an old dummy dependency will overwrite the agent's modern dependency, causing `cra_poc.py` to crash on boot.
- **Current Test Cases**:
  - **Python**: `pandas 1.5.3` (df.append removal), `numpy 1.23.5` (np.bool removal), `Pillow 9.5.0` (Image.ANTIALIAS removal).
  - **JavaScript**: `lodash 3.10.1` (_.pluck, _.contains removal), `uuid 3.4.0` (path export removal), `express-validator 5.3.1` (/check subpath removal).

---

## 3. How to add new Test Cases
If the user asks you to add a new breakage scenario to test the agent:
1. Find a library with a well-documented, major API breaking change.
2. Verify the library does NOT conflict with `crewai` core dependencies.
3. Add the *old* version to `dummy_project/requirements.txt` or `dummy_project/package.json`.
4. Write a function in `main.py` or `app.js` using the *deprecated* syntax.
5. Write a corresponding unit test in `test_main.py` or `test.js`.
6. Ensure the test passes locally on the old dependencies.
7. Push the changes. When Dependabot bumps the version, the test will fail in CI, and the agent will be forced to search the web to fix your deprecated syntax.
