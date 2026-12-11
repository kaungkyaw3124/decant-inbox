#!/usr/bin/env python3
"""Run a reviewed Codex plan until its verifier passes or work is blocked."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


HOME = Path.home()
JOBS = HOME / "codex-jobs"
CODEX = HOME / ".local/bin/codex"
SCHEMA = Path(__file__).with_name("result.schema.json")
MAX_TURNS = 12
APP_REPO = HOME / "telegram-product-requests"


def fetch_plan(job: Path, name: str) -> Path:
    ref = "refs/codex/plans"
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0",
           "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=10"}
    subprocess.run(
        ["git", "fetch", "--no-tags", "origin", f"+refs/heads/codex-plans:{ref}"],
        cwd=APP_REPO, env=env, check=True, timeout=60,
    )
    revision = subprocess.check_output(["git", "rev-parse", ref], cwd=APP_REPO, text=True).strip()
    files = {}
    for filename in ("PLAN.md", "verify.sh"):
        files[filename] = subprocess.check_output(
            ["git", "show", f"{revision}:jobs/{name}/{filename}"], cwd=APP_REPO,
        )
    identity = hashlib.sha256(b"\0".join(files.values())).hexdigest()
    snapshot = job / "revisions" / identity
    snapshot.mkdir(parents=True, exist_ok=True, mode=0o700)
    for filename, content in files.items():
        (snapshot / filename).write_bytes(content)
    print(f"Fetched GitHub plan {name} at {revision}", flush=True)
    return snapshot


def run_verify(job: Path, repo: Path, run_dir: Path, label: str) -> tuple[bool, str]:
    result = subprocess.run(
        ["/bin/bash", str(job / "verify.sh")], cwd=repo, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1800,
    )
    output = result.stdout[-12000:]
    (run_dir / f"verify-{label}.log").write_text(output)
    return result.returncode == 0, output


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("job", help="name of a directory under ~/codex-jobs")
    parser.add_argument("--github", action="store_true", help="fetch this plan from GitHub")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,49}", args.job):
        parser.error("job name must use lowercase letters, digits, '-' or '_'")
    job = JOBS / args.job
    repo_file = job / "repo.txt"
    if not args.github and not repo_file.is_file():
        parser.error("local job needs repo.txt")
    repo = Path(repo_file.read_text().strip()).expanduser().resolve() if repo_file.is_file() else APP_REPO
    if not repo.is_dir() or not (repo / ".git").exists():
        parser.error("repo.txt must name an existing Git checkout")
    if HOME not in repo.parents:
        parser.error("the Git checkout must be under the administrator home directory")
    if not CODEX.is_file():
        parser.error("Codex CLI is missing")

    global_lock_file = (JOBS / ".active.lock").open("w")
    try:
        fcntl.flock(global_lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Another Codex job is already running.", flush=True)
        return 2
    if args.github:
        try:
            job = fetch_plan(job, args.job)
        except (subprocess.SubprocessError, OSError) as error:
            print(f"Could not fetch GitHub plan {args.job}: {error}", flush=True)
            return 2
    plan_file = job / "PLAN.md"
    if not plan_file.is_file() or not (job / "verify.sh").is_file():
        parser.error("job needs PLAN.md and verify.sh")
    lock = job / ".lock"
    with lock.open("w") as lock_file:
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("This job is already running.", flush=True)
            return 2
        run_dir = job / "runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        run_dir.mkdir(parents=True, mode=0o700)
        os.chmod(run_dir, 0o700)
        plan = plan_file.read_text()
        prompt = (
            "Work toward this plan. Make the smallest complete changes in the specified Git checkout. "
            "Preserve pre-existing changes. Do not read, print, copy or modify .env files, secrets, "
            "Telegram sessions, credentials or production database contents. Do not deploy or restart "
            "live services unless the plan explicitly requires it. Run relevant checks. "
            "The runner will execute verify.sh after your turn. Return JSON matching the output schema: "
            "status=complete only when every plan criterion is met; status=continue if useful work remains; "
            "status=blocked if progress needs outside input.\n\n" + plan
        )
        thread_file = job / "thread-id"
        thread_id = thread_file.read_text().strip() if thread_file.exists() else ""
        base_prompt = prompt
        for turn in range(1, MAX_TURNS + 1):
            print(f"Turn {turn}/{MAX_TURNS} started. Logs: {run_dir}", flush=True)
            final = run_dir / f"final-{turn}.json"
            events = run_dir / f"events-{turn}.jsonl"
            errors = run_dir / f"errors-{turn}.log"
            if thread_id:
                command = [str(CODEX), "exec", "resume", thread_id,
                           "--config", 'approvals_reviewer="auto_review"',
                           "--json", "--output-schema", str(SCHEMA), "-o", str(final), "-"]
                turn_prompt = "Continue the same goal from the latest state.\n\n" + prompt
            else:
                command = [str(CODEX), "exec", "-C", str(repo), "--approve-for-me",
                           "--json", "--output-schema", str(SCHEMA), "-o", str(final), "-"]
                turn_prompt = prompt
            with events.open("w") as event_stream, errors.open("w") as error_stream:
                try:
                    result = subprocess.run(command, input=turn_prompt, text=True, cwd=repo,
                                            stdout=event_stream, stderr=error_stream, timeout=2700)
                except subprocess.TimeoutExpired:
                    print("Codex turn timed out. Inspect the logs and rerun this job.", flush=True)
                    return 2
            if not thread_id:
                for line in events.read_text().splitlines():
                    event = json.loads(line)
                    if event.get("type") == "thread.started":
                        thread_id = event["thread_id"]
                        thread_file.write_text(thread_id + "\n")
                        os.chmod(thread_file, 0o600)
                        break
            if result.returncode or not final.exists():
                print(f"Codex stopped with exit {result.returncode}. Inspect {errors}", flush=True)
                return 2
            answer = json.loads(final.read_text())
            status = answer["status"]
            print(f"Codex status: {status}. {answer['summary']}", flush=True)
            if status == "blocked":
                print(f"Blocked: {answer['next_action']}", flush=True)
                return 2
            passed, output = run_verify(job, repo, run_dir, str(turn))
            print(f"Verification: {'passed' if passed else 'failed'}", flush=True)
            if status == "complete" and passed:
                (job / "DONE").write_text(datetime.now(timezone.utc).isoformat() + "\n")
                print(f"Goal complete. Evidence: {run_dir}", flush=True)
                return 0
            prompt = base_prompt + "\n\nVerification failed or work remains.\n" + output[-4000:]
        print(f"Stopped after {MAX_TURNS} turns. Inspect {run_dir} and rerun to continue.", flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
