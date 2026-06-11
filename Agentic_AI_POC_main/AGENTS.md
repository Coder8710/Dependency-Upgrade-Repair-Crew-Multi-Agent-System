# Dependency Upgrade Repair Crew (DURC) - Agent Instructions

## What This Project Does

Autonomous agentic system that detects and fixes deprecated API usage caused by
library updates. It uses a CrewAI hierarchical process with a master agent and
language-specific repair agents.

## Crew Structure

| Agent | Purpose |
|---|---|
| DURC Master Agent | Runs the initial observe tests, delegates only when failures exist, performs final verification, and ensures documentation. |
| Python Repair Agent | Fixes Python dependency issues, pytest failures, and pandas/numpy API breakages; keeps testing until its delegated failures pass. |
| JavaScript Repair Agent | Fixes JavaScript/TypeScript dependency issues, npm failures, and stale Node/browser APIs; keeps testing until its delegated failures pass. |

## Task Flow

1. Observe: the master runs all test runners and creates a structured failure
   report. If everything passes, no repair is delegated.
2. Repair: the master delegates only failing language areas. Specialists read
   source/tests, rewrite complete files, run formatters/tests, and keep iterating
   until their delegated tests pass.
3. Verify and Document: the master runs final full verification, delegates one
   more focused repair round if needed, removes temporary helper files, and
   writes `PR_SUMMARY.md`.

## Run the Crew

```powershell
# From project root with venv active
python cra_poc.py
```

## Environment Setup

1. Use Python `>=3.10,<3.14`. Python 3.14 is not supported by CrewAI 1.x.
2. Create and activate the venv:

   ```powershell
   py -3.13 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python --version
   ```

3. Install deps: `pip install -r requirements.txt`
4. Configure AWS credentials: `aws configure --profile <name>`
5. Set the profile in `.env` at the project root:

   ```env
   AWS_PROFILE=your-profile-name
   ```

6. The AWS profile must have `bedrock:InvokeModel` permission for `MODEL_ID`.

## Run Target Project Tests

```powershell
cd target_project
python -m pytest test_data_science.py -v
```

## GitHub Actions and Dependabot

In CI, DURC reads the repository from the local workspace created by
`actions/checkout`. The agents operate on checked-out files just like local
files; they do not need GitHub API access for normal source reading/writing.

Recommended CI flow:

1. Dependabot opens a dependency update PR.
2. GitHub Actions checks out the PR branch.
3. The workflow installs Python 3.13 and `requirements.txt`.
4. `python cra_poc.py` runs DURC against the checked-out repo.
5. DURC modifies files locally if repairs are needed.
6. The workflow commits and pushes those changes back to the PR branch.

Dependabot-triggered workflows may not receive normal GitHub Actions secrets.
Use Dependabot secrets or approved OIDC-based AWS credentials for Bedrock. Keep
permissions least-privilege: repository write only when the workflow is expected
to commit fixes, and Bedrock permission limited to `bedrock:InvokeModel`.

The current implementation scans `target_project/`. Before using DURC across
arbitrary repositories, make the target directory configurable, for example with
a `DURC_TARGET_DIR` environment variable.

## Architecture

| Component | File | Purpose |
|---|---|---|
| Entry point | `cra_poc.py` | Scans `target_project/`, builds the CrewAI hierarchy, runs remediation, and prints a diff. |
| Target code | `target_project/sales_analysis.py` | Demo pandas source that can be reset to deprecated APIs. |
| Target code | `target_project/student_report.py` | Demo numpy/pandas source that can be reset to deprecated APIs. |
| Tests | `target_project/test_data_science.py` | Pytest suite; should fail in the buggy state and pass after remediation. |

## Key Conventions

### Path Handling - Critical

CrewAI tools in `cra_poc.py` should operate on files inside `target_project/`.
The crew and any AI making edits should use bare filenames when possible:

- Correct: `sales_analysis.py`
- Incorrect: `target_project/sales_analysis.py`, which creates a nested
  `target_project/target_project/` folder.

### File Rewrites

Always use `FileWriterTool` with the entire file content. Partial edits can
corrupt files. Pass `overwrite=true` when replacing existing files.

### Python Formatting

After modifying any `.py` file through the crew, run:

```powershell
python -m black .
```

Shell commands already run from `target_project/`.

### Tools

The repair agents use built-in CrewAI tools for:

- `FileReadTool`
- `FileWriterTool`

Directory discovery is handled before the crew starts by `_scan_target_dir()` in
`cra_poc.py`. The runner also provides one project-scoped command tool:

- `run_shell_command`

The master agent uses `run_shell_command` for the observe and verify steps. The
repair agents also use it for formatters and focused checks. If observe passes,
the master should not delegate repair work. If observe fails, the delegated
repair agent should fix, test, and continue iterating until its delegated tests
pass before returning to the master. The command tool rejects commands that try
to prefix or change into `target_project/`.

### Temp Files

The crew may create helper scripts during debugging, but it must delete them
before finishing. Only original source/test files and the final `PR_SUMMARY.md`
should remain in `target_project/`.

## Resetting Target Project to Buggy State

To reintroduce the deprecated APIs for a fresh demo run:

- In `sales_analysis.py`, change the `pd.concat(...)` row append back to
  `df.append(row, ignore_index=True)`.
- In `sales_analysis.py`, change `df.items()` back to `df.iteritems()`.
- In `student_report.py`, change `bool(...)` or `np.bool_(...)` back to
  `np.bool(...)`.
- In `student_report.py`, change `stats.transpose()` or `stats.T` back to
  `stats.swapaxes("index", "columns")`.
- Delete `target_project/PR_SUMMARY.md` if present.

## Deprecated APIs the Crew Fixes

| File | Old broken API | Modern replacement |
|---|---|---|
| `sales_analysis.py` | `df.append()` | `pd.concat(...)` |
| `sales_analysis.py` | `df.iteritems()` | `df.items()` |
| `student_report.py` | `np.bool()` | `bool()` or `np.bool_()` |
| `student_report.py` | `df.swapaxes()` | `df.transpose()` or `.T` |

## Model and Framework

- Model: `us.anthropic.claude-sonnet-4-5-20250929-v1:0`, set as `MODEL_ID` in `cra_poc.py`.
- Framework: CrewAI (`crewai>=1.14.0,<2.0.0` plus `crewai-tools`).
- Process: `Process.hierarchical` with a custom manager agent.
- To switch models, update `MODEL_ID` in `cra_poc.py` and verify availability in AWS Bedrock.
