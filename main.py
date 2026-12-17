"""Fastest multi-source shortest paths for up to 32 road maps.

Strategy (measured against a plain heapq Dijkstra, see README):
  * Parse every integer with the C JSON scanner (``_json.make_scanner``)
    after turning the space/LF separators into commas, instead of
    splitting into ~10^5 byte tokens and calling int() on each.
    Falls back to ``map(int, data.split())`` if the scanner is absent.
  * Adjacency as a list of (node, weight) tuple lists, built with one
    zip over strided slices of the flat integer list.
  * Dense maps (more than 2*n*n roads, i.e. mostly parallel roads)
    keep only the shortest road per ordered pair via a min matrix.
  * Dijkstra from all hubs at once over a binary heap of packed
    integers (distance << 13 | node, nodes < 8192) using the C
    ``_heapq`` push/pop, skipping stale entries, stopping as soon as
    every node is settled, and accumulating count/sum while settling.
  * Small integer weights (max <= 32 on a non-sparse map) use Dial's
    circular bucket queue instead of the heap: bucket appends beat
    heap sifts when most roads are short (zero-length maps especially).
"""

import os
from _heapq import heappop, heappush

INF = 1 << 62
_SEP_TO_COMMA = bytes.maketrans(b" \n", b",,")


class _ScannerContext:
    object_hook = None
    parse_int = int
    parse_float = float
    parse_constant = None
    strict = True
    object_pairs_hook = None
    memo = {}


try:
    from _json import make_scanner

    _scan = make_scanner(_ScannerContext())
except Exception:  # pragma: no cover - scanner is stdlib C, always there
    _scan = None


def _parse(data):
    """All integers of the input as one flat list, parsed in C."""
    if _scan is not None:
        try:
            # Input layout is exact: single space/LF separators and a
            # final LF, so replacing separators with commas and wrapping
            # in brackets yields a JSON array of the same integers.
            return _scan((b"[" + data[:-1].translate(_SEP_TO_COMMA) + b"]").decode("ascii"), 0)[0]
        except Exception:
            pass
    return list(map(int, data.split()))


def _heap_dijkstra(adj, n, hubs):
    dist = [INF] * n
    heap = sorted(hubs)
    for h in hubs:
        dist[h] = 0
    push = heappush
    pop = heappop
    count = 0
    total = 0
    while heap:
        x = pop(heap)
        u = x & 8191
        d = x >> 13
        if d != dist[u]:
            continue
        count += 1
        total += d
        if count == n:
            break
        for v, w in adj[u]:
            nd = d + w
            if nd < dist[v]:
                dist[v] = nd
                push(heap, (nd << 13) | v)
    return count, total


def _dial_dijkstra(adj, n, hubs, max_w):
    dist = [INF] * n
    size = max_w + 1
    buckets = [[] for _ in range(size)]
    for h in hubs:
        dist[h] = 0
        buckets[0].append(h)
    count = 0
    total = 0
    d = 0
    idx = 0
    empty = 0
    while count < n and empty < size:
        bucket = buckets[idx]
        if not bucket:
            d += 1
            idx += 1
            if idx == size:
                idx = 0
            empty += 1
            continue
        empty = 0
        while bucket:
            u = bucket.pop()
            if dist[u] != d:
                continue
            count += 1
            total += d
            for v, w in adj[u]:
                nd = d + w
                if nd < dist[v]:
                    dist[v] = nd
                    j = idx + w
                    if j >= size:
                        j -= size
                    buckets[j].append(v)
        d += 1
        idx += 1
        if idx == size:
            idx = 0
    return count, total


def solve(data):
    a = _parse(data)
    p = 1
    out = []
    for _ in range(a[0]):
        n = a[p]
        m = a[p + 1]
        s = a[p + 2]
        p += 3
        hubs = a[p:p + s]
        p += s
        end = p + 3 * m
        us = a[p:end:3]
        vs = a[p + 1:end:3]
        ws = a[p + 2:end:3]
        p = end
        max_w = max(ws) if m >= 2 * n and ws else 99
        if m > 2 * n * n:
            # Mostly parallel roads: keep only the shortest per pair.
            rows = [[INF] * n for _ in range(n)]
            for u, v, w in zip(us, vs, ws):
                row = rows[u]
                if w < row[v]:
                    row[v] = w
            for i, row in enumerate(rows):
                row[i] = INF
            adj = [[(v, w) for v, w in enumerate(row) if w < INF] for row in rows]
        else:
            adj = [[] for _ in range(n)]
            for u, v, w in zip(us, vs, ws):
                adj[u].append((v, w))
        if max_w <= 32:
            count, total = _dial_dijkstra(adj, n, hubs, max_w)
        else:
            count, total = _heap_dijkstra(adj, n, hubs)
        out.append(f"{count} {total}")
    return "\n".join(out) + "\n"


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    name = next(f for f in os.listdir(in_dir) if f.endswith(".in"))
    with open(os.path.join(in_dir, name), "rb") as fh:
        data = fh.read()
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, name[:-3] + ".out"), "wb") as fh:
        fh.write(solve(data).encode())


if __name__ == "__main__":
    main()
