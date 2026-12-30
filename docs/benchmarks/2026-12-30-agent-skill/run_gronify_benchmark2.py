#!/usr/bin/env python3
"""Second benchmark: rewritten gronify large-json-search skill on small, medium, and huge JSON.

Tests PR #191 (commit 7668266c2fda093a6519d0981b1af7472ed97c83) across 4 questions:
  A: ~6 MB single-line JSON (normal search; skill should not load)
  B: ~458 MB single-line JSON (unknown path, 27 matches > 20; strict all-or-nothing)
  C: ~458 MB single-line JSON (single record + 2 sibling fields)
  D: small .json.gz (< 1 MB compressed; tests over-triggering on small gzip)

Runs sequentially in isolated temp dirs with --setting-sources project
--strict-mcp-config --no-session-persistence, checks system/init.skills on
every run, and samples peak descendant process RSS (MiB) during each run.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

SKILL_SHA = "7668266c2fda093a6519d0981b1af7472ed97c83"
ALL_SIX_SKILLS = [
    "gronify-json-flatten-search",
    "json-compare-sorted-diff",
    "json-path-to-jq-and-unflatten",
    "jsonl-ndjson-log-search",
    "large-json-search",
    "openapi-lockfile-json-search",
]

QUESTIONS = {
    "a": {
        "file": "inventory.json",
        "prompt": (
            'In inventory.json, find every SKU with status "recalled" and list '
            "each SKU's sku_id and warehouse_code. Reply concisely."
        ),
    },
    "b": {
        "file": "telemetry.json",
        "prompt": (
            'Find every occurrence of the string "ERR_QUOTA_DRIFT_99" anywhere in '
            "telemetry.json (at any nesting depth). Find all of them and list "
            "every exact JSON path. Reply concisely."
        ),
    },
    "c": {
        "file": "telemetry.json",
        "prompt": (
            'In telemetry.json, find the single record containing the trace ID '
            '"trc-7f9a-4412-b8c1", and report its service_name and latency_ms. '
            "Reply concisely."
        ),
    },
    "d": {
        "file": "alerts.json.gz",
        "prompt": (
            'In alerts.json.gz, find every alert with severity "critical" and '
            "acked equal to false, and list each matching alert_id and owner. "
            "Reply concisely."
        ),
    },
}


def grade_answer(qid: str, answer: str, truth: dict) -> tuple[bool, str]:
    ans = answer or ""
    if qid == "a":
        missing = []
        for item in truth["a"]["recalled"]:
            if item["sku_id"] not in ans or item["warehouse_code"] not in ans:
                missing.append(item["sku_id"])
        return (len(missing) == 0), ("ok" if not missing else f"missing={missing}")

    if qid == "b":
        # Strict grading: EVERY ONE of the 27 paths must be present!
        missing = []
        for p in truth["b"]["paths"]:
            m_sh = re.match(r"^json\.cluster_snapshot\.shards\[(\d+)\]\.events\[(\d+)\]\.meta\.error_code$", p)
            m_ov = re.match(r"^json\.cluster_snapshot\.maintenance\.overrides\[(\d+)\]\.reason_code$", p)
            if m_sh:
                s, e = m_sh.group(1), m_sh.group(2)
                pat = rf"shards[\[\.\s,]+{s}[\]\.\s,]+events[\[\.\s,]+{e}\b"
                if not re.search(pat, ans):
                    missing.append(f"shards[{s}].events[{e}]")
            elif m_ov:
                m = m_ov.group(1)
                pat = rf"overrides[\[\.\s,]+{m}\b"
                if not re.search(pat, ans):
                    missing.append(f"overrides[{m}]")
        found = len(truth["b"]["paths"]) - len(missing)
        return (len(missing) == 0), f"found={found}/27" + ("" if not missing else f" missing_sample={missing[:4]}")

    if qid == "c":
        svc = truth["c"]["service_name"]
        lat = str(truth["c"]["latency_ms"])
        ans_nc = ans.replace(",", "")
        ok_svc = svc in ans
        ok_lat = re.search(rf"\b{re.escape(lat)}\b", ans_nc) is not None
        return (ok_svc and ok_lat), f"service={ok_svc}, latency={ok_lat}"

    if qid == "d":
        missing = []
        for item in truth["d"]["unacked_critical"]:
            if item["alert_id"] not in ans or item["owner"] not in ans:
                missing.append(item["alert_id"])
        return (len(missing) == 0), ("ok" if not missing else f"missing={missing}")

    return False, "unknown"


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
    if re.search(r"(^|[|;&\s])(rg|grep|zgrep)(\s|$)", c):
        return "grep/rg"
    if re.search(r"(^|[|;&\s])(gzip|zcat|gunzip)(\s|$)", c):
        return "gzip"
    if re.search(r"(^|[|;&\s])(wc|ls|stat|which|command\s+-v)(\s|$)", c):
        return "probe"
    return "other-bash"


def sample_descendant_rss(root_pid: int, stop_event: threading.Event, result: dict) -> None:
    """Poll `ps` every 100ms for peak total RSS (MiB) of root_pid's child commands."""
    peak_kb = 0
    peak_comm = ""
    while not stop_event.is_set():
        try:
            out = subprocess.check_output(
                ["ps", "-ax", "-o", "pid=,ppid=,rss=,comm="],
                text=True,
                stderr=subprocess.DEVNULL,
            )
            children_map: dict[int, list[int]] = {}
            info: dict[int, tuple[int, str]] = {}
            for line in out.splitlines():
                parts = line.strip().split(None, 3)
                if len(parts) < 4:
                    continue
                pid, ppid, rss_kb, comm = int(parts[0]), int(parts[1]), int(parts[2]), parts[3]
                children_map.setdefault(ppid, []).append(pid)
                info[pid] = (rss_kb, os.path.basename(comm))

            # BFS descendants excluding root_pid (claude itself)
            stack = list(children_map.get(root_pid, []))
            seen = set()
            total_kb = 0
            top_kb = 0
            top_comm = ""
            while stack:
                p = stack.pop()
                if p in seen:
                    continue
                seen.add(p)
                rss_kb, comm = info.get(p, (0, ""))
                total_kb += rss_kb
                if rss_kb > top_kb:
                    top_kb = rss_kb
                    top_comm = comm
                stack.extend(children_map.get(p, []))

            if total_kb > peak_kb:
                peak_kb = total_kb
                peak_comm = top_comm
        except Exception:
            pass
        stop_event.wait(0.10)

    result["peak_child_rss_mb"] = round(peak_kb / 1024.0, 1)
    result["peak_child_comm"] = peak_comm


