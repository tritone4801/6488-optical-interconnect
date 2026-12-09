"""Recover GA1 semantic milestones from original native callbacks.

The MARKS, BUCKETS, recover, need and records definitions below are verbatim
extractions from the archived phase_score.py and audit_app.py.  See
parser_extraction.json for source hashes and per-symbol extraction hashes.
This module contains no archived comparison candidates or reference timings.
It requires only the Python standard library.
"""
import csv
import gzip
from collections import defaultdict

MARKS = ('start', 'W0', 'loss', 'J0', 'C1', 'W1', 'J1', 'C2', 'W2', 'Cend', 'T_ready')

BUCKETS = ('bucket0','bucket1','bucket2')

def need(condition, description):
    if not condition:
        raise ValueError(description)

def records(path):
    with path.open('rb') as raw:
        compressed=raw.read(2)==b'\x1f\x8b'
    opener=gzip.open if compressed else open
    with opener(path,'rt',encoding='utf-8') as stream:
        for line in stream:
            yield line.rstrip('\r\n').split('\t')

def recover(native, events, include_messages=False):
    with events.open(newline='', encoding='utf-8') as stream:
        identity = {int(r['node']):r for r in csv.DictReader(stream) if r['GA'] == '1'}
    need(set(identity) == set(range(64)), 'GA1 event-map node coverage')
    starts, ends, loss_ops = {}, {}, {}
    messages, by_signature, done = {}, {}, {}
    arrivals = defaultdict(list)
    for row in records(native):
        kind = row[0]
        if kind == 'SH_OP_START':
            node, op = int(row[1]), int(row[2])
            starts[node,op] = int(row[4])
            if row[5].split('.',1)[-1] == 'cross_entropy_finalize':
                need(node not in loss_ops, 'duplicate loss operation')
                loss_ops[node] = op
        elif kind == 'SH_OP_END':
            ends[int(row[1]),int(row[2])] = int(row[3])
        elif kind == 'SH_T1_NATIVE_MESSAGE':
            mid, src, dst, tag, rnd = map(int,row[1:6])
            sig = (src, dst, tag, rnd)
            need(mid not in messages and sig not in by_signature, 'duplicate application send')
            cls = 'CP' if row[10].startswith('CP.') else 'W' if row[6] == 'dp' else 'TP'
            bucket = row[10].split('.',1)[0] if cls == 'W' else None
            if cls == 'W':
                need(bucket in BUCKETS and int(row[8]) == int(identity[src][bucket]), 'bucket identity')
            by_signature[sig] = mid
            messages[mid] = (src, dst, cls, bucket, int(row[11]))
        elif kind == 'SH_MESSAGE_DONE':
            ns, src, dst, tag, size, rnd = map(int,row[1:7])
            mid = by_signature[src,dst,tag,rnd]
            need(mid not in done and messages[mid][4] == size, 'duplicate delivery or byte mismatch')
            done[mid] = ns
            if messages[mid][2] == 'W':
                arrivals[dst,messages[mid][3]].append(ns)
    need(len(messages) == len(done) == 49536, 'GA1 application coverage')
    need(sum(m[4] for m in messages.values()) == 89660719104, 'GA1 payload byte total')
    need(len(loss_ops) == 64, 'missing loss events')

    def last(column, times):
        return max(times[node,int(r[column])] for node,r in identity.items())

    def near_done(bucket):
        per_node = []
        for node in range(64):
            times = sorted(arrivals[node,bucket])
            need(len(times) == 120, f'{bucket}: node {node} lacks 120 distinct deliveries')
            per_node.append(times[111])
        return min(per_node)

    marks = [0, last('final_forward_attention_start',starts),
             max(ends[node, op] for node,op in loss_ops.items()),
             near_done('bucket0'), last('bucket0',ends), last('last_l1_dkv_add_end',ends),
             near_done('bucket1'), last('bucket1',ends), last('last_l0_dkv_add_end',ends),
             last('bucket2',ends)]
    return (marks, messages, done) if include_messages else marks
