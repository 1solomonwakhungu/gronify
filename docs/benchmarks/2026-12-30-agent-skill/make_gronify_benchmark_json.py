#!/usr/bin/env python3
"""Generate a deterministic, single-line >=5 MB JSON export for benchmarking.

Contains synthetic service-catalog and audit-trail records (no private data).
Outputs the JSON path, byte size, line count, and ground-truth answers for
three developer queries (Q1, Q2, Q3).
"""

import argparse
import json
import random
import sys
from pathlib import Path

SEED = 20261230

TIERS = ["standard", "standard", "standard", "high", "critical"]
REGIONS = ["us-east-1", "us-west-2", "eu-west-1", "eu-central-1", "ap-south-1"]
TEAMS = ["checkout", "billing", "identity", "search", "catalog", "notify", "edge", "ledger"]
ENVS = ["prod", "staging"]
AUTH_MODES = ["oidc-v2", "mtls-strict", "jwt-rs256"]


def build_dataset() -> dict:
    rng = random.Random(SEED)
    services = []

    for i in range(3600):
        tier = TIERS[rng.randrange(len(TIERS))]
        region = REGIONS[rng.randrange(len(REGIONS))]
        team = TEAMS[rng.randrange(len(TEAMS))]
        budget = rng.randrange(500, 12500, 50)
        svc_id = f"svc-{team}-{i:04d}"

        deployments = []
        for d in range(3):
            deployments.append(
                {
                    "deploy_id": f"dep-{i:04d}-{d}",
                    "env": {
                        "ENVIRONMENT": ENVS[d % 2],
                        "AUTH_MODE": AUTH_MODES[(i + d) % len(AUTH_MODES)],
                        "LOG_LEVEL": "info" if d == 0 else "warn",
                        "REGION": region,
                    },
                    "image": f"registry.internal/{team}/{svc_id}:v1.{d}.{rng.randrange(1, 40)}",
                    "replicas": rng.randrange(2, 12),
                    "healthy": True,
                }
            )

        webhooks = []
        for w in range(2):
            webhooks.append(
                {
                    "webhook_id": f"wh-{i:04d}-{w}",
                    "url": f"https://hooks.example.test/{team}/{svc_id}/v{w + 1}",
                    "signing_header": "X-Hub-Signature-256",
                    "retry_backoff_ms": rng.choice([250, 500, 1000, 2000, 5000]),
                    "headers": {
                        "Content-Type": "application/json",
                        "X-Auth-Scheme": "bearer-v2",
                    },
                    "enabled": True,
                }
            )

        svc = {
            "service_id": svc_id,
            "name": f"{team}-worker-{i:04d}",
            "tier": tier,
            "region": region,
            "owner_team": team,
            "monthly_budget_usd": budget,
            "tags": [team, region, tier, f"shard-{i % 16}"],
            "deployments": deployments,
            "webhooks": webhooks,
            "alerts": [
                {
                    "rule_id": f"al-{i:04d}-p99",
                    "metric": "http_request_duration_ms_p99",
                    "threshold": rng.choice([150, 250, 400, 800]),
                    "severity": "page" if tier == "critical" else "ticket",
                },
                {
                    "rule_id": f"al-{i:04d}-err",
                    "metric": "http_5xx_ratio",
                    "threshold": 0.01,
                    "severity": "page",
                },
            ],
            "compliance": {
                "pii": (i % 7 == 0),
                "soc2_scope": tier in ("high", "critical"),
                "last_reviewed": f"2026-{(i % 12) + 1:02d}-{(i % 28) + 1:02d}",
                "notes": f"Automated inventory snapshot for {svc_id} in {region} owned by {team}.",
            },
        }
        services.append(svc)

    # Plant Q2 needles ("legacy-auth-v1") at 3 non-obvious deep locations
    services[412]["deployments"][2]["env"]["AUTH_MODE"] = "legacy-auth-v1"
    services[1789]["webhooks"][0]["headers"]["X-Auth-Scheme"] = "legacy-auth-v1"

    # Plant Q3 needles (retry_backoff_ms == 1337) at 2 distinct shapes
    services[903]["webhooks"][1]["retry_backoff_ms"] = 1337
    services[903]["webhooks"][1]["url"] = "https://hooks.example.test/billing/retry-canary"
    services[903]["webhooks"][1]["signing_header"] = "X-Canary-Sig-V2"

    services[2115]["integrations"] = {
        "callbacks": [
            {
                "callback_id": "cb-2115-0",
                "url": "https://callbacks.example.test/ledger/settlement-v3",
                "signing_header": "X-Ledger-HMAC",
                "retry_backoff_ms": 1337,
                "enabled": True,
            }
        ]
    }

    migrations = []
    for m in range(40):
        migrations.append(
            {
                "migration_id": f"mig-ap-{m:03d}",
                "window": f"2026-11-{(m % 28) + 1:02d}T02:00:00Z",
                "fallback": {
                    "enabled": m % 3 == 0,
                    "strategy": "oidc-v2",
                },
            }
        )
    migrations[14]["fallback"]["strategy"] = "legacy-auth-v1"

    return {
        "export_meta": {
            "schema_version": "2026.12",
            "generated_at": "2026-12-30T00:00:00Z",
            "record_count": len(services),
            "source": "synthetic-benchmark-v1",
        },
        "organization": {
            "org_id": "org-example-bench",
            "default_region": "us-east-1",
            "environments": ["prod", "staging"],
        },
        "services": services,
        "audit_trail": {
            "regions": {
                "us_east": {"checked": True, "migrations": []},
                "eu_west": {"checked": True, "migrations": []},
                "ap_south": {"checked": True, "migrations": migrations},
            }
        },
    }


