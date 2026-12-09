"""Recompute archived B0, S0 and M16 GA1 results without a new simulation.

From the repository root:
    python scripts/aggregate_selected_results.py --out analysis/new

Original JSON, JSONL and trace files may be plain text or gzip-compressed.
Only the Python standard library and the adjacent phase_recovery.py are used.
"""

import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys


def require(condition, description):
    if not condition:
        raise ValueError(description)


def resolve_file(path):
    """Find a requested original file, allowing a .gz storage suffix."""
    path = Path(path)
    if path.is_file():
        return path
    compressed = path.with_name(path.name + ".gz")
    if compressed.is_file():
        return compressed
    raise FileNotFoundError(f"Missing original file: {path} (or {compressed.name})")


def open_text(path):
    """Open original content directly; detect gzip by its magic bytes."""
    path = resolve_file(path)
    with path.open("rb") as raw:
        compressed = raw.read(2) == b"\x1f\x8b"
    opener = gzip.open if compressed else open
    return opener(path, "rt", encoding="utf-8")


def read_json(path):
    with open_text(path) as stream:
        return json.load(stream)


def display_path(path, repo_root):
    """Keep repository-relative provenance portable between checkouts."""
    try:
        return str(path.resolve().relative_to(repo_root.resolve()))
    except ValueError:
        return str(path.resolve())


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def evaluate(name, folder, events, recover, records, mark_names, repo_root):
    trace = resolve_file(folder / "native_trace.tsv")
    marks, messages, deliveries = recover(trace, events, include_messages=True)
    rank_finishes = {}
    final_application = None
    for row in records(trace):
        if row[0] == "SH_RANK_FINISH":
            require(int(row[1]) not in rank_finishes, f"{name}: duplicate rank finish")
            rank_finishes[int(row[1])] = int(row[2])
        elif row[0] == "SH_T1_MESSAGES_FINAL":
            require(final_application is None, f"{name}: duplicate application footer")
            final_application = [int(value) for value in row[1:]]
    require(set(rank_finishes) == set(range(64)), f"{name}: incomplete rank coverage")
    require(final_application == [49536, 49536, 87575040, 89660719104, 0],
            f"{name}: unexpected message, packet-hop, byte or unfinished-message totals")

    transport = read_json(folder / "transport_summary.json")
    require(transport["clock_ticks_per_ns"] == 960, f"{name}: clock scale changed")
    require(transport["actual_credit_buffers_drained"], f"{name}: credits not drained")
    require(transport["leases_created"] == transport["leases_retired"], f"{name}: lease mismatch")
    require(transport["application_bytes"] == transport["application_delivered"] == 89660719104,
            f"{name}: transport payload totals differ")

    update = max(rank_finishes.values())
    drain = (transport["final_tick"] + 959) // 960
    all_open = 0
    actions = 0
    if name == "B0":
        receipt = read_json(folder / "input_manifest.json")
        input_hash = receipt["input_manifest_sha256"]
        binary_hash = receipt["binary_sha256"]
        audit = read_json(folder / "f32_audit.json")
        require(audit["status"] == "PASS", "B0: archived F32 audit failed")
        require(audit["T_update_ns"] == update and audit["T_drain_ns"] == drain,
                "B0: completion time disagrees with archived audit")
        recorded_ready = audit["T_drain_ns"]
        installed_pairs = 960
        original_case_id = "W1_B0_anchor"
    else:
        receipt = read_json(folder / "case_receipt.json")
        original_case_id = receipt["case_id"]
        require(original_case_id == {"S0": "A1", "M16": "M16"}[name],
                f"{name}: receipt belongs to a different case")
        app = read_json(folder / receipt["application_audit"])
        protocol = read_json(folder / receipt["native_protocol_audit"])
        require(app["status"] == protocol["status"] == "PASS", f"{name}: archived audit failed")
        require(app["T_update_ns"] == update == receipt["T_update_ns"],
                f"{name}: application completion differs from archived receipt")
        require(protocol["credit_conserved"] and protocol["no_active_old_epoch_at_end"],
                f"{name}: incomplete credit or epoch audit")
        require(protocol["all_64_nodes_open"], f"{name}: some nodes remain closed")
        all_open = protocol["all_open_final_ns"]
        actions = protocol["committed_actions"]
        recorded_ready = receipt["T_ready_ns"]
        installed_pairs = receipt["installed_pool_pair_count"]
        input_hash = receipt["ET_manifest_sha256"]
        binary_hash = receipt["binary_sha256"]
    ready = max(update, drain, all_open)
    require(ready == recorded_ready, f"{name}: readiness differs from archived receipt")
    marks.append(ready)
    durations = [end - start for start, end in zip(marks, marks[1:])]
    require(len(durations) == 10 and min(durations) > 0 and sum(durations) == ready,
            f"{name}: phase order or total does not match final readiness")

    footer = None
    with open_text(folder / "power.jsonl") as stream:
        for line in stream:
            record = json.loads(line)
            if record["record"] == "footer":
                require(footer is None, f"{name}: duplicate power footer")
                footer = record
    require(footer is not None and footer["F_ns"] == ready,
            f"{name}: energy window differs from final readiness")
    energy = math.fsum(footer["native_energy_components_J"].values())
    require(math.isclose(energy, math.fsum(footer["native_node_energy_J"]), rel_tol=0, abs_tol=1e-9),
            f"{name}: component and per-node energies disagree")

    row = {
        "candidate": name,
        "GA": 1,
        "tokens_per_update": 32768,
        "T_update_ns": update,
        "T_ready_ns": ready,
        "post_update_ready_ns": ready - update,
        "T_ready_ms": ready / 1e6,
        "tokens_per_second": 32768 * 1e9 / ready,
        "network_energy_J_per_update": energy,
        "network_energy_mJ_per_token": energy * 1e3 / 32768,
        "average_network_W": energy * 1e9 / ready,
        "peak_network_W": footer["native_peak_power_W"],
        "switch_actions": actions,
        "installed_pair_count": installed_pairs,
        "active_pair_count": 960,
        "application_messages": len(messages),
        "application_payload_bytes": sum(message[4] for message in messages.values()),
        "hardware_validated": False,
    }
    audit = {
        "status": "PASS",
        "source_case_directory": display_path(folder, repo_root),
        "original_case_id": original_case_id,
        "native_trace_file": display_path(trace, repo_root),
        "native_trace_sha256": sha256(trace),
        "ET_manifest_sha256": input_hash,
        "binary_sha256": binary_hash,
        "milestones_ns": dict(zip(mark_names, marks)),
        "durations_ns": durations,
        "rank_count": len(rank_finishes),
        "sent_messages": len(messages),
        "delivered_messages": len(deliveries),
        "application_footer": final_application,
        "leases_created": transport["leases_created"],
        "leases_retired": transport["leases_retired"],
        "credits_drained": transport["actual_credit_buffers_drained"],
        "application_update_ns": update,
        "transport_drain_ns": drain,
        "all_nodes_open_ns": all_open,
        "ready_ns": ready,
        "energy_footer_end_ns": footer["F_ns"],
        "energy_components_J": footer["native_energy_components_J"],
        "phase_duration_sum_ns": sum(durations),
    }
    return row, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    script_dir = Path(__file__).resolve().parent
    parser.add_argument("--repo-root", type=Path, default=script_dir.parent,
                        help="repository root, default: parent of scripts/")
    for name in ("b0", "s0", "m16"):
        parser.add_argument("--" + name, type=Path,
                            help=f"override data/raw/{name.upper()} beneath repository root")
    parser.add_argument("--events", type=Path, help="override configs/event_map.csv")
    parser.add_argument("--parser-dir", type=Path, default=script_dir,
                        help="directory containing phase_recovery.py (default: scripts/)")
    parser.add_argument("--out", type=Path, default=Path("analysis/recomputed"))
    args = parser.parse_args()
    args.repo_root = args.repo_root.resolve()
    args.b0 = args.b0 or args.repo_root / "data/raw/B0"
    args.s0 = args.s0 or args.repo_root / "data/raw/S0"
    args.m16 = args.m16 or args.repo_root / "data/raw/M16"
    args.events = args.events or args.repo_root / "configs/event_map.csv"
    sys.path.insert(0, str(args.parser_dir))
    import phase_recovery
    from phase_recovery import MARKS, records, recover

    rows = []
    audits = {}
    for name, folder in (("B0", args.b0), ("S0", args.s0), ("M16", args.m16)):
        row, audit = evaluate(name, folder, args.events, recover, records, MARKS, args.repo_root)
        rows.append(row)
        audits[name] = audit
    require(len({audit["ET_manifest_sha256"] for audit in audits.values()}) == 1,
            "candidates use different ET manifests")
    base_time = rows[0]["T_ready_ns"]
    base_energy = rows[0]["network_energy_J_per_update"]
    for row in rows:
        row["time_reduction_vs_B0_pct"] = 100 * (1 - row["T_ready_ns"] / base_time)
        row["throughput_gain_vs_B0_pct"] = 100 * (base_time / row["T_ready_ns"] - 1)
        row["network_energy_reduction_vs_B0_pct"] = 100 * (1 - row["network_energy_J_per_update"] / base_energy)

    phases = []
    for index in range(10):
        b, s, m = [audits[name]["durations_ns"][index] for name in ("B0", "S0", "M16")]
        phases.append({
            "phase": index + 1,
            "from_event": MARKS[index],
            "to_event": MARKS[index + 1],
            "B0_duration_ns": b,
            "S0_duration_ns": s,
            "M16_duration_ns": m,
            "B0_duration_ms": b / 1e6,
            "S0_duration_ms": s / 1e6,
            "M16_duration_ms": m / 1e6,
            "B0_minus_S0_ns": b - s,
            "B0_minus_M16_ns": b - m,
            "S0_minus_M16_ns": s - m,
            "S0_time_reduction_vs_B0_pct": 100 * (1 - s / b),
            "M16_time_reduction_vs_B0_pct": 100 * (1 - m / b),
            "M16_time_reduction_vs_S0_pct": 100 * (1 - m / s),
        })
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "summary.csv", rows)
    write_csv(args.out / "phases.csv", phases)
    validation = {
        "status": "PASS",
        "scope": "Reanalysis of existing complete native GA1 runs for B0, S0 and M16",
        "new_simulations_executed": 0,
        "event_map_file": display_path(args.events, args.repo_root),
        "event_map_sha256": sha256(args.events),
        "phase_recovery_sha256": sha256(Path(phase_recovery.__file__)),
        "hash_convention": "SHA256 of exact stored file bytes; gzip content is read without extraction",
        "same_frozen_ET_manifest": True,
        "all_candidates_complete": True,
        "all_phase_sums_match_ready": True,
        "delta_convention": "reference minus candidate; positive is time saved",
        "cases": audits,
    }
    (args.out / "validation_summary.json").write_text(json.dumps(validation, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASS", "candidates": [row["candidate"] for row in rows], "output": str(args.out)}))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, IndexError) as exc:
        sys.exit(json.dumps({"status": "FAIL", "reason": str(exc)}))
