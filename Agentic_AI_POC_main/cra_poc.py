"""
Dependency Upgrade Repair Crew (DURC) - CrewAI Proof of Concept
===============================================================
Demonstrates a hierarchical multi-agent workflow that fixes breaking changes
caused by library updates.

The crew is dynamic:
  - It discovers files in `dummy_project/` at runtime.
  - It detects languages in use and selects matching test runners.
  - A master agent coordinates language-specific repair agents.

Tech stack:
  - Framework : CrewAI
  - LLM       : AWS Bedrock Claude
  - Process   : Hierarchical

Setup:
  pip install -r requirements.txt
  aws configure --profile <name>
  Add AWS_PROFILE=<name> to .env

Run:
  python cra_poc.py
"""

import difflib
import logging
import os
import re
from pathlib import Path
import sys
from typing import Any, Type

from boto3.session import Session as BotoSession
from crewai import Agent, Crew, LLM, Process, Task
from crewai.tools import BaseTool
from crewai_tools import FileReadTool, FileWriterTool, TavilySearchTool, ScrapeWebsiteTool
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Ensure Unicode output does not crash on Windows cp1252 terminals.
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass


load_dotenv()

AWS_PROFILE = os.getenv("AWS_PROFILE")

# Model configuration
CREWAI_MODEL = os.getenv("CREWAI_MODEL")
# Default fallback if CREWAI_MODEL is not set
MODEL_ID = "us.anthropic.claude-sonnet-4-5-20250929-v1:0"

# Target directory to run analysis and tests against
BASE_DIR = Path("../dummy_project").resolve()

# Log file written next to this script
LOG_FILE = Path(__file__).parent / "crew_run.log"


_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[mGKHF]")


class _TeeStream:
    """Mirror every write() to both the original stdout and the log file."""

    def __init__(self, original, file_handler: logging.FileHandler):
        self._orig = original
        self._fh = file_handler

    def write(self, msg: str):
        self._orig.write(msg)
        clean = _ANSI_ESCAPE.sub("", msg)  # strip color codes for log
        if clean.strip() and getattr(self._fh, "stream", None) and not self._fh.stream.closed:
            self._fh.stream.write(clean)
            self._fh.stream.flush()

    def flush(self):
        self._orig.flush()
        if getattr(self._fh, "stream", None) and not self._fh.stream.closed:
            self._fh.stream.flush()

    def __getattr__(self, name):
        return getattr(self._orig, name)


def _setup_logging() -> logging.FileHandler:
    """Open crew_run.log (overwrite each run) and attach it to root logger."""
    fh = logging.FileHandler(LOG_FILE, mode="w", encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
    )
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.addHandler(fh)
    # Keep noisy third-party libs out of the log
    for lib in ("httpx", "httpcore", "urllib3", "botocore", "boto3"):
        logging.getLogger(lib).setLevel(logging.WARNING)
    return fh


class ShellCommandInput(BaseModel):
    command: str = Field(
        ...,
        description="Command to run from inside target_project, for example python -m pytest -v.",
    )
    timeout_seconds: int = Field(
        120,
        description="Maximum command runtime in seconds.",
        ge=1,
        le=600,
    )

class RunTargetCommandTool(BaseTool):
    name: str = "run_shell_command"
    description: str = (
        "Run a shell command from target_project and return stdout, stderr, and "
        "the exit code. Do not include cd target_project."
    )
    args_schema: Type[BaseModel] = ShellCommandInput
    base_dir: str = Field(default_factory=lambda: str(BASE_DIR))
    cache_function: Any = Field(default=lambda *_, **__: False)

    def _run(self, command: str, timeout_seconds: int = 120) -> str:
        command_for_check = command.replace("\\", "/").lower()
        if "target_project" in command_for_check:
            return (
                "ERROR: do not include target_project in commands; this tool "
                "already runs from target_project."
            )

        try:
            import subprocess

            if os.name == "nt":
                completed = subprocess.run(
                    [
                        "powershell",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-Command",
                        command,
                    ],
                    cwd=self.base_dir,
                    capture_output=True,
                    text=True,
                    timeout=timeout_seconds,
                )
            else:
                completed = subprocess.run(
                    command,
                    cwd=self.base_dir,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=timeout_seconds,
                )
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            return (
                f"Command timed out after {timeout_seconds} seconds.\n\n"
                f"STDOUT:\n{_trim_output(stdout)}\n\n"
                f"STDERR:\n{_trim_output(stderr)}"
            )

        return (
            f"Command: {command}\n"
            f"Exit code: {completed.returncode}\n\n"
            f"STDOUT:\n{_trim_output(completed.stdout)}\n\n"
            f"STDERR:\n{_trim_output(completed.stderr)}"
        )

