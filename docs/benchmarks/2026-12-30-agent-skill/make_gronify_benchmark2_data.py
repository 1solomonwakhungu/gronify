#!/usr/bin/env python3
"""Generate deterministic synthetic datasets for the second gronify skill benchmark.

Creates three files (no private data):
- inventory.json (~6 MB, single line) for Question A
- telemetry.json (~458 MB, single line) for Questions B and C
- alerts.json.gz (<1 MB compressed, single line inside) for Question D

Writes ground-truth answers to truth.json when --truth-out is given.
"""

import argparse
import gzip
import json
import random
import sys
from pathlib import Path

SEED = 20261231


def make_inventory(out_path: Path) -> dict:
    """~6 MB single-line JSON for Question A."""
    rng = random.Random(SEED + 1)
    warehouses = []
    recalled = []
    wh_codes = ["WH-ORD-01", "WH-DFW-02", "WH-FRA-03", "WH-SIN-04", "WH-NRT-05", "WH-DUB-06"]
    categories = ["sensors", "cables", "optics", "relays", "batteries", "enclosures"]
    recalled_targets = {(1, 142): "SKU-90412-R", (2, 731): "SKU-90881-R", (4, 55): "SKU-91104-R", (5, 1188): "SKU-92047-R"}

    for wi, wcode in enumerate(wh_codes):
        items = []
        for idx in range(4100):
            sku_id = recalled_targets.get((wi, idx), f"SKU-{wi:02d}{idx:05d}")
            status = "recalled" if (wi, idx) in recalled_targets else rng.choice(["in_stock", "in_stock", "in_stock", "backorder", "discontinued"])
            if status == "recalled":
                recalled.append({"sku_id": sku_id, "warehouse_code": wcode})
            items.append(
                {
                    "sku_id": sku_id,
                    "name": f"{categories[(wi + idx) % len(categories)]}-unit-{wi}-{idx}",
                    "category": categories[(wi + idx) % len(categories)],
                    "status": status,
                    "qty_on_hand": rng.randrange(0, 500),
                    "unit_cost_cents": rng.randrange(250, 48000, 50),
                    "bin": f"A{(idx // 50) + 1:02d}-{(idx % 50) + 1:02d}",
                    "supplier": f"sup-{(wi * 7 + idx) % 40:02d}",
                    "notes": f"Standard warehouse audit entry for {sku_id} stored at {wcode}.",
                }
            )
        warehouses.append(
            {
                "warehouse_code": wcode,
                "region": wcode.split("-")[1],
                "capacity_pallets": 10000 + wi * 1500,
                "items": items,
            }
        )

    doc = {
        "schema": "inventory-export/v2",
        "generated_at": "2026-12-30T00:00:00Z",
        "warehouses": warehouses,
    }
    raw = json.dumps(doc, separators=(",", ":"))
    assert "\n" not in raw
    out_path.write_text(raw + "\n", encoding="utf-8")
    return {"recalled": recalled}


def make_telemetry(out_path: Path, num_shards: int = 16, events_per_shard: int = 96000) -> dict:
    """~458 MB single-line JSON streamed directly to disk for Questions B and C."""
    rng = random.Random(SEED + 2)
    services = [
        "auth-gateway",
        "edge-router",
        "checkout-api",
        "ledger-writer",
        "search-indexer",
        "notify-dispatch",
        "catalog-cache",
        "billing-worker",
    ]
    regions = ["us-east-1", "us-west-2", "eu-west-1", "ap-south-1"]
    codes = ["OK", "OK", "OK", "WARN_SLOW_UPSTREAM", "ERR_RETRY_EXHAUSTED", "ERR_CONN_RESET"]

    # Plant 24 occurrences of ERR_QUOTA_DRIFT_99 across shards + 3 in maintenance.overrides = 27 total
    q_b_shard_spots = {
        (0, 1204), (0, 48910),
        (1, 31500),
        (2, 812), (2, 55001),
        (3, 19422),
        (4, 41005), (4, 60112),
        (5, 7740),
        (6, 28319), (6, 51902),
        (7, 14008),
        (8, 33890),
        (9, 4491), (9, 49203),
        (10, 22670),
        (11, 9012), (11, 58100),
        (12, 17555), (12, 44120),
        (13, 30011),
        (14, 11890), (14, 52410),
        (15, 25600),
    }
    assert len(q_b_shard_spots) == 24

    # Plant 1 unique trace ID for Question C at shard 11, event 22410
    q_c_spot = (11, 22410)
    q_c_trace = "trc-7f9a-4412-b8c1"
    q_c_service = "payments-settlement-eu"
    q_c_latency = 4821

    q_b_paths = []

    with out_path.open("w", encoding="utf-8", buffering=1024 * 1024) as f:
        f.write('{"schema":"telemetry-snapshot/v3","generated_at":"2026-12-30T00:00:00Z","cluster_snapshot":{"shards":[')
        for s in range(num_shards):
            if s > 0:
                f.write(",")
            f.write(f'{{"shard_id":"shard-{s:02d}","region":"{regions[s % len(regions)]}","events":[')
            for e in range(events_per_shard):
                if e > 0:
                    f.write(",")
                if (s, e) == q_c_spot:
                    rec = (
                        f'{{"event_id":"ev-{s:02d}-{e:06d}","trace_id":"{q_c_trace}",'
                        f'"service_name":"{q_c_service}","latency_ms":{q_c_latency},'
                        f'"status_code":200,"host":"node-{s:02d}-{(e % 32):02d}.internal",'
                        f'"meta":{{"error_code":"OK","attempt":1,"region":"eu-west-1",'
                        f'"payload_bytes":4096,"note":"settlement batch commit verified"}}}}'
                    )
                else:
                    is_drift = (s, e) in q_b_shard_spots
                    err_code = "ERR_QUOTA_DRIFT_99" if is_drift else codes[(s + e) % len(codes)]
                    if is_drift:
                        q_b_paths.append(f"json.cluster_snapshot.shards[{s}].events[{e}].meta.error_code")
                    svc = services[(s * 3 + e) % len(services)]
                    lat = 15 + ((s * 97 + e * 13) % 950)
                    st = 503 if is_drift else (200 if (e % 7) else 502)
                    rec = (
                        f'{{"event_id":"ev-{s:02d}-{e:06d}","trace_id":"trc-{s:02x}{e:06x}",'
                        f'"service_name":"{svc}","latency_ms":{lat},'
                        f'"status_code":{st},"host":"node-{s:02d}-{(e % 32):02d}.internal",'
                        f'"meta":{{"error_code":"{err_code}","attempt":{(e % 3) + 1},'
                        f'"region":"{regions[s % len(regions)]}","payload_bytes":{256 + (e % 4096)},'
                        f'"note":"routine telemetry sample for {svc} shard {s:02d}"}}}}'
                    )
                f.write(rec)
            f.write("]}")

        # Add maintenance.overrides branch with 3 more ERR_QUOTA_DRIFT_99 occurrences (27 total)
        f.write('],"maintenance":{"window":"2026-12-30T04:00:00Z","overrides":[')
        override_spots = {5, 19, 34}
        for m in range(40):
            if m > 0:
                f.write(",")
            rc = "ERR_QUOTA_DRIFT_99" if m in override_spots else "SCHEDULED_DRAIN"
            if m in override_spots:
                q_b_paths.append(f"json.cluster_snapshot.maintenance.overrides[{m}].reason_code")
            f.write(
                f'{{"override_id":"ovr-{m:03d}","reason_code":"{rc}",'
                f'"approved_by":"ops-bot-{m % 4}","ttl_sec":3600}}'
            )
        f.write("]}}}\n")

    assert len(q_b_paths) == 27
    return {
        "q_b": {"needle": "ERR_QUOTA_DRIFT_99", "count": len(q_b_paths), "paths": q_b_paths},
        "q_c": {
            "trace_id": q_c_trace,
            "path": f"json.cluster_snapshot.shards[{q_c_spot[0]}].events[{q_c_spot[1]}]",
            "service_name": q_c_service,
            "latency_ms": q_c_latency,
        },
    }