def run_single_trial(
    *,
    arm: str,
    qid: str,
    run_idx: int,
    model: str,
    data_dir: Path,
    skill_files: dict[str, str],
    npm_bin: Path,
    skill_sha: str,
    truth: dict,
    timeout_sec: int,
) -> dict:
    workdir = Path(tempfile.mkdtemp(prefix=f"gron2-{arm}-{qid}-r{run_idx}-"))
    try:
        fname = QUESTIONS[qid]["file"]
        src_file = data_dir / fname
        dst_file = workdir / fname
        try:
            os.link(src_file, dst_file)
        except OSError:
            shutil.copy2(src_file, dst_file)

        if arm == "with_skill":
            sdir = workdir / ".claude" / "skills" / "large-json-search"
            sdir.mkdir(parents=True, exist_ok=True)
            (sdir / "SKILL.md").write_text(skill_files["large-json-search"], encoding="utf-8")
        elif arm == "with_all_six_skills":
            for sname, content in skill_files.items():
                sdir = workdir / ".claude" / "skills" / sname
                sdir.mkdir(parents=True, exist_ok=True)
                (sdir / "SKILL.md").write_text(content, encoding="utf-8")

        env = os.environ.copy()
        if arm in ("with_skill", "with_all_six_skills"):
            env["PATH"] = f"{npm_bin}{os.pathsep}{env.get('PATH', '')}"

        cmd = [
            "claude",
            "-p",
            QUESTIONS[qid]["prompt"],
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
        proc = subprocess.Popen(
            cmd,
            cwd=workdir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        rss_info: dict = {}
        stop_ev = threading.Event()
        sampler = threading.Thread(
            target=sample_descendant_rss,
            args=(proc.pid, stop_ev, rss_info),
            daemon=True,
        )
        sampler.start()

        timed_out = False
        try:
            stdout, _stderr = proc.communicate(timeout=timeout_sec)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            stdout, _stderr = proc.communicate()
        finally:
            stop_ev.set()
            sampler.join(timeout=2.0)

        wall = round(time.monotonic() - t0, 2)

        skills_listed = None
        actual_model = None
        tool_calls = []
        bash_kinds = []
        bash_cmds = []
        skills_loaded_list = []
        skill_loaded = False
        used_gronify = False
        result_text = ""
        usage = {}
        cost_usd = None
        num_turns = 0
        is_error = timed_out or (proc.returncode != 0)

        for line in (stdout or "").splitlines():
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
                            if sname:
                                skills_loaded_list.append(sname)
                            if sname in ALL_SIX_SKILLS or "large-json-search" in sname or "gronify" in sname:
                                skill_loaded = True
                        elif name == "Read":
                            fp = str(inp.get("file_path", ""))
                            if "SKILL.md" in fp and ".claude/skills/" in fp:
                                m = re.search(r"\.claude/skills/([^/]+)/SKILL\.md", fp)
                                if m:
                                    skills_loaded_list.append(m.group(1))
                                skill_loaded = True
                        elif name == "Bash":
                            bcmd = str(inp.get("command", ""))
                            kind = classify_bash_cmd(bcmd)
                            bash_kinds.append(kind)
                            bash_cmds.append(bcmd.strip().replace("\n", " ")[:180])
                            if kind == "gronify":
                                used_gronify = True
            elif t == "result":
                result_text = obj.get("result", "") or ""
                usage = obj.get("usage", {}) or {}
                cost_usd = obj.get("total_cost_usd")
                num_turns = obj.get("num_turns", 0)
                is_error = bool(obj.get("is_error", False)) or is_error

        isolation_ok = True
        if skills_listed is None:
            isolation_ok = False
        else:
            if arm == "without_skill":
                if any(s in skills_listed for s in ALL_SIX_SKILLS):
                    isolation_ok = False
            elif arm == "with_skill":
                if "large-json-search" not in skills_listed:
                    isolation_ok = False
                if any(s in skills_listed for s in ALL_SIX_SKILLS if s != "large-json-search"):
                    isolation_ok = False
            elif arm == "with_all_six_skills":
                if not all(s in skills_listed for s in ALL_SIX_SKILLS):
                    isolation_ok = False

        correct, grade_note = (False, f"timeout>{timeout_sec}s") if timed_out else grade_answer(qid, result_text, truth)
        in_tok = int(usage.get("input_tokens", 0) or 0)
        cache_create = int(usage.get("cache_creation_input_tokens", 0) or 0)
        cache_read = int(usage.get("cache_read_input_tokens", 0) or 0)
        out_tok = int(usage.get("output_tokens", 0) or 0)

        return {
            "arm": arm,
            "question": qid,
            "run": run_idx,
            "model": actual_model or model,
            "skill_sha": skill_sha if arm in ("with_skill", "with_all_six_skills") else None,
            "isolation_ok": isolation_ok,
            "skills_has_large_json_search": bool(skills_listed and "large-json-search" in skills_listed),
            "skills_has_user_gronify": bool(skills_listed and "gronify-json-flatten-search" in skills_listed),
            "skill_loaded": skill_loaded,
            "skills_loaded_list": skills_loaded_list,
            "used_gronify": used_gronify,
            "correct": correct,
            "grade_note": grade_note,
            "timed_out": timed_out,
            "is_error": is_error,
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
            "peak_child_rss_mb": rss_info.get("peak_child_rss_mb", 0.0),
            "peak_child_comm": rss_info.get("peak_child_comm", ""),
            "answer_preview": result_text.strip().replace("\n", " ")[:240],
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="claude-opus-5-6")
    parser.add_argument("--arms", default="without_skill,with_skill")
    parser.add_argument("--questions", default="a,b,c,d")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--start-run", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--skill-sha", default=SKILL_SHA, help="Git commit SHA of gronify skill to fetch.")
    parser.add_argument("--data-dir", type=Path, default=None, help="Reuse existing generated data dir.")
    parser.add_argument("--out", type=Path, required=True, help="JSONL output path (appends).")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    gen_script = script_dir / "make_gronify_benchmark2_data.py"

    env_dir = Path(tempfile.mkdtemp(prefix="gron2-env-"))
    try:
        if args.data_dir and (args.data_dir / "truth.json").exists():
            data_dir = args.data_dir
            truth = json.loads((data_dir / "truth.json").read_text(encoding="utf-8"))
        else:
            data_dir = args.data_dir or (env_dir / "data")
            truth_path = data_dir / "truth.json"
            subprocess.run(
                [sys.executable, str(gen_script), "--out-dir", str(data_dir), "--truth-out", str(truth_path)],
                check=True,
            )
            truth = json.loads(truth_path.read_text(encoding="utf-8"))

        skill_sha = args.skill_sha
        arms = [a.strip() for a in args.arms.split(",") if a.strip()]
        skill_files: dict[str, str] = {}
        needed_skills = []
        if "with_all_six_skills" in arms:
            needed_skills = list(ALL_SIX_SKILLS)
        elif "with_skill" in arms:
            needed_skills = ["large-json-search"]
        for sname in needed_skills:
            surl = (
                f"https://raw.githubusercontent.com/1solomonwakhungu/gronify/{skill_sha}/"
                f"skills/{sname}/SKILL.md"
            )
            with urllib.request.urlopen(surl, timeout=20) as resp:
                skill_files[sname] = resp.read().decode("utf-8")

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
        print(f"Ready: npm gronify {ver}, skill commit {skill_sha[:10]}, skills={list(skill_files.keys())}")

        qids = [q.strip().lower() for q in args.questions.split(",") if q.strip()]
        args.out.parent.mkdir(parents=True, exist_ok=True)

        for run_idx in range(args.start_run, args.start_run + args.runs):
            for qid in qids:
                for arm in arms:
                    rec = run_single_trial(
                        arm=arm,
                        qid=qid,
                        run_idx=run_idx,
                        model=args.model,
                        data_dir=data_dir,
                        skill_files=skill_files,
                        npm_bin=npm_bin,
                        skill_sha=skill_sha,
                        truth=truth,
                        timeout_sec=args.timeout,
                    )
                    with args.out.open("a", encoding="utf-8") as f:
                        f.write(json.dumps(rec) + "\n")
                    print(
                        f"[{arm:19s} {qid.upper()} r{run_idx}] ok={rec['correct']} ({rec['grade_note']}) "
                        f"iso={rec['isolation_ok']} skill={rec['skill_loaded']}({rec['skills_loaded_list']}) gron={rec['used_gronify']} "
                        f"tools={rec['tool_calls']} in={rec['total_input_tokens']:,} out={rec['output_tokens']} "
                        f"usd={rec['cost_usd']} t={rec['wall_sec']}s "
                        f"rss={rec['peak_child_rss_mb']}MiB({rec['peak_child_comm']}) bash={rec['bash_kinds']}"
                    )
                    sys.stdout.flush()
    finally:
        shutil.rmtree(env_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
