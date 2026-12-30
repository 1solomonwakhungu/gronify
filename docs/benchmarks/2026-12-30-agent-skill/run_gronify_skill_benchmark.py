#!/usr/bin/env python3
"""Benchmark Claude Code with vs without the gronify large-json-search skill.

Runs isolated Claude Code (-p) trials in separate temp folders using
--setting-sources project --strict-mcp-config --no-session-persistence so the
host's user skills (including any preinstalled gronify skill) are never visible
in the without-skill arm. Installs published `gronify` from npm into a temp
prefix for the with-skill arm and verifies exact skills listed in every run.
"""

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

DEFAULT_SKILL_SHA = "74bd53905a5ae61a9ca6ba1a302000f8a6647d67"

QUESTIONS = {
    "q1": (
        'In export.json, how many entries in the top-level "services" array have '
        'tier "critical" and region "eu-west-1", and what is the exact sum of '
        "their monthly_budget_usd? Reply concisely with both numbers."
    ),
    "q2": (
        'Find every occurrence of the string "legacy-auth-v1" anywhere in '
        "export.json (at any nesting depth). Reply concisely with each exact "
        "JSON path and its service_id or migration_id."
    ),
    "q3": (
        "Find every object in export.json that has retry_backoff_ms equal to "
        "1337. Reply concisely with each exact JSON path, its url, and its "
        "signing_header."
    ),
}


def grade_answer(qid: str, answer: str, truth: dict) -> tuple[bool, str]:
    ans = answer or ""
    ans_no_commas = ans.replace(",", "")
    if qid == "q1":
        cnt = str(truth["q1"]["count"])
        total = str(truth["q1"]["monthly_budget_usd_sum"])
        ok_cnt = re.search(rf"\b{re.escape(cnt)}\b", ans_no_commas) is not None
        ok_sum = re.search(rf"\b{re.escape(total)}\b", ans_no_commas) is not None
        return (ok_cnt and ok_sum), f"count={ok_cnt}, sum={ok_sum}"
    if qid == "q2":
        missing = []
        for item in truth["q2"]:
            pid = item["parent_id"]
            if pid not in ans:
                missing.append(pid)
        for token in ("412", "1789", "14", "AUTH_MODE", "X-Auth-Scheme", "strategy"):
            if token not in ans:
                missing.append(token)
        return (len(missing) == 0), ("ok" if not missing else f"missing={missing}")
    if qid == "q3":
        missing = []
        for item in truth["q3"]:
            for token in (item["url"], item["signing_header"]):
                if token not in ans:
                    missing.append(token)
        for token in ("903", "2115", "webhooks", "callbacks"):
            if token not in ans:
                missing.append(token)
        return (len(missing) == 0), ("ok" if not missing else f"missing={missing}")
    return False, "unknown question"


def classify_bash_cmd(cmd: str) -> str:
    c = cmd.strip()
    if re.search(r"(^|[|;&\s])gronify(\s+--no-color)?\s+(search|flatten|unflatten)\b", c):
        return "gronify"
    if re.search(r"(^|[|;&\s])jq(\s|$)", c):
        return "jq"
    if re.search(r"(^|[|;&\s])python3?(\s|$)", c):
        return "python"
    if re.search(r"(^|[|;&\s])node(\s|$)", c):
        return "node"
    if re.search(r"(^|[|;&\s])(rg|grep)(\s|$)", c):
        return "grep/rg"
    if re.search(r"(^|[|;&\s])(wc|ls|stat|which|command\s+-v)(\s|$)", c):
        return "probe"
    if re.search(r"(^|[|;&\s])(head|tail|cat|cut|sed|awk)(\s|$)", c):
        return "text-util"
    return "other-bash"