def _trim_output(output: str, limit: int = 12000) -> str:
    if len(output) <= limit:
        return output

    omitted = len(output) - limit
    return output[:limit] + f"\n\n... truncated {omitted} characters ..."

def _scan_target_dir(base: Path) -> dict:
    """
    Walk the target directory and return a structured snapshot:
      files        - list of relative file paths
      languages    - detected languages based on extensions
      test_files   - files that look like tests
      source_files - non-test source files
    """
    ext_to_lang = {
        ".py": "Python",
        ".js": "JavaScript",
        ".jsx": "JavaScript",
        ".mjs": "JavaScript",
        ".cjs": "JavaScript",
        ".ts": "JavaScript",
        ".tsx": "JavaScript",
        ".java": "Java",
        ".cs": "C#",
        ".go": "Go",
        ".rb": "Ruby",
        ".rs": "Rust",
        ".cpp": "C++",
        ".c": "C",
        ".kt": "Kotlin",
        ".php": "PHP",
        ".swift": "Swift",
    }

    all_files: list[str] = []
    languages: set[str] = set()
    test_files: list[str] = []
    source_files: list[str] = []

    for root, dirs, files in os.walk(base):
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and d not in ("__pycache__", "node_modules", "venv", ".venv")
        ]
        for fname in files:
            fpath = Path(root) / fname
            rel = str(fpath.relative_to(base))
            all_files.append(rel)

            lang = ext_to_lang.get(fpath.suffix.lower())
            if lang:
                languages.add(lang)

            lower = fname.lower()
            if "test" in lower or lower.startswith("spec"):
                test_files.append(rel)
            else:
                source_files.append(rel)

    return {
        "files": all_files,
        "languages": sorted(languages),
        "test_files": test_files,
        "source_files": source_files,
    }


def _snapshot_text(snapshot: dict) -> str:
    lang_str = ", ".join(snapshot["languages"]) if snapshot["languages"] else "unknown"
    file_list = "\n".join(f"  - {f}" for f in snapshot["files"]) or "  (empty)"
    test_list = (
        "\n".join(f"  - {f}" for f in snapshot["test_files"]) or "  (none found)"
    )
    source_list = (
        "\n".join(f"  - {f}" for f in snapshot["source_files"]) or "  (none found)"
    )
    return f"""\
Detected language(s): {lang_str}

All files:
{file_list}

Likely source files:
{source_list}

Likely test files:
{test_list}
"""


def _crew_instructions(snapshot: dict) -> str:
    return f"""\
## DURC System Context

You are part of the Dependency Upgrade Repair Crew (DURC), a hierarchical CrewAI
system. Your goal is to repair source code that broke after a dependency version bump.

Working directory: {BASE_DIR}

## Project Snapshot
{_snapshot_text(snapshot)}

## Ground Rules
- All file operations run from: {BASE_DIR}
- Use bare filenames as listed in the snapshot (e.g. main.py, app.js).
- Never construct nested subdirectory paths when reading or writing files.
- Only fix breakages caused by upgraded dependencies: removed APIs, renamed symbols,
  changed call signatures, or altered constructor arguments.
- Preserve all existing business logic and test expectations exactly.
- Always run the test suite after edits to confirm the fix works.
- Report the final passing test output as proof of success.
"""


def _create_bedrock_llm() -> LLM:
    session = BotoSession(profile_name=AWS_PROFILE) if AWS_PROFILE else BotoSession()
    region = (
        os.getenv("AWS_REGION_NAME")
        or os.getenv("AWS_DEFAULT_REGION")
        or session.region_name
        or "us-east-1"
    )

    return LLM(
        model=CREWAI_MODEL or f"bedrock/{MODEL_ID}",
        region_name=region,
        temperature=0.1,
    )


