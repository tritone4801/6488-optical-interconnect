#!/usr/bin/env python3
"""Prepare or execute one archived B0, S0, or M16 complete GA1 update."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
CASES = ('B0', 'S0', 'M16')

def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))

def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()

def require_hash(path, expected):
    if sha256(path) != expected:
        raise ValueError('SHA-256 mismatch: ' + str(path))

def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def prepare(case, output):
    config = ROOT / 'configs/cases' / case
    original = read_json(config / 'input_manifest.json')
    binary = ROOT / 'bin' / case
    require_hash(binary, original['binary_sha256'])
    original_workload = ROOT / 'inputs/W1'
    require_hash(original_workload / 'input_manifest.json',
                 original.get('ET_manifest_sha256', original.get('input_manifest_sha256')))
    workload_manifest = read_json(original_workload / 'input_manifest.json')
    for rank, expected in workload_manifest['ET_sha256'].items():
        require_hash(original_workload / 'inputs' / ('workload.' + rank + '.et'), expected)
    require_hash(original_workload / 'inputs/groups.json', workload_manifest['groups_sha256'])
    if 'readiness_graph_sha256' in original:
        require_hash(original_workload / 'readiness.txt', original['readiness_graph_sha256'])
    initial_map = ROOT / 'configs/maps' / ({'B0': 'B0', 'S0': 'S0', 'M16': 'G_C'}[case] + '.txt')
    if 'binding_sha256' in original:
        require_hash(initial_map, original['binding_sha256'])
    if 'profile_sha256' in original:
        require_hash(config / 'profile.json', original['profile_sha256'])
    if case == 'M16':
        require_hash(ROOT / 'configs/maps/M16.txt', original['active_target_sha256'])
    if output.exists() and any(output.iterdir()):
        raise ValueError('Choose a new empty output directory to preserve existing runs')
    output.mkdir(parents=True, exist_ok=True)
    for name in ('profile', 'system', 'network', 'transport', 'memory'):
        shutil.copyfile(config / (name + '.json'), output / (name + '.json'))
    workload = output / 'inputs/W1'
    shutil.copytree(original_workload, workload)
    saved = original.get('effective_environment', original.get('environment', {}))
    environment = {key: str(value) for key, value in saved.items()
                   if key.startswith('SH_') or key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS')}
    paths = {
        'SH_T1_TRANSPORT_CONFIG': output / 'transport.json',
        'SH_T1_PHYSICAL_PROFILE': output / 'profile.json',
        'SH_CP_SHADOW_GEOMETRY': ROOT / 'configs/shadow_geometry.txt',
        'SH_CP_READINESS_GRAPH': workload / 'readiness.txt',
        'SH_CP_STATIC_DUAL_FIXTURE_MAP': initial_map,
        'SH_MT_G_W_MAP': ROOT / 'configs/maps/M16.txt',
        'SH_MT_G_CW_MAP': ROOT / 'configs/maps/G_CW.txt',
        'SH_MT_EVENT_MAP': ROOT / 'configs/event_map.csv',
    }
    for key, value in environment.items():
        if key in paths:
            environment[key] = str(paths[key])
        elif key.endswith('_OUTPUT') or key in ('SH_T1_TRANSPORT_SUMMARY', 'SH_T1_TELEMETRY_SUMMARY', 'SH_MT_CONTROL_SUMMARY'):
            environment[key] = str(output / Path(value).name)
        elif value.startswith('/'):
            raise ValueError('Unresolved archived path in ' + key)
    command = [str(binary), '--workload-configuration=' + str(workload / 'inputs/workload'),
               '--comm-group-configuration=' + str(workload / 'inputs/groups.json'),
               '--system-configuration=' + str(output / 'system.json'),
               '--network-configuration=' + str(output / 'network.json'),
               '--remote-memory-configuration=' + str(output / 'memory.json'),
               '--num-queues-per-dim=4']
    manifest = {'case': case, 'archived_case': original.get('case_id', original.get('case')),
                'binary_sha256': sha256(binary), 'archived_input_manifest_sha256': sha256(config / 'input_manifest.json'),
                'workload_manifest_sha256': sha256(workload / 'input_manifest.json'),
                'argv': command, 'environment': environment, 'measurement': 'one complete GA1 optimizer update',
                'tokens_per_update': 32768, 'expected_application_bytes': 89660719104}
    write_json(output / 'prepared_run.json', manifest)
    return manifest

def execute(manifest, output):
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'amd64'):
        raise ValueError('The archived executables require Linux x86-64')
    binary = Path(manifest['argv'][0])
    binary.chmod(binary.stat().st_mode | 0o111)
    environment = {key: value for key, value in os.environ.items() if not key.startswith('SH_')}
    environment.update(manifest['environment'])
    start = time.monotonic()
    with (output / 'stdout.log').open('wb') as stdout, (output / 'stderr.log').open('wb') as stderr:
        process = subprocess.run(manifest['argv'], cwd=output, env=environment, stdout=stdout, stderr=stderr)
    summary_path = output / 'transport_summary.json'
    summary = read_json(summary_path) if summary_path.is_file() else {}
    finished = {}
    trace = output / 'native_trace.tsv'
    if trace.is_file():
        with trace.open(encoding='utf-8') as stream:
            for line in stream:
                if line.startswith('SH_RANK_FINISH\t'):
                    fields = line.rstrip().split('\t')
                    finished[int(fields[1])] = int(fields[2])
    protocol_path = output / 'native_protocol_audit.json'
    protocol = read_json(protocol_path) if protocol_path.is_file() else {}
    update = max(finished.values()) if finished else None
    ticks = summary.get('final_tick')
    drain = (ticks + 959) // 960 if isinstance(ticks, int) else None
    all_open = protocol.get('all_open_final_ns', 0)
    passed = (process.returncode == 0 and set(finished) == set(range(64))
              and summary.get('clock_ticks_per_ns') == 960
              and summary.get('application_bytes') == summary.get('application_delivered') == 89660719104
              and summary.get('actual_credit_buffers_drained') is True
              and summary.get('leases_created', 0) > 0
              and summary.get('leases_created') == summary.get('leases_retired'))
    if manifest['case'] == 'M16':
        passed = (passed and protocol.get('status') == 'PASS' and protocol.get('committed_actions') == 2
                  and protocol.get('skipped_actions') == 0 and protocol.get('final_state') == 'G_C'
                  and protocol.get('all_64_nodes_open') is True
                  and protocol.get('control_frames_sent') == protocol.get('control_frames_accepted') == 1008
                  and protocol.get('control_frames_rejected') == 0)
    ready = max(update, drain, all_open) if passed and drain is not None else None
    receipt = {'status': 'PASS_COMPLETE_UPDATE' if passed and ready is not None else 'FAIL_COMPLETE_UPDATE',
               'case': manifest['case'], 'return_code': process.returncode, 'wall_seconds': time.monotonic() - start,
               'finished_ranks': len(finished), 'T_update_ns': update, 'T_ready_ns': ready,
               'application_bytes': summary.get('application_bytes'),
               'application_delivered': summary.get('application_delivered'),
               'binary_sha256': manifest['binary_sha256'], 'hardware_validated': False}
    write_json(output / 'run_receipt.json', receipt)
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    if receipt['status'] != 'PASS_COMPLETE_UPDATE':
        raise RuntimeError('Native update failed; inspect the retained receipt and logs')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', required=True, choices=CASES)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--run', action='store_true', help='Execute a complete update after preparing its isolated inputs')
    args = parser.parse_args()
    output = args.out.expanduser().resolve()
    manifest = prepare(args.case, output)
    if args.run:
        execute(manifest, output)
    else:
        print(json.dumps({'status': 'PREPARED', 'case': args.case, 'manifest': str(output / 'prepared_run.json'),
                          'command': manifest['argv']}, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