def run_single_trial(
    *,
    arm: str,
    qid: str,
    run_idx: int,
    model: str,
    dataset_path: Path,
    skill_md: str,
    npm_bin: Path,
    truth: dict,
    timeout_sec: int,
) -> dict:
    workdir = Path(tempfile.mkdtemp(prefix=f"gronify-{arm}-{qid}-r{run_idx}-"))
    try:
        # Hardlink (or copy) export.json into isolated workdir
        target_json = workdir / "export.json"
        try:
            os.link(dataset_path, target_json)
        except OSError:
            shutil.copy2(dataset_path, target_json)

        if arm == "with_skill":
            sdir = workdir / ".claude" / "skills" / "large-json-search"
            sdir.mkdir(parents=True, exist_ok=True)
            (sdir / "SKILL.md").write_text(skill_md, encoding="utf-8")

        env = os.environ.copy()
        if arm == "with_skill":
            env["PATH"] = f"{npm_bin}{os.pathsep}{env.get('PATH', '')}"

        cmd = [
            "claude",
            "-p",
            QUESTIONS[qid],
            "--model",
            model,
            "--setting-sources",
            "project",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--allowedTools",
            "Read,Grep,Glob,Bash,Skill",
            "--output-format",
            "stream-json",
            "--verbose",
        ]

        t0 = time.monotonic()
        try:
            proc = subprocess.run(
                cmd,
                cwd=workdir,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            wall = round(time.monotonic() - t0, 2)
        except subprocess.TimeoutExpired:
            return {
                "arm": arm,
                "question": qid,
                "run": run_idx,
                "model": model,
                "error": f"timeout>{timeout_sec}s",
                "correct": False,
                "wall_sec": round(time.monotonic() - t0, 2),
            }

        skills_listed = None
        actual_model = None
        tool_calls = []
        bash_kinds = []
        bash_cmds = []
        skill_loaded = False
        used_gronify = False
        result_text = ""
        usage = {}
        cost_usd = None
        num_turns = 0
        is_error = proc.returncode != 0

        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue

            t = obj.get("type")
            if t == "system" and obj.get("subtype") == "init":
                skills_listed = obj.get("skills", [])
                actual_model = obj.get("model")
            elif t == "assistant":
                for block in obj.get("message", {}).get("content", []):
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "tool_use":
                        name = block.get("name", "")
                        inp = block.get("input", {}) or {}
                        tool_calls.append(name)
                        if name == "Skill":
                            sname = str(inp.get("skill", "") or inp.get("name", ""))
                            if "large-json-search" in sname:
                                skill_loaded = True
                        elif name == "Read":
                            fp = str(inp.get("file_path", ""))
                            if "large-json-search" in fp and "SKILL.md" in fp:
                                skill_loaded = True
                        elif name == "Bash":
                            bcmd = str(inp.get("command", ""))
                            kind = classify_bash_cmd(bcmd)
                            bash_kinds.append(kind)
                            bash_cmds.append(bcmd.strip().replace("\n", " ")[:140])
                            if kind == "gronify":
                                used_gronify = True
            elif t == "result":
                result_text = obj.get("result", "") or ""
                usage = obj.get("usage", {}) or {}
                cost_usd = obj.get("total_cost_usd")
                num_turns = obj.get("num_turns", 0)
                is_error = bool(obj.get("is_error", False)) or is_error

        # Verify strict skill isolation on every run
        isolation_ok = True
        if skills_listed is None:
            isolation_ok = False
        else:
            if "gronify-json-flatten-search" in skills_listed:
                isolation_ok = False
            if arm == "without_skill" and "large-json-search" in skills_listed:
                isolation_ok = False
            if arm == "with_skill" and "large-json-search" not in skills_listed:
                isolation_ok = False

        correct, grade_note = grade_answer(qid, result_text, truth)
        in_tok = int(usage.get("input_tokens", 0) or 0)
        cache_create = int(usage.get("cache_creation_input_tokens", 0) or 0)
        cache_read = int(usage.get("cache_read_input_tokens", 0) or 0)
        out_tok = int(usage.get("output_tokens", 0) or 0)

        return {
            "arm": arm,
            "question": qid,
            "run": run_idx,
            "model": actual_model or model,
            "isolation_ok": isolation_ok,
            "skills_has_large_json_search": bool(
                skills_listed and "large-json-search" in skills_listed
            ),
            "skills_has_user_gronify": bool(
                skills_listed and "gronify-json-flatten-search" in skills_listed
            ),
            "skill_loaded": skill_loaded,
            "used_gronify": used_gronify,
            "correct": correct,
            "grade_note": grade_note,
            "input_tokens": in_tok,
            "cache_creation_tokens": cache_create,
            "cache_read_tokens": cache_read,
            "cached_tokens": cache_create + cache_read,
            "total_input_tokens": in_tok + cache_create + cache_read,
            "output_tokens": out_tok,
            "cost_usd": round(float(cost_usd), 5) if cost_usd is not None else None,
            "tool_calls": len(tool_calls),
            "tool_names": tool_calls,
            "bash_kinds": bash_kinds,
            "bash_cmds": bash_cmds,
            "num_turns": num_turns,
            "wall_sec": wall,
            "is_error": is_error,
            "answer_preview": result_text.strip().replace("\n", " ")[:220],
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="claude-opus-5-6")
    parser.add_argument("--arms", default="without_skill,with_skill")
    parser.add_argument("--questions", default="q1,q2,q3")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--start-run", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument(
        "--skill-sha",
        default=DEFAULT_SKILL_SHA,
        help="Git commit SHA of gronify skill to fetch (defaults to pre-PR #191 commit).",
    )
    parser.add_argument("--out", type=Path, required=True, help="JSONL output path (appends)")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    gen_script = script_dir / "make_gronify_benchmark_json.py"

    env_dir = Path(tempfile.mkdtemp(prefix="gronify-bench-env-"))
    try:
        dataset_path = env_dir / "export.json"
        truth_path = env_dir / "truth.json"
        subprocess.run(
            [
                sys.executable,
                str(gen_script),
                "--out",
                str(dataset_path),
                "--truth-out",
                str(truth_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        truth = json.loads(truth_path.read_text(encoding="utf-8"))

        # Download exact skill commit from GitHub
        skill_url = (
            f"https://raw.githubusercontent.com/1solomonwakhungu/gronify/{args.skill_sha}/"
            "skills/large-json-search/SKILL.md"
        )
        with urllib.request.urlopen(skill_url, timeout=20) as resp:
            skill_md = resp.read().decode("utf-8")

        # Install published gronify from npm into temp prefix
        npm_dir = env_dir / "npm"
        npm_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["npm", "install", "--no-audit", "--no-fund", "--prefix", str(npm_dir), "gronify"],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        npm_bin = npm_dir / "node_modules" / ".bin"
        ver = subprocess.check_output([str(npm_bin / "gronify"), "--version"], text=True).strip()
        print(f"Prepared dataset ({dataset_path.stat().st_size:,} bytes) and npm gronify {ver}")

        arms = [a.strip() for a in args.arms.split(",") if a.strip()]
        qids = [q.strip() for q in args.questions.split(",") if q.strip()]
        args.out.parent.mkdir(parents=True, exist_ok=True)

        for run_idx in range(args.start_run, args.start_run + args.runs):
            for qid in qids:
                for arm in arms:
                    rec = run_single_trial(
                        arm=arm,
                        qid=qid,
                        run_idx=run_idx,
                        model=args.model,
                        dataset_path=dataset_path,
                        skill_md=skill_md,
                        npm_bin=npm_bin,
                        truth=truth,
                        timeout_sec=args.timeout,
                    )
                    with args.out.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(rec) + "\n")
                    print(
                        f"[{arm:13s} {qid} r{run_idx}] ok={rec.get('correct')} "
                        f"iso={rec.get('isolation_ok')} skill={rec.get('skill_loaded')} "
                        f"gron={rec.get('used_gronify')} tools={rec.get('tool_calls')} "
                        f"in={rec.get('input_tokens')} cc={rec.get('cache_creation_tokens')} "
                        f"cr={rec.get('cache_read_tokens')} out={rec.get('output_tokens')} "
                        f"usd={rec.get('cost_usd')} t={rec.get('wall_sec')}s "
                        f"bash={rec.get('bash_kinds')}"
                    )
                    sys.stdout.flush()
    finally:
        shutil.rmtree(env_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
