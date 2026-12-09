#!/usr/bin/env python3
"""Verify selected archives, native executables, workload files, and source receipts."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1048576), b''):
            digest.update(chunk)
    return digest.hexdigest()

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def check(path, expected):
    if sha(path) != expected:
        raise ValueError('SHA-256 mismatch: ' + str(path))

def main():
    manifest = read(ROOT / 'data/provenance/raw_file_manifest.json')
    counts = {}
    for item in manifest:
        path = ROOT / item['stored_path']
        check(path, item['stored_sha256'])
        if path.stat().st_size != item['stored_size_bytes']:
            raise ValueError('Stored size mismatch: ' + str(path))
        digest = hashlib.sha256()
        size = 0
        opener = gzip.open if item['compression'] == 'gzip' else open
        with opener(path, 'rb') as stream:
            for chunk in iter(lambda: stream.read(1048576), b''):
                digest.update(chunk)
                size += len(chunk)
        if digest.hexdigest() != item['uncompressed_sha256'] or size != item['uncompressed_size_bytes']:
            raise ValueError('Uncompressed content mismatch: ' + str(path))
        counts[item['case']] = counts.get(item['case'], 0) + 1
    if set(counts) != {'B0', 'S0', 'M16'}:
        raise ValueError('Unexpected candidate set')
    for case in ('B0', 'S0', 'M16'):
        archived = read(ROOT / 'configs/cases' / case / 'input_manifest.json')
        check(ROOT / 'bin' / case, archived['binary_sha256'])
        source = ROOT / 'implementation/native' / case
        source_manifest = ROOT / 'implementation/build' / case / 'f32_source_manifest.json'
        check(source_manifest, archived.get('source_manifest_sha256', archived.get('native_source_manifest_sha256')))
        receipt = read(source_manifest)
        for category in ('overlay_inputs', 'multitemplate_inputs'):
            for name, expected in receipt.get(category, {}).items():
                check(source / name, expected)
        for name, expected in receipt.get('generated', {}).items():
            check(ROOT / 'implementation/native/B0/generated' / name, expected)
        check(ROOT / 'inputs/W1/input_manifest.json', archived.get('ET_manifest_sha256', archived.get('input_manifest_sha256')))
    workload = ROOT / 'inputs/W1'
    wm = read(workload / 'input_manifest.json')
    for rank, expected in wm['ET_sha256'].items():
        check(workload / 'inputs' / ('workload.' + rank + '.et'), expected)
    check(workload / 'inputs/groups.json', wm['groups_sha256'])
    print(json.dumps({'status': 'PASS', 'raw_files': len(manifest), 'by_case': counts,
                      'source_manifests': 3, 'native_binaries': 3,
                      'workload_rank_files': len(wm['ET_sha256']),
                      'full_update_rerun': False}, indent=2))

if __name__ == '__main__':
    main()
