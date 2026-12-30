# Agent Skill Benchmarks: `large-json-search` (2026-12-30)

**Bottom line: the `large-json-search` skill does not save tokens or money.** Across both rounds of isolated Claude Code benchmarks (75 official runs plus 16 pilot runs on `claude-opus-5-6`), adding the skill never reduced token usage or API cost on any question where it loaded, and in Round 1 it made runs slower and 41.4% more expensive.

After rewriting the skill in [PR #191](https://github.com/1solomonwakhungu/gronify/pull/191) (commit `7668266c2fda093a6519d0981b1af7472ed97c83`, merged to `main` as `14a3e710afcf7ecdd1928f36bd67574385f05bdc`), the skill stopped loading on small files (`0/5` on a 6.17 MB file even with all 6 skills installed; `0/5` on a 90 KB `.json.gz`) and cut peak child-process memory on a 458 MB single-line file when searching for unknown paths. Even there, tokens and cost were still higher than running `python3` or `jq` in a single turn.

## Key limits to read before the tables

- **Question C (458 MB, 1 record + 2 siblings): `gronify` never ran.** The skill loaded `0/5` times and `gronify` ran `0/5` times. Claude used `grep` and `tail` after seeing the skill description, so neither the shorter wall time (`24.65 s` down to `13.21 s`) nor the lower peak memory (`2,655 MiB` down to `445 MiB`) on Question C is `gronify`'s doing.
- **Question B (458 MB, 27 matches across unknown paths): wall time stayed flat, memory fell.** Median wall time was essentially unchanged (`18.35 s` without the skill vs `18.94 s` with the skill). Peak child memory dropped from `2,322 MiB` (`python3`) to `445 MiB` (BSD `grep` in Bash turn 1, followed by `gronify` in Bash turn 2).
- **`gronify`'s own memory depends on the file.** On Question B's `telemetry.json` (strings under 64 bytes), `gronify` itself used about `55 MiB` RSS (`53.7 MiB` measured directly). Across other 200 MiB to 1 GiB file shapes (files with strings of 64+ bytes, escaped text, keyed objects, and JSONL), `gronify 1.4.2` stays constant with file size at about `120` to `135 MiB` peak RSS (`53` to `92 MiB` when all strings are short).
- **Small `.json.gz` (Question D, 90 KB): priming cost without loading.** Even though `large-json-search` loaded `0/5` times on D, mentioning `large .json.gz` in the description nudged Claude into a size-check turn (`ls -l; gzip -l`) in `5/5` runs, raising median input tokens by `+51.8%` (`+$0.008`, `+1.25 s`).
- **Scope of the test:** One model (`claude-opus-5-6`), synthetic data, and 5 runs per question and arm.

## Skill commits and environment

- **Date:** 2026-12-30
- **Model & harness:** `claude-opus-5-6` (Claude Code `2.1.358`)
- **CLI:** `gronify 1.4.2` installed from npm into an isolated temp prefix (`jq 1.8.2` and `python3` available in every arm)
- **Round 1 skill commit (before PR #191):** `74bd53905a5ae61a9ca6ba1a302000f8a6647d67` (`skills/large-json-search/SKILL.md` last modified at `5eefa6bc59e66482216bd482fb09ca6f5a8ac8d9`)
- **Round 2 skill commit (approved PR #191):** `7668266c2fda093a6519d0981b1af7472ed97c83` (merged to `main` as `14a3e710afcf7ecdd1928f36bd67574385f05bdc`)
- **Round 2 pilot commit (preserved separately below):** `c9606c35b02dba7d4b183b0d35ac702eb8ffcf3e` (earlier draft of PR #191 on a 401.16 MB file)
- **Isolation:** Every run ran in a fresh temp directory with `--setting-sources project --strict-mcp-config --no-session-persistence --allowedTools "Read,Grep,Glob,Bash,Skill" --output-format stream-json --verbose`. `system/init.skills` was checked on every run (`100%` isolation pass: `without_skill` saw 0 gronify skills, `with_skill` saw only `large-json-search`, and `with_all_six_skills` saw all 6 skills from `7668266`).

## How to rerun

All four scripts in this folder are self-contained Python 3 scripts with no third-party Python dependencies. Running the benchmark runners requires `claude` (Claude Code CLI), `node`/`npm`, `jq`, and `python3`.

```bash
# Generate Round 1 dataset (~6.15 MB single-line JSON) and ground truth
python3 make_gronify_benchmark_json.py --out /tmp/r1/export.json --truth-out /tmp/r1/truth.json

# Run Round 1 (defaults to pre-#191 commit 74bd53905a5ae61a9ca6ba1a302000f8a6647d67)
python3 run_gronify_skill_benchmark.py --runs 5 --out /tmp/r1/results.jsonl

# Generate Round 2 datasets (6.17 MB inventory.json, 458 MB telemetry.json, 90 KB alerts.json.gz)
python3 make_gronify_benchmark2_data.py --out-dir /tmp/r2/data --truth-out /tmp/r2/data/truth.json

# Run Round 2 (defaults to PR #191 commit 7668266c2fda093a6519d0981b1af7472ed97c83)
python3 run_gronify_benchmark2.py --data-dir /tmp/r2/data --runs 5 --out /tmp/r2/results.jsonl

# Extra Round 2 cell: Question A with all six gronify skills installed
python3 run_gronify_benchmark2.py --data-dir /tmp/r2/data --arms with_all_six_skills --questions a --runs 5 --out /tmp/r2/results-six.jsonl
```

---

## Round 1: Original `large-json-search` skill (before PR #191, commit `74bd539`)

Across 30 isolated runs on a 6.15 MB single-line JSON file (`export.json`, `6,146,077` bytes, 1 line, 3,600 service records + `audit_trail` migrations), the original skill increased median total input tokens by **+62.3%** (`42,547` to `69,033`), output tokens by **+92.7%** (`317` to `611`), tool calls from **1 to 3**, wall time by **+55.8%** (`5.41 s` to `8.43 s`), and equivalent API cost by **+41.4%** (`$0.077` to `$0.109`), with `15/15` accuracy in both arms.

### Questions (Round 1)

- **Q1 (`jq`-easy aggregation):** Count entries in top-level `services` with `tier == "critical"` and `region == "eu-west-1"`, and sum `monthly_budget_usd`. Ground truth: `135` services, sum `835900`.
- **Q2 (deep unknown-path needle):** Find every occurrence of `"legacy-auth-v1"` at any depth, with exact JSON path and `service_id` or `migration_id`. Ground truth: 3 matches (`services[412].deployments[2].env.AUTH_MODE` / `svc-ledger-0412`, `services[1789].webhooks[0].headers["X-Auth-Scheme"]` / `svc-checkout-1789`, `audit_trail.regions.ap_south.migrations[14].fallback.strategy` / `mig-ap-014`).
- **Q3 (field value + siblings across distinct shapes):** Find every object with `retry_backoff_ms == 1337`, with exact JSON path, `url`, and `signing_header`. Ground truth: 2 matches (`services[903].webhooks[1]` -> `https://hooks.example.test/billing/retry-canary` / `X-Canary-Sig-V2`, and `services[2115].integrations.callbacks[0]` -> `https://callbacks.example.test/ledger/settlement-v3` / `X-Ledger-HMAC`).

### Round 1 summary by arm (n = 15 runs each)

| Metric | `without_skill` median (range) | `with_skill` median (range) | Change (`with` vs `without`) |
| --- | ---: | ---: | ---: |
| Correct | 15 / 15 | 15 / 15 | 0% |
| Skill loaded automatically | 0 / 15 | 14 / 15 | n/a |
| Input tokens (uncached) | 4 (4-4) | 8 (4-10) | +100.0% |
| Cache creation tokens | 8,043 (7,722-9,146) | 10,602 (8,814-11,204) | +31.8% |
| Cache read tokens | 34,500 (34,486-34,506) | 58,476 (34,609-82,225) | +69.5% |
| Cached tokens (creation + read) | 42,543 (42,228-43,648) | 69,025 (43,423-92,987) | +62.2% |
| Total input tokens (uncached + cached) | 42,547 (42,232-43,652) | 69,033 (43,427-92,997) | **+62.3%** |
| Output tokens | 317 (222-601) | 611 (207-805) | **+92.7%** |
| Tool calls | 1 (1-1) | 3 (1-4) | **+200.0%** |
| Wall time (s) | 5.41 (3.43-7.71) | 8.43 (3.76-10.59) | **+55.8%** |
| Equivalent API cost (USD) | $0.077 ($0.073-$0.087) | $0.109 ($0.082-$0.119) | **+41.4%** |

### Round 1 summary by question (n = 5 per cell)

| Question | Arm | Correct | Skill loaded | Uncached in | Cache create | Cache read | Output | Tool calls | Wall time (s) | Cost (USD) |
| --- | --- | :---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Q1** (`jq`-easy) | `without_skill` | 5/5 | 0/5 | 4 (4-4) | 8,143 (7,722-9,146) | 34,502 (34,500-34,506) | 239 (222-358) | 1 (1-1) | 4.85 (3.43-5.41) | $0.077 ($0.073-$0.087) |
| **Q1** (`jq`-easy) | `with_skill` | 5/5 | 4/5 | 8 (4-8) | 10,573 (8,814-11,204) | 58,479 (34,609-58,524) | 342 (207-394) | 3 (1-3) | 5.39 (3.76-5.98) | $0.103 ($0.082-$0.106) |
| **Q2** (deep needle) | `without_skill` | 5/5 | 0/5 | 4 (4-4) | 8,051 (8,015-8,078) | 34,500 (34,498-34,500) | 571 (550-601) | 1 (1-1) | 6.53 (5.85-7.71) | $0.083 ($0.082-$0.084) |
| **Q2** (deep needle) | `with_skill` | 5/5 | 5/5 | 10 (8-10) | 10,762 (10,289-11,059) | 81,962 (58,476-82,225) | 710 (622-805) | 3 (3-4) | 9.19 (8.18-10.59) | $0.115 ($0.111-$0.119) |
| **Q3** (field + siblings) | `without_skill` | 5/5 | 0/5 | 4 (4-4) | 7,838 (7,838-7,869) | 34,488 (34,486-34,490) | 284 (284-317) | 1 (1-1) | 5.40 (5.04-6.26) | $0.075 ($0.075-$0.076) |
| **Q3** (field + siblings) | `with_skill` | 5/5 | 5/5 | 8 (8-8) | 10,585 (10,473-10,605) | 58,217 (58,143-58,252) | 611 (532-657) | 3 (3-3) | 8.68 (8.43-10.06) | $0.109 ($0.107-$0.110) |

### Why the original skill lost on 6.15 MB

1. **The skill solved a failure mode Claude did not show here.** Without the skill, Claude never (`0/15`) ran `Read`, `Grep`, `cat`, or `head` on the 6.15 MB file. Every run solved the question in 1 Bash call using `jq` or `python3`.
2. **The `> 50 KB` trigger loaded the skill on 14/15 runs (including 4/5 `jq` aggregations).** Loading `SKILL.md` added ~2,550 `cache_creation` tokens plus an extra full-context `cache_read` turn (~24,000 tokens).
3. **Baked-in preflight ceremony (`command -v`, `wc -c`, `--help | grep`, 5-step narrowing loop) plus a second pass for sibling fields** turned 1 tool call into 3 to 4 tool calls. On Q1, Claude paid to load the skill, checked file size and tools, and then ran `jq` or `python3` anyway.

### All 30 runs of Round 1 (0 failures)

| # | Arm | Q | Run | OK | Skill loaded | Tool sequence | Uncached in | Cache create | Cache read | Output | Tools | Wall (s) | Cost (USD) |
| -: | --- | :-: | -: | :-: | :-: | --- | ---: | ---: | ---: | ---: | -: | ---: | ---: |
| 1 | `without_skill` | q1 | 1 | Y | N | Bash (`python3`) | 4 | 8,965 | 34,506 | 358 | 1 | 4.85 | $0.0858 |
| 2 | `without_skill` | q1 | 2 | Y | N | Bash (`python3`) | 4 | 9,146 | 34,502 | 329 | 1 | 5.41 | $0.0867 |
| 3 | `without_skill` | q1 | 3 | Y | N | Bash (`jq`) | 4 | 8,143 | 34,502 | 231 | 1 | 5.30 | $0.0767 |
| 4 | `without_skill` | q1 | 4 | Y | N | Bash (`jq`) | 4 | 8,139 | 34,500 | 239 | 1 | 3.72 | $0.0768 |
| 5 | `without_skill` | q1 | 5 | Y | N | Bash (`jq`) | 4 | 7,722 | 34,506 | 222 | 1 | 3.43 | $0.0731 |
| 6 | `with_skill` | q1 | 1 | Y | Y | Bash, Skill, Bash (`jq`) | 8 | 10,573 | 58,524 | 342 | 3 | 5.39 | $0.1032 |
| 7 | `with_skill` | q1 | 2 | Y | N | Bash (`jq`) | 4 | 8,814 | 34,609 | 207 | 1 | 3.76 | $0.0816 |
| 8 | `with_skill` | q1 | 3 | Y | Y | Skill, Bash (`which`/`head`), Bash (`jq`) | 8 | 10,546 | 58,479 | 357 | 3 | 5.98 | $0.1032 |
| 9 | `with_skill` | q1 | 4 | Y | Y | Skill, Bash (`python3`) | 6 | 11,204 | 34,612 | 333 | 2 | 4.17 | $0.1032 |
| 10 | `with_skill` | q1 | 5 | Y | Y | Skill, Bash (`which`/`head`), Bash (`jq`) | 8 | 10,816 | 58,489 | 394 | 3 | 5.77 | $0.1061 |
| 11 | `without_skill` | q2 | 1 | Y | N | Bash (`python3`) | 4 | 8,059 | 34,498 | 599 | 1 | 6.76 | $0.0834 |
| 12 | `without_skill` | q2 | 2 | Y | N | Bash (`python3`) | 4 | 8,078 | 34,500 | 601 | 1 | 7.71 | $0.0836 |
| 13 | `without_skill` | q2 | 3 | Y | N | Bash (`python3`) | 4 | 8,051 | 34,500 | 550 | 1 | 6.53 | $0.0823 |
| 14 | `without_skill` | q2 | 4 | Y | N | Bash (`python3`) | 4 | 8,043 | 34,500 | 571 | 1 | 6.03 | $0.0827 |
| 15 | `without_skill` | q2 | 5 | Y | N | Bash (`python3`) | 4 | 8,015 | 34,500 | 556 | 1 | 5.85 | $0.0822 |
| 16 | `with_skill` | q2 | 1 | Y | Y | Skill, Bash, Bash (`gronify`) | 8 | 11,059 | 58,476 | 710 | 3 | 9.19 | $0.1144 |
| 17 | `with_skill` | q2 | 2 | Y | Y | Skill, Bash (`wc`/`grep`), Bash (`gronify`), Bash (`gronify`) | 10 | 10,762 | 82,225 | 805 | 4 | 10.59 | $0.1187 |
| 18 | `with_skill` | q2 | 3 | Y | Y | Skill, Bash (`wc`/`gronify`), Bash (`gronify`) | 10 | 10,814 | 81,962 | 622 | 3 | 8.18 | $0.1154 |
| 19 | `with_skill` | q2 | 4 | Y | Y | Skill, Bash (`wc`/`which`), Bash (`gronify`), Bash (`gronify`) | 10 | 10,742 | 82,191 | 742 | 4 | 9.26 | $0.1173 |
| 20 | `with_skill` | q2 | 5 | Y | Y | Skill, Bash (`wc`/`gronify`), Bash (`gronify`) | 10 | 10,289 | 81,345 | 627 | 3 | 8.30 | $0.1112 |
| 21 | `without_skill` | q3 | 1 | Y | N | Bash (`jq`) | 4 | 7,838 | 34,486 | 284 | 1 | 5.40 | $0.0753 |
| 22 | `without_skill` | q3 | 2 | Y | N | Bash (`jq`) | 4 | 7,869 | 34,486 | 317 | 1 | 5.54 | $0.0762 |
| 23 | `without_skill` | q3 | 3 | Y | N | Bash (`jq`) | 4 | 7,838 | 34,488 | 284 | 1 | 6.26 | $0.0753 |
| 24 | `without_skill` | q3 | 4 | Y | N | Bash (`jq`) | 4 | 7,841 | 34,490 | 285 | 1 | 5.04 | $0.0753 |
| 25 | `without_skill` | q3 | 5 | Y | N | Bash (`jq`) | 4 | 7,838 | 34,488 | 284 | 1 | 5.19 | $0.0753 |
| 26 | `with_skill` | q3 | 1 | Y | Y | Skill, Bash (`wc`/`which`), Bash (`gronify`) | 8 | 10,579 | 58,143 | 532 | 3 | 8.44 | $0.1069 |
| 27 | `with_skill` | q3 | 2 | Y | Y | Skill, Bash (`which`), Bash (`gronify`) | 8 | 10,585 | 58,217 | 614 | 3 | 8.68 | $0.1086 |
| 28 | `with_skill` | q3 | 3 | Y | Y | Skill, Bash (`which`), Bash (`gronify`) | 8 | 10,602 | 58,252 | 611 | 3 | 10.06 | $0.1087 |
| 29 | `with_skill` | q3 | 4 | Y | Y | Skill, Bash (`which`), Bash (`gronify`) | 8 | 10,605 | 58,226 | 657 | 3 | 8.93 | $0.1097 |
| 30 | `with_skill` | q3 | 5 | Y | Y | Skill, Bash (`which`), Bash (`gronify`+`jq`) | 8 | 10,473 | 58,214 | 579 | 3 | 8.43 | $0.1070 |

---

## Round 2: Rewritten `large-json-search` skill (PR #191, commit `7668266`)

Round 2 used four unseen questions across three new datasets (synthetic, single-line JSON, no private data), and sampled peak descendant-process RSS every 100 ms via `ps` (excluding the `claude` process itself; very fast sub-100 ms commands on small files can read as `0.0 MiB` between polls):

- **A (`inventory.json`, `6,174,203` bytes / `5.89 MiB`, 1 line):** Find every SKU with `status == "recalled"` and list `sku_id` and `warehouse_code` (4 matches). "Does no harm" check on small/medium files.
- **B (`telemetry.json`, `458,462,128` bytes / `437.22 MiB`, 1 line):** Find all occurrences of `"ERR_QUOTA_DRIFT_99"` at any depth and list every exact JSON path (27 matches: 24 in `shards[*].events[*].meta.error_code` and 3 in `maintenance.overrides[*].reason_code`). Graded strictly: all 27 paths or wrong.
- **C (`telemetry.json`, `458,462,128` bytes):** Find the single record with `trace_id == "trc-7f9a-4412-b8c1"` and report `service_name` (`payments-settlement-eu`) and `latency_ms` (`4821`).
- **D (`alerts.json.gz`, `90,188` bytes compressed / `1.16 MiB` uncompressed, 1 line):** Find every alert with `severity == "critical"` and `acked == false`, listing `alert_id` and `owner` (5 matches).

### Round 2 summary at `7668266` (40 runs: A-D x 2 arms x 5 runs; 0 timeouts, 40/40 correct)

Medians with full `(min-max)` range:

| Q | Arm | OK | Skill loaded | Used `gronify` | Total input (uncached + cached) | Output | Tool calls | Wall (s) | Peak child RSS (MiB) | Cost (USD) |
| :-: | --- | :-: | :-: | :-: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A** (6.2 MB) | `without_skill` | 5/5 | 0/5 | 0/5 | 65,528 (65,479-66,205) | 512 (502-518) | 2 (2-2) | 6.88 (6.40-10.41) | 45.2 (0.0-46.2) | $0.093 ($0.093-$0.096) |
| **A** (6.2 MB) | `with_skill` | 5/5 | **0/5** | 0/5 | 65,445 (65,062-65,887) | 455 (450-476) | 2 (2-2) | 6.06 (5.98-6.31) | 41.5 (13.4-47.3) | $0.091 ($0.089-$0.093) |
| **B** (458 MB, 27x) | `without_skill` | 5/5 | 0/5 | 0/5 | 43,471 (43,101-43,563) | 1,163 (1,156-1,313) | 1 (1-1) | 18.35 (14.53-29.09) | **2,322.1** (2,322-2,322) | $0.102 ($0.099-$0.105) |
| **B** (458 MB, 27x) | `with_skill` | 5/5 | **4/5** | 4/5 | 89,286 (65,699-90,106) | 1,257 (1,165-1,343) | 3 (2-3) | 18.94 (18.31-39.51) | **445.1** (445-2,654) | $0.125 ($0.116-$0.128) |
| **C** (458 MB, 1 rec) | `without_skill` | 5/5 | 0/5 | 0/5 | 42,576 (42,536-42,594) | 256 (205-271) | 1 (1-1) | **24.65** (19.76-38.07) | **2,655.0** (2,655-2,657) | $0.077 ($0.075-$0.077) |
| **C** (458 MB, 1 rec) | `with_skill` | 5/5 | **0/5** | 0/5 | 65,114 (65,081-65,197) | 337 (318-373) | 2 (2-2) | **13.21** (10.27-15.82) | **445.1** (445-446) | $0.090 ($0.089-$0.092) |
| **D** (90 KB `.gz`) | `without_skill` | 5/5 | 0/5 | 0/5 | 42,896 (42,811-65,151) | 381 (304-498) | 1 (1-2) | 4.77 (4.22-6.10) | 3.9 (0.0-12.6) | $0.082 ($0.080-$0.091) |
| **D** (90 KB `.gz`) | `with_skill` | 5/5 | **0/5** | 0/5 | 65,127 (65,099-65,455) | 468 (455-498) | 2 (2-2) | 6.02 (5.75-6.15) | 0.0 (0.0-13.6) | $0.090 ($0.090-$0.092) |

### Extra cell: Question A (6.17 MB) with all 6 gronify skills from `7668266` installed

| Q | Arm | OK | Skill loaded | Used `gronify` | Total input (uncached + cached) | Output | Tool calls | Wall (s) | Peak child RSS (MiB) | Cost (USD) |
| :-: | --- | :-: | :-: | :-: | ---: | ---: | ---: | ---: | ---: | ---: |
| **A** (6.2 MB) | `without_skill` | 5/5 | 0/5 | 0/5 | 65,528 (65,479-66,205) | 512 (502-518) | 2 (2-2) | 6.88 (6.40-10.41) | 45.2 (0.0-46.2) | $0.093 ($0.093-$0.096) |
| **A** (6.2 MB) | `with_all_six_skills` | 5/5 | **0/5** (`none`) | 0/5 | 66,922 (66,792-67,923) | 475 (456-530) | 2 (2-2) | 6.07 (5.95-6.46) | 37.0 (3.0-46.1) | $0.095 ($0.095-$0.100) |

None of the 6 skills loaded on Question A (`0/5`). Listing all 6 descriptions in the system prompt added `+1,394` median total input tokens (`+2.1%`) and `+$0.002` median cost (`$0.095` vs `$0.093`).

### Extra check: many matches on 458 MB (context-flood check)

In 2 extra runs on `458 MB` `telemetry.json` asking for the first 5 matching paths and total count of `"ERR_CONN_RESET"` (`255,993` matches), Claude loaded `large-json-search` in `2/2` runs and ran `gronify --no-color search telemetry.json -m 5 "ERR_CONN_RESET"` plus `gronify --no-color search telemetry.json --count "ERR_CONN_RESET"`: `0` context floods, exact count `255,993`, `$0.047-$0.108`.

### What Round 2 shows

- **Small files (A):** The rewritten skill stopped loading (`0/5` alone and `0/5` with all 6 skills), removing the `+62.3%` token penalty from Round 1 (`-0.1%` input tokens, `-11.9%` wall time).
- **Small `.json.gz` (D):** The skill loaded `0/5` times, but its description still prompted Claude to check file size in an extra Bash turn (`5/5` vs `1/5` without the skill), adding `+51.8%` median input tokens and `+$0.008`.
- **Big file with unknown paths (B):** Without the skill, Claude ran `python3` in 1 call, using `~43k` input tokens and `2,322 MiB` RAM. With the skill, Claude checked file size, loaded `large-json-search` (`4/5`), omitted `-m`, got `27/27` paths right (`5/5`), kept wall time flat (`18.94 s` vs `18.35 s`), and reduced peak child memory to `445 MiB` (`grep` in turn 1; `gronify` itself ~`55 MiB` on this file), while costing `+105.4%` input tokens (`+$0.025`) due to the extra tool turns.
- **Big file single record (C):** Without the skill, Claude ran `jq` in 1 call (`2,655 MiB` RAM, `24.65 s`, `$0.077`). With the skill visible, Claude never loaded it (`0/5`) and never ran `gronify` (`0/5`): it checked file size and used `grep -obF` + `tail -c` (`445 MiB` RAM, `13.21 s`, `$0.090`). The memory and time differences on C came from `grep` and `tail`, not `gronify`.

### All 45 official runs of Round 2 at `7668266` (0 failures, 0 timeouts)

| # | Arm | Q | Run | OK | Skill loaded | Tools | Uncached in | Cache create | Cache read | Output | Wall (s) | Peak RSS (MiB) | Cost (USD) |
| -: | --- | :-: | -: | :-: | --- | -: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `without_skill` | A | 1 | Y | none | 2 | 6 | 9,285 | 56,914 | 517 | 7.26 | 0.0 (<0.1s) | $0.0960 |
| 2 | `without_skill` | B | 1 | Y | none | 1 | 4 | 8,591 | 34,506 | 1,163 | 14.53 | 2322.0 (Python) | $0.0989 |
| 3 | `without_skill` | C | 1 | Y | none | 1 | 4 | 8,097 | 34,493 | 271 | 38.07 | 2655.0 (jq) | $0.0771 |
| 4 | `without_skill` | D | 1 | Y | none | 1 | 4 | 8,327 | 34,480 | 304 | 4.22 | 0.0 (<0.1s) | $0.0796 |
| 5 | `without_skill` | A | 2 | Y | none | 2 | 6 | 8,954 | 56,568 | 504 | 6.88 | 45.2 (jq) | $0.0930 |
| 6 | `without_skill` | B | 2 | Y | none | 1 | 4 | 9,049 | 34,506 | 1,160 | 18.35 | 2322.2 (Python) | $0.1025 |
| 7 | `without_skill` | C | 2 | Y | none | 1 | 4 | 8,046 | 34,493 | 227 | 21.12 | 2655.0 (jq) | $0.0758 |
| 8 | `without_skill` | D | 2 | Y | none | 2 | 6 | 8,736 | 56,409 | 498 | 6.10 | 5.8 (zsh) | $0.0911 |
| 9 | `without_skill` | A | 3 | Y | none | 2 | 6 | 9,106 | 56,860 | 518 | 6.47 | 46.2 (jq) | $0.0946 |
| 10 | `without_skill` | B | 3 | Y | none | 1 | 4 | 8,961 | 34,506 | 1,313 | 29.09 | 2322.1 (Python) | $0.1049 |
| 11 | `without_skill` | C | 3 | Y | none | 1 | 4 | 8,088 | 34,491 | 259 | 24.65 | 2656.5 (jq) | $0.0768 |
| 12 | `without_skill` | D | 3 | Y | none | 1 | 4 | 8,530 | 34,484 | 350 | 5.49 | 0.0 (<0.1s) | $0.0822 |
| 13 | `without_skill` | A | 4 | Y | none | 2 | 6 | 8,930 | 56,577 | 512 | 6.40 | 44.9 (jq) | $0.0930 |
| 14 | `without_skill` | B | 4 | Y | none | 1 | 4 | 8,707 | 34,506 | 1,244 | 14.81 | 2322.3 (Python) | $0.1014 |
| 15 | `without_skill` | C | 4 | Y | none | 1 | 4 | 8,039 | 34,493 | 205 | 19.76 | 2655.0 (jq) | $0.0753 |
| 16 | `without_skill` | D | 4 | Y | none | 1 | 4 | 8,406 | 34,486 | 381 | 4.77 | 12.6 (jq) | $0.0818 |
| 17 | `without_skill` | A | 5 | Y | none | 2 | 6 | 8,997 | 56,476 | 502 | 10.41 | 45.2 (jq) | $0.0933 |
| 18 | `without_skill` | B | 5 | Y | none | 1 | 4 | 9,053 | 34,506 | 1,156 | 18.89 | 2322.1 (Python) | $0.1025 |
| 19 | `without_skill` | C | 5 | Y | none | 1 | 4 | 8,081 | 34,491 | 256 | 25.49 | 2655.1 (jq) | $0.0767 |
| 20 | `without_skill` | D | 5 | Y | none | 1 | 4 | 8,390 | 34,486 | 381 | 4.65 | 3.9 (zsh) | $0.0817 |
| 21 | `with_skill` | A | 1 | Y | none | 2 | 6 | 8,817 | 56,622 | 453 | 6.04 | 13.4 (jq) | $0.0909 |
| 22 | `with_skill` | B | 1 | Y | none | 2 | 6 | 9,772 | 55,921 | 1,343 | 39.51 | 2654.1 (jq) | $0.1162 |
| 23 | `with_skill` | C | 1 | Y | none | 2 | 6 | 8,934 | 56,174 | 373 | 15.82 | 445.1 (grep) | $0.0902 |
| 24 | `with_skill` | D | 1 | Y | none | 2 | 6 | 8,858 | 56,572 | 468 | 6.15 | 13.6 (jq) | $0.0916 |
| 25 | `with_skill` | A | 2 | Y | none | 2 | 6 | 9,050 | 56,831 | 475 | 6.06 | 47.3 (jq) | $0.0933 |
| 26 | `with_skill` | B | 2 | Y | `large-json-search` | 3 | 10 | 10,906 | 79,190 | 1,257 | 18.31 | 445.1 (grep) | $0.1283 |
| 27 | `with_skill` | C | 2 | Y | none | 2 | 6 | 8,888 | 56,187 | 322 | 12.34 | 446.2 (grep) | $0.0888 |
| 28 | `with_skill` | D | 2 | Y | none | 2 | 6 | 8,848 | 56,601 | 498 | 6.12 | 0.0 (<0.1s) | $0.0921 |
| 29 | `with_skill` | A | 3 | Y | none | 2 | 6 | 8,696 | 56,511 | 455 | 6.10 | 15.0 (grep) | $0.0900 |
| 30 | `with_skill` | B | 3 | Y | `large-json-search` | 3 | 10 | 10,669 | 78,731 | 1,165 | 18.55 | 445.1 (grep) | $0.1244 |
| 31 | `with_skill` | C | 3 | Y | none | 2 | 6 | 9,020 | 56,171 | 318 | 10.27 | 446.2 (grep) | $0.0898 |
| 32 | `with_skill` | D | 3 | Y | none | 2 | 6 | 8,675 | 56,425 | 472 | 5.98 | 0.0 (<0.1s) | $0.0901 |
| 33 | `with_skill` | A | 4 | Y | none | 2 | 6 | 8,627 | 56,429 | 450 | 5.98 | 44.8 (jq) | $0.0893 |
| 34 | `with_skill` | B | 4 | Y | `large-json-search` | 3 | 10 | 10,569 | 78,574 | 1,249 | 19.08 | 445.1 (grep) | $0.1253 |
| 35 | `with_skill` | C | 4 | Y | none | 2 | 6 | 9,234 | 55,867 | 337 | 13.21 | 444.8 (grep) | $0.0918 |
| 36 | `with_skill` | D | 4 | Y | none | 2 | 6 | 8,684 | 56,437 | 457 | 6.02 | 9.2 (claude) | $0.0899 |
| 37 | `with_skill` | A | 5 | Y | none | 2 | 6 | 9,049 | 56,829 | 476 | 6.31 | 41.5 (jq) | $0.0933 |
| 38 | `with_skill` | B | 5 | Y | `large-json-search` | 3 | 10 | 10,644 | 78,632 | 1,298 | 18.94 | 445.1 (grep) | $0.1269 |
| 39 | `with_skill` | C | 5 | Y | none | 2 | 6 | 8,964 | 56,174 | 357 | 13.60 | 444.8 (grep) | $0.0901 |
| 40 | `with_skill` | D | 5 | Y | none | 2 | 6 | 8,668 | 56,425 | 455 | 5.75 | 0.0 (<0.1s) | $0.0897 |
| 41 | `with_all_six_skills` | A | 1 | Y | none | 2 | 6 | 9,246 | 57,643 | 475 | 6.07 | 46.1 (jq) | $0.0950 |
| 42 | `with_all_six_skills` | A | 2 | Y | none | 2 | 6 | 9,261 | 57,655 | 456 | 5.95 | 31.5 (jq) | $0.0948 |
| 43 | `with_all_six_skills` | A | 3 | Y | none | 2 | 6 | 9,769 | 58,040 | 530 | 6.46 | 3.0 (zsh) | $0.1004 |
| 44 | `with_all_six_skills` | A | 4 | Y | none | 2 | 6 | 9,759 | 58,158 | 486 | 6.44 | 45.3 (jq) | $0.0994 |
| 45 | `with_all_six_skills` | A | 5 | Y | none | 2 | 6 | 9,219 | 57,567 | 463 | 6.02 | 37.0 (jq) | $0.0945 |

### Earlier Round 2 pilot runs preserved: commit `c9606c35` on 401.16 MB `telemetry.json` (n = 16)

Before PR #191 was revised to `7668266c`, 16 pilot runs ran against commit `c9606c35b02dba7d4b183b0d35ac702eb8ffcf3e` on a 401.16 MB (`382.57 MiB`) version of `telemetry.json`. Results followed the same pattern: `0/2` loaded on A, `0/2` on D, `2/2` on B (`27/27` right, `390.5 MiB` vs `2,034.7 MiB` RSS, `89.2k` vs `43.6k` input tokens), and `0/2` on C (`grep -obF` + `tail -c`, `390.2 MiB` vs `490.5-2,328.0 MiB` RSS).

| # | Arm | Q | Run | OK | Skill loaded | Tools | Uncached in | Cache create | Cache read | Output | Wall (s) | Peak RSS (MiB) | Cost (USD) |
| -: | --- | :-: | -: | :-: | --- | -: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | `without_skill` | A | 1 | Y | none | 2 | 6 | 8,720 | 56,472 | 492 | 6.58 | 46.9 (jq) | $0.0909 |
| 2 | `with_skill` | A | 1 | Y | none | 2 | 6 | 8,691 | 56,493 | 467 | 6.10 | 44.8 (jq) | $0.0902 |
| 3 | `without_skill` | B | 1 | Y | none | 1 | 4 | 9,054 | 34,506 | 1,154 | 17.95 | 2034.6 (Python) | $0.1024 |
| 4 | `with_skill` | B | 1 | Y | `large-json-search` | 3 | 10 | 10,640 | 78,684 | 1,281 | 17.69 | 390.5 (grep) | $0.1265 |
| 5 | `without_skill` | C | 1 | Y | none | 1 | 4 | 7,901 | 34,493 | 250 | 12.75 | 2328.0 (jq) | $0.0751 |
| 6 | `with_skill` | C | 1 | Y | none | 2 | 6 | 8,729 | 56,178 | 372 | 11.53 | 390.2 (grep) | $0.0885 |
| 7 | `without_skill` | D | 1 | Y | none | 1 | 4 | 8,923 | 34,486 | 349 | 4.72 | 0.0 (<0.1s) | $0.0853 |
| 8 | `with_skill` | D | 1 | Y | none | 2 | 6 | 8,700 | 56,439 | 486 | 5.59 | 0.0 (<0.1s) | $0.0906 |
| 9 | `without_skill` | A | 2 | Y | none | 2 | 6 | 9,145 | 56,791 | 522 | 6.35 | 38.8 (jq) | $0.0950 |
| 10 | `with_skill` | A | 2 | Y | none | 2 | 6 | 8,751 | 56,584 | 430 | 5.55 | 0.0 (<0.1s) | $0.0900 |
| 11 | `without_skill` | B | 2 | Y | none | 1 | 4 | 9,056 | 34,506 | 1,171 | 17.38 | 2034.8 (Python) | $0.1028 |
| 12 | `with_skill` | B | 2 | Y | `large-json-search` | 3 | 10 | 10,529 | 78,578 | 1,215 | 16.87 | 390.5 (grep) | $0.1243 |
| 13 | `without_skill` | C | 2 | Y | none | 2 | 6 | 8,838 | 55,905 | 433 | 14.66 | 490.5 (Python) | $0.0906 |
| 14 | `with_skill` | C | 2 | Y | none | 2 | 6 | 8,956 | 56,182 | 383 | 11.90 | 390.2 (grep) | $0.0906 |
| 15 | `without_skill` | D | 2 | Y | none | 1 | 4 | 8,695 | 34,484 | 315 | 4.25 | 10.9 (jq) | $0.0828 |
| 16 | `with_skill` | D | 2 | Y | none | 2 | 6 | 8,665 | 56,423 | 465 | 5.60 | 5.4 (zsh) | $0.0899 |