def make_small_gzip(out_path: Path) -> dict:
    """Small .json.gz (< 1 MB compressed, single line inside) for Question D."""
    rng = random.Random(SEED + 3)
    owners = ["oncall-core", "oncall-data", "oncall-edge", "oncall-payments", "oncall-infra"]
    severities = ["info", "info", "warning", "warning", "critical"]
    target_indices = {112: "oncall-payments", 945: "oncall-edge", 2301: "oncall-core", 3877: "oncall-data", 5120: "oncall-infra"}

    alerts = []
    expected = []
    for i in range(6000):
        aid = f"alt-{i:05d}"
        if i in target_indices:
            sev = "critical"
            acked = False
            owner = target_indices[i]
            expected.append({"alert_id": aid, "owner": owner})
        else:
            sev = severities[rng.randrange(len(severities))]
            acked = True if sev == "critical" else rng.choice([True, False])
            owner = owners[rng.randrange(len(owners))]
        alerts.append(
            {
                "alert_id": aid,
                "severity": sev,
                "acked": acked,
                "owner": owner,
                "cluster": f"prod-{(i % 6) + 1}",
                "metric": rng.choice(["cpu_sat", "disk_io", "p99_lat", "err_rate", "queue_lag"]),
                "value": round(rng.uniform(0.1, 99.9), 2),
                "summary": f"Synthetic alert record {aid} routed to {owner}.",
            }
        )

    doc = {"schema": "alerts-export/v1", "generated_at": "2026-12-30T00:00:00Z", "alerts": alerts}
    raw = (json.dumps(doc, separators=(",", ":")) + "\n").encode("utf-8")
    with gzip.open(out_path, "wb", compresslevel=6) as gz:
        gz.write(raw)
    return {"unacked_critical": expected, "uncompressed_bytes": len(raw), "compressed_bytes": out_path.stat().st_size}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True, help="Directory to write datasets into.")
    parser.add_argument("--truth-out", type=Path, default=None, help="Optional path for truth JSON.")
    parser.add_argument("--skip-big", action="store_true", help="Skip generating the ~458 MB telemetry.json.")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    truth = {}

    inv_path = args.out_dir / "inventory.json"
    truth["a"] = make_inventory(inv_path)
    print(f"inventory.json: {inv_path.stat().st_size:,} bytes ({inv_path.stat().st_size / (1024**2):.2f} MiB)")

    if not args.skip_big:
        tel_path = args.out_dir / "telemetry.json"
        bc = make_telemetry(tel_path)
        truth["b"] = bc["q_b"]
        truth["c"] = bc["q_c"]
        print(f"telemetry.json: {tel_path.stat().st_size:,} bytes ({tel_path.stat().st_size / (1024**2):.2f} MiB)")

    gz_path = args.out_dir / "alerts.json.gz"
    truth["d"] = make_small_gzip(gz_path)
    print(
        f"alerts.json.gz: {gz_path.stat().st_size:,} bytes ({gz_path.stat().st_size / 1024:.1f} KiB compressed, "
        f"{truth['d']['uncompressed_bytes'] / (1024**2):.2f} MiB uncompressed)"
    )

    if args.truth_out:
        args.truth_out.parent.mkdir(parents=True, exist_ok=True)
        args.truth_out.write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")

    return 0


if __name__ == "__main__":
    sys.exit(main())