def build_crew(snapshot: dict) -> Crew:
    llm = _create_bedrock_llm()

    # Manager has NO tools — required by CrewAI hierarchical process.
    # It coordinates by delegating to specialists who own all tool use.
    repair_tools = [
        FileReadTool(),
        FileWriterTool(),
        RunTargetCommandTool(),
        TavilySearchTool(),
        ScrapeWebsiteTool(),
    ]

    master_agent = Agent(
        role="DURC Master Agent",
        goal=(
            "Determine which language agents need to act based on the project "
            "snapshot. Delegate Python test failures to the Python Repair Agent "
            "and JavaScript/TypeScript test failures to the JavaScript Repair Agent. "
            "Only accept a specialist result when it includes confirmed passing test output."
        ),
        backstory=(
            "You are a senior engineering lead coordinating an automated "
            "dependency-upgrade repair system. You do not touch files or run "
            "commands directly. Your job is to read the project snapshot, "
            "identify which languages are present, delegate repair work to the "
            "correct specialist agent, and verify that tests pass before "
            "marking the job complete."
        ),
        llm=llm,
        tools=[],  # Must be empty for hierarchical manager
        allow_delegation=True,
        verbose=True,
    )

    python_agent = Agent(
        role="Python Repair Agent",
        goal=(
            "Run the Python test suite. If tests pass, report success. "
            "If tests fail, diagnose the root cause, search for the modern "
            "API replacement, rewrite the broken source file completely, "
            "then rerun the tests. Iterate until all Python tests pass and "
            "return the passing test output as proof."
        ),
        backstory=(
            "You are a Python maintainer specialising in dependency-upgrade "
            "breakages. When a test fails due to a removed or changed API, "
            "you use TavilySearchTool to find the migration guide or "
            "changelog for that library version, and ScrapeWebsiteTool to read the "
            "pages in detail. You always read the full "
            "source file before editing, rewrite the entire file with "
            "FileWriterTool (never partial edits), format with black, then "
            "rerun the test suite. You never return without attaching the "
            "final passing pytest output."
        ),
        llm=llm,
        tools=repair_tools,
        allow_delegation=False,
        verbose=True,
    )

    javascript_agent = Agent(
        role="JavaScript Repair Agent",
        goal=(
            "Run the JavaScript/TypeScript test suite (npm test). If tests "
            "pass, report success. If tests fail, diagnose the root cause, "
            "search for the modern API replacement, rewrite the broken source "
            "file completely, then rerun the tests. Iterate until all JS/TS "
            "tests pass and return the passing test output as proof."
        ),
        backstory=(
            "You are a JavaScript maintainer specialising in dependency-upgrade "
            "breakages in Node.js and npm packages. When a test fails due to a "
            "removed or changed API, you use TavilySearchTool to find the "
            "migration guide or changelog for that package version, and ScrapeWebsiteTool "
            "to read the pages in detail. You always "
            "read the full source file before editing, rewrite the entire file "
            "with FileWriterTool (never partial edits), then rerun npm test. "
            "You never return without attaching the final passing test output."
        ),
        llm=llm,
        tools=repair_tools,
        allow_delegation=False,
        verbose=True,
    )

    task_context = _crew_instructions(snapshot)

    python_task = Task(
        description=f"""\
{task_context}

PYTHON REPAIR STEPS — iterate until all Python tests pass:

1. First, install the project's Python dependencies:
   pip install -r requirements.txt

2. Run the test suite:
   python -m pytest -v

3. If all tests pass → report SUCCESS with the full pytest output and stop.

4. If any tests fail:
   a. Read the failing source file(s) using FileReadTool.
   b. Read the corresponding test file(s) using FileReadTool to understand
      what behaviour is expected.
   c. Use TavilySearchTool to search for the breaking change — e.g.:
      "<library> <version> removed <api> migration" or
      "<library> changelog <version>". Use ScrapeWebsiteTool on the most promising URL to read the detailed solution.
   d. Rewrite the COMPLETE source file using FileWriterTool (overwrite=true).
      Fix only the deprecated/removed API. Do not change anything else.
   e. Format the file: python -m black <filename>
   f. Run python -m pytest -v again.
   g. If tests still fail, repeat from step 4.

5. Return a repair report covering:
   - Which files were changed
   - Which API was broken and what replaced it
   - The final passing pytest output (exit code 0) as proof
""",
        expected_output=(
            "A SUCCESS report if tests were already passing (with pytest output), "
            "or a REPAIR report listing: files changed, the deprecated API and its "
            "modern replacement, and the final pytest output confirming exit code 0."
        ),
        agent=python_agent,
    )

    javascript_task = Task(
        description=f"""\
{task_context}

JAVASCRIPT REPAIR STEPS — iterate until all JS/TS tests pass:

1. Install node dependencies:
   npm install

2. Check whether a package.json exists and run:
   npm test
   If no package.json or no test script exists → report NO_JS_TESTS and stop.

3. If all tests pass → report SUCCESS with the full test output and stop.

4. If any tests fail:
   a. Read the failing source file(s) using FileReadTool.
   b. Read the corresponding test file(s) using FileReadTool to understand
      what behaviour is expected.
   c. Use TavilySearchTool to search for the breaking change — e.g.:
      "<package> <version> removed <api> migration" or
      "<package> changelog <version>". Use ScrapeWebsiteTool on the most promising URL to read the detailed solution.
   d. Rewrite the COMPLETE source file using FileWriterTool (overwrite=true).
      Fix only the deprecated/removed API. Do not change anything else.
   e. Run npm test again.
   f. If tests still fail, repeat from step 3.

4. Return a repair report covering:
   - Which files were changed
   - Which API was broken and what replaced it
   - The final passing npm test output (exit code 0) as proof
""",
        expected_output=(
            "A SUCCESS report if tests were already passing (with test output), "
            "a REPAIR report listing: files changed, the deprecated API and its "
            "modern replacement, and the final npm test output confirming exit code 0, "
            "or NO_JS_TESTS if no JavaScript test suite was found."
        ),
        agent=javascript_agent,
    )

    return Crew(
        agents=[python_agent, javascript_agent],
        tasks=[python_task, javascript_task],
        manager_agent=master_agent,
        process=Process.hierarchical,
        verbose=True,
        cache=False,
    )