def compute_ground_truth(data: dict) -> dict:
    # Q1: critical + eu-west-1 count and sum of monthly_budget_usd
    q1_matches = [
        s for s in data["services"] if s["tier"] == "critical" and s["region"] == "eu-west-1"
    ]
    q1 = {
        "count": len(q1_matches),
        "monthly_budget_usd_sum": sum(s["monthly_budget_usd"] for s in q1_matches),
    }

    # Q2: every occurrence of "legacy-auth-v1" anywhere in JSON
    q2 = []

    def walk_str(node, path, parent_id=None):
        if isinstance(node, dict):
            cur_id = node.get("service_id") or node.get("migration_id") or parent_id
            for k, v in node.items():
                seg = f".{k}" if k.isidentifier() else f'["{k}"]'
                walk_str(v, f"{path}{seg}", cur_id)
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk_str(item, f"{path}[{idx}]", parent_id)
        elif node == "legacy-auth-v1":
            q2.append({"path": path, "parent_id": parent_id})

    walk_str(data, "json")

    # Q3: every object with retry_backoff_ms == 1337
    q3 = []

    def walk_backoff(node, path):
        if isinstance(node, dict):
            if node.get("retry_backoff_ms") == 1337:
                q3.append(
                    {
                        "path": path,
                        "url": node.get("url"),
                        "signing_header": node.get("signing_header"),
                    }
                )
            for k, v in node.items():
                seg = f".{k}" if k.isidentifier() else f'["{k}"]'
                walk_backoff(v, f"{path}{seg}")
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk_backoff(item, f"{path}[{idx}]")

    walk_backoff(data, "json")
    return {"q1": q1, "q2": q2, "q3": q3}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Path to write the single-line JSON file.",
    )
    parser.add_argument(
        "--truth-out",
        type=Path,
        default=None,
        help="Optional path to write ground-truth answers as JSON.",
    )
    args = parser.parse_args()

    data = build_dataset()
    raw = json.dumps(data, separators=(",", ":"))
    assert "\n" not in raw, "Output JSON must be a single line"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(raw + "\n", encoding="utf-8")

    truth = compute_ground_truth(data)
    if args.truth_out:
        args.truth_out.parent.mkdir(parents=True, exist_ok=True)
        args.truth_out.write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")

    size_mb = len(raw.encode("utf-8")) / (1024 * 1024)
    print(f"Wrote {args.out} ({len(raw.encode('utf-8')):,} bytes, {size_mb:.2f} MB, 1 line)")
    print(json.dumps(truth, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
