"""
Dependency Upgrade Repair Crew (DURC) - CrewAI Proof of Concept
===============================================================
Demonstrates a hierarchical multi-agent workflow that fixes breaking changes
caused by library updates.

The crew is dynamic:
  - It discovers files in `target_project/` at runtime.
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
import os
from pathlib import Path
import sys
from typing import Type

from boto3.session import Session as BotoSession
from crewai import Agent, Crew, LLM, Process, Task
from crewai.tools import BaseTool
from crewai_tools import FileReadTool, FileWriterTool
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
    Walk target_project/ and return a structured snapshot:
      files        - list of relative file paths
      languages    - detected languages based on extensions
      test_runner  - best-guess primary test command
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

    test_runner_map = {
        "Python": "python -m pytest -v",
        "JavaScript": "npm test",
        "Java": "mvn test",
        "Go": "go test ./...",
        "Ruby": "bundle exec rspec",
        "Rust": "cargo test",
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

    seen: set[str] = set()
    test_runners: list[str] = []
    for lang in sorted(languages):
        runner = test_runner_map.get(lang)
        if runner and runner not in seen:
            seen.add(runner)
            test_runners.append(runner)

    if not test_runners:
        test_runners = ["echo 'No known test runner detected'"]

    return {
        "files": all_files,
        "languages": sorted(languages),
        "test_runner": test_runners[0],
        "test_runners": test_runners,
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
    runners_str = "\n".join(f"  - {r}" for r in snapshot["test_runners"])

    return f"""\
Detected language(s): {lang_str}

Test runners:
{runners_str}

All files:
{file_list}

Likely source files:
{source_list}

Likely test files:
{test_list}
"""


def _crew_instructions(snapshot: dict) -> str:
    return f"""\
You are the Dependency Upgrade Repair Crew (DURC), a hierarchical CrewAI system for
repairing code that broke after dependency or runtime upgrades.

Runtime snapshot of target_project:
{_snapshot_text(snapshot)}

Operating rules:
- The crew process runs with current directory set to: {BASE_DIR}.
- Prefer bare filenames from the runtime snapshot, such as sales_analysis.py.
- Never create nested target_project/target_project paths.
- Only fix breakages caused by stale/deprecated APIs, renamed symbols, or changed
  call signatures. Preserve intended behavior and public test expectations.
- The master agent owns initial observation, routing, final verification, and
  PR_SUMMARY.md.
- The master agent must not rewrite source code itself when a language
  specialist can own that repair.
- If all test runners pass during observe, do not delegate repair work.
- Delegate Python files, pytest failures, pandas issues, and numpy issues to the
  Python Repair Agent.
- Delegate JavaScript, TypeScript, npm, Node, package, or browser API failures to
  the JavaScript Repair Agent.
- Specialists must read relevant source and test files before editing.
- Specialists must rewrite complete files with FileWriterTool and pass
  overwrite=true for existing files.
- Specialists must run relevant formatters and tests after edits.
- Specialists must continue debugging until their delegated tests pass, then
  return a concise repair report to the master.
