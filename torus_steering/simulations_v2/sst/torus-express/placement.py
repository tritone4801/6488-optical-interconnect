"""v2: rank placements that create far traffic on the torus (node id = x + kx*(y + ky*z)).
Halo-type placements (used with Halo3D, pex=pey=pez=k): a per-dimension map p(l) from logical to
physical coordinate, so a rank's halo neighbours sit far away on the ring.
  tornado     p(l) = (k/2-1)*l mod k   -> every neighbour exactly k/2-1 hops away (3 on an 8-ring), both directions
  interleave  p(l) = l//2 + (l%2)*k/2   -> neighbours mostly k/2 or k/2-1 hops away (two jobs interleaved)
Pair placements (used with BiPingPong, which pairs rank i with rank i+N/2): rank i+N/2 sits at dest(node of rank i).
  opposite    dest = node + k/2 in every dimension (the far side of every ring)
  bitcomp     dest = complement of the node id bits, i.e. coordinate k-1-c in every dimension
  pairadj     dest = x xor 1 (1 hop; a check of the pairing rule only)
"""
from math import gcd

def nids(pattern, shape):
    k = [int(v) for v in shape.split("x")]
    N = k[0] * k[1] * k[2]
    nid = lambda c: c[0] + k[0] * (c[1] + k[1] * c[2])
    crd = lambda i: (i % k[0], (i // k[0]) % k[1], i // (k[0] * k[1]))
    if pattern in ("tornado", "interleave"):
        def p(l, kk):
            if pattern == "tornado":
                s = kk // 2 - 1
                assert gcd(s, kk) == 1, "tornado needs k/2-1 coprime with k (k=8 works)"
                return (s * l) % kk
            return l // 2 + (l % 2) * (kk // 2)
        out = [nid(tuple(p(c, kk) for c, kk in zip(crd(r), k))) for r in range(N)]
    else:
        dest = {"opposite": lambda c: tuple((ci + kk // 2) % kk for ci, kk in zip(c, k)),
                "bitcomp": lambda c: tuple(kk - 1 - ci for ci, kk in zip(c, k)),
                "pairadj": lambda c: (c[0] ^ 1, c[1], c[2])}[pattern]
        reps = sorted(a for a in range(N) if a < nid(dest(crd(a))))
        out = reps + [nid(dest(crd(a))) for a in reps]
    assert sorted(out) == list(range(N)), pattern
    return out