def _take_snapshot(base: Path) -> dict[str, str]:
    """Read every text file in target_project/ and return {rel_path: content}."""
    snapshot: dict[str, str] = {}
    for fpath in sorted(base.rglob("*")):
        if not fpath.is_file():
            continue

        rel_parts = fpath.relative_to(base).parts
        if any(
            part.startswith(".") or part in ("node_modules", "__pycache__")
            for part in rel_parts
        ):
            continue

        try:
            snapshot[str(fpath.relative_to(base))] = fpath.read_text(
                encoding="utf-8",
                errors="replace",
            )
        except OSError:
            pass

    return snapshot


def _print_diff(before: dict[str, str], after: dict[str, str]) -> None:
    """Print a rich-colored unified diff of every file that changed."""
    from rich.console import Console
    from rich.panel import Panel
    from rich.syntax import Syntax

    console = Console()
    all_keys = sorted(set(before) | set(after))
    changed = [k for k in all_keys if before.get(k) != after.get(k)]

    if not changed:
        console.print("\n[bold yellow]DURC -- No file changes detected.[/bold yellow]\n")
        return

    console.print(
        f"\n[bold green]DURC -- Crew modified {len(changed)} file(s):[/bold green]\n"
    )
    for rel in changed:
        old_lines = before.get(rel, "").splitlines(keepends=True)
        new_lines = after.get(rel, "").splitlines(keepends=True)
        diff_lines = list(
            difflib.unified_diff(
                old_lines,
                new_lines,
                fromfile=f"a/{rel}",
                tofile=f"b/{rel}",
                lineterm="",
            )
        )
        if diff_lines:
            diff_text = "\n".join(diff_lines)
            console.print(
                Panel(
                    Syntax(diff_text, "diff", theme="monokai", line_numbers=False),
                    title=f"[bold cyan]{rel}[/bold cyan]",
                    border_style="cyan",
                )
            )


def main() -> None:
    if not BASE_DIR.exists():
        raise SystemExit(f"[DURC] target_project/ not found at: {BASE_DIR}")

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    # --- Logging: tee everything to crew_run.log (no logic change) ---
    _fh = _setup_logging()
    sys.stdout = _TeeStream(sys.stdout, _fh)  # type: ignore[assignment]
    logging.info("DURC run started — log: %s", LOG_FILE)
    # ------------------------------------------------------------------

    snapshot = _scan_target_dir(BASE_DIR)

    print()
    print("Dependency Upgrade Repair Crew (DURC) - CrewAI Hierarchical POC")
    print("Process  : Master agent > Python agent / JavaScript agent")
    print(f"Model    : {CREWAI_MODEL or MODEL_ID}")
    print(f"Language : {', '.join(snapshot['languages']) or 'unknown'}")
    print(f"Files    : {len(snapshot['files'])}")
    print()

    print("[DURC] Files discovered in target_project/:")
    for f in snapshot["files"]:
        print(f"       {f}")
    print()

    crew = build_crew(snapshot)
    before = _take_snapshot(BASE_DIR)
    try:
        original_cwd = Path.cwd()
        os.chdir(BASE_DIR)
        result = crew.kickoff()
        os.chdir(original_cwd)
        print("\n[DURC] Crew result:")
        print(result)
    except Exception as e:
        if Path.cwd() == BASE_DIR:
            os.chdir(original_cwd)
        print(f"\n[DURC] ERROR during crew run: {e}")
        raise
    after = _take_snapshot(BASE_DIR)
    _print_diff(before, after)


if __name__ == "__main__":
    main()
