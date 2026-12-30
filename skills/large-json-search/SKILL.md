---
name: large-json-search
description: Streams JSON that is too big for memory, or where jq or python3 already failed or stalled (several hundred MB to multi-GB, unknown paths, ERR_STRING_TOO_LONG, or large .json.gz). Skip for smaller files or sums/counts that jq handles.
license: MIT
compatibility: Requires Node.js 20+ and the gronify CLI >= 1.2.0 (npm install -g gronify, brew install 1solomonwakhungu/tap/gronify, or npx gronify).
metadata:
  author: 1solomonwakhungu
  homepage: https://gronify.harlo.dev
  repository: https://github.com/1solomonwakhungu/gronify
---

# Streaming Search for Huge or Large Gzipped JSON

Use Gronify when a JSON file is too big for memory, when `jq` or `python3` already failed or stalled (several hundred MB to multi-GB, unknown paths, or `ERR_STRING_TOO_LONG`), or when streaming a large `.json.gz` / `.json.zst` / HTTP export.

Skip this skill for smaller files where `jq` or `python3` finishes cleanly in one call, and skip it for sums, counts, grouping, or reshaping that `jq` handles directly.

## One-command start

Go straight to the answer in one command. Do not run version checks, `wc -c`, or multi-step warm-ups first.

```bash
# Find all matching paths and values (file comes before pattern)
gronify --no-color search payload.json "needle"

# Count all matches in one streaming pass
gronify --no-color search payload.json --count "needle"

# Sample the first 20 matches with a JS regex (prefix hyphenated terms with --)
gronify --no-color search payload.json -m 20 --regex 'pattern'

# Stream large compressed exports without decompressing to disk
gzip -dc events.json.gz | gronify --no-color search "needle"

# Peek at top-level shape and first record (stops after 30 lines)
gronify --no-color flatten --limit 30 payload.json
```

## Key details

- **Argument order:** `gronify search <file> <term>` puts the file first and the search term second.
- **Caps and completeness:** `-m <n>` and `--limit <n>` stop reading immediately and exit `0`. 20 lines with `Stopped after 20 matches` on stderr is not a complete answer: omit `-m` (or use `--count`) whenever you need all matches or a total.
- **Sibling fields:** `gronify search` prints only the matching leaf line. To read sibling fields on matched array indexes, run one targeted regex pass (`^json\.items\[(12|88)\]\.(id|url) = `), or hand the path to `jq` if the file fits in RAM.
- **Other flags:** Pass `--jsonl` (1.4.0+) for `.jsonl` / `.ndjson`. Leave `--sort` off huge root objects (sorting a root object buffers to EOF and disables early stopping). Use `--exit-status -m 1` (`0` found, `1` not found, `2` error) for quiet existence checks.
- **Capped pipes:** When `-m` or `--limit` closes stdin early, upstream `gzip` / `zstd` / `curl` exits `141` (SIGPIPE) or `23`; leave `pipefail` off for capped pipes.
- **Exact numbers and fallback:** 64-bit integers and trailing decimals (`1.10`) print verbatim. If `gronify` is missing or lacks `-m` (pre-1.2.0), use `npx gronify` or `jq --stream`.

Reference: [Large JSON guide](https://gronify.harlo.dev/guides/large-json-files) · [AI agents guide](https://gronify.harlo.dev/guides/json-for-ai-agents) · [ERR_STRING_TOO_LONG guide](https://gronify.harlo.dev/guides/fix-err-string-too-long-json)