- Delete temporary helper files before finishing.
- Write PR_SUMMARY.md with Problem, Root Cause, Remediation, and Verification.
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
    ]

    master_agent = Agent(
        role="DURC Master Agent",
        goal=(
            "Analyse the project snapshot and decide which specialist agents "
            "need to act. Delegate Python failures to the Python Repair Agent "
            "and JavaScript failures to the JavaScript Repair Agent. "
            "Accept a specialist's result only when it confirms passing tests."
        ),
        backstory=(
            "You are a senior engineering lead overseeing an automated "
            "dependency-upgrade repair crew. Your job is purely coordination: "
            "you read the project snapshot, identify which languages have "
            "failures, delegate repair work to the right specialist, and "
            "confirm that the specialist has verified their fixes with passing "
            "tests before considering the task complete. You never touch files "
            "or run commands yourself."
        ),
        llm=llm,
        tools=[],  # Must be empty for hierarchical manager
        allow_delegation=True,
        verbose=True,
    )

    python_agent = Agent(
        role="Python Repair Agent",
        goal=(
            "Run the Python test suite. If all tests pass, report success. "
            "If any tests fail, read the failing source and test files, fix "
            "the deprecated or broken API usage, rewrite the complete file "
            "with FileWriterTool, then run the test suite again. Keep "
            "iterating until all Python tests pass, then return a concise "
            "repair report with the passing test output as proof."
        ),
        backstory=(
            "You are a careful Python maintainer who specialises in "
            "dependency-upgrade breakages — especially pandas, numpy, and "
            "pytest API changes. You always read the full source and test "
            "files before editing, rewrite complete files (never partial "
            "edits), run black for formatting after edits, and loop on the "
            "test command until every delegated Python test passes. You "
            "never return without attaching the passing pytest output."
        ),
        llm=llm,
        tools=repair_tools,
        allow_delegation=False,
        verbose=True,
    )

    javascript_agent = Agent(
        role="JavaScript Repair Agent",
        goal=(
            "Run the JavaScript/TypeScript test suite (npm test). If all "
            "tests pass, report success. If any tests fail, read the failing "
            "source and test files, fix the stale or removed API usage, "
            "rewrite the complete file with FileWriterTool, then run the "
            "test suite again. Keep iterating until all JS/TS tests pass, "
            "then return a concise repair report with the passing test "
            "output as proof."
        ),
        backstory=(
            "You are a pragmatic JavaScript and TypeScript maintainer who "
            "specialises in Node, npm, and browser API breakages. You read "
            "failing output carefully before editing, rewrite complete files, "
            "and loop on npm test until every delegated JS/TS test passes. "
            "You never return without attaching the passing test output."
        ),
        llm=llm,
        tools=repair_tools,
        allow_delegation=False,
        verbose=True,
    )

    task_context = _crew_instructions(snapshot)

    python_task = Task(
        description=f"""\
PYTHON REPAIR: run the Python test suite and fix any failures.

{task_context}

Your steps (iterate until all Python tests pass):
1. Run the test suite: python -m pytest -v
2. If all tests pass, report SUCCESS with the full pytest output and stop.
3. If any tests fail:
   a. Read each failing source file using FileReadTool.
   b. Read the test file(s) using FileReadTool to understand expectations.
   c. Identify the deprecated or broken API call from the traceback.
   d. Rewrite the COMPLETE source file with FileWriterTool (overwrite=true).
      Fix only the deprecated/broken API — preserve all other behaviour.
   e. Run python -m black <filename> to format.
   f. Run python -m pytest -v again.
   g. Repeat from step 3 until pytest exits with code 0.
4. Return a repair report: files changed, APIs fixed, and the passing
   pytest output as proof.

IMPORTANT: Only fix Python source files listed in the snapshot above.
Never create nested target_project/ paths.
""",
        expected_output=(
            "Either a SUCCESS report (all tests already passed, with pytest "
            "output) or a REPAIR report listing: files changed, deprecated "
            "APIs replaced with modern equivalents, and the final passing "
            "pytest output confirming exit code 0."
        ),
        agent=python_agent,
    )

    javascript_task = Task(
        description=f"""\
JAVASCRIPT REPAIR: run the JavaScript/TypeScript test suite and fix any failures.

{task_context}

Your steps (iterate until all JS/TS tests pass):
1. Run the test suite: npm test
2. If all tests pass, report SUCCESS with the full test output and stop.
3. If any tests fail (or if no package.json / npm test exists, skip and
   report NO_JS_TESTS):
   a. Read each failing source file using FileReadTool.
   b. Read the test file(s) using FileReadTool to understand expectations.
   c. Identify the stale or removed API from the error output.
   d. Rewrite the COMPLETE source file with FileWriterTool (overwrite=true).
      Fix only the broken API — preserve all other behaviour.
   e. Run npm test again.
   f. Repeat from step 3 until npm test exits with code 0.
4. Return a repair report: files changed, APIs fixed, and the passing
   test output as proof.

IMPORTANT: Only fix JavaScript/TypeScript source files from the snapshot above.
""",
        expected_output=(
            "Either a SUCCESS report (all tests passed, with test output), "
            "a REPAIR report (files changed, APIs fixed, passing test output), "
            "or NO_JS_TESTS if there are no JavaScript test files."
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
    print(f"[DURC] Test runners -> {' | '.join(snapshot['test_runners'])}\n")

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
