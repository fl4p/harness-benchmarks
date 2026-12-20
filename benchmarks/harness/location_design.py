"""Reproducible treatment order and prompt additions for source search."""

import random

from boundary_report import require

SEED = 191219
ARMS = ("stock", "paths", "lines")
EFFORTS = ("high", "low")


def schedule(tasks):
    """A randomized balanced Latin square with pairs of reversed orders."""
    ids = sorted(tasks)
    require(
        len(ids) == len(set(ids)) == 52 and all("__" in t for t in ids),
        "missing or repeated issues",
    )
    rng = random.Random(SEED)
    conditions = [(a, e) for a in ARMS for e in EFFORTS]
    n = len(conditions)
    rounds = [[] for _ in range(n)]
    # Most blocks come from one repository. Pack remainders into the last blocks.
    blocks, odd = [], []
    for repo in sorted({i.split("__")[0] for i in ids}):
        bucket = [i for i in ids if i.startswith(repo + "__")]
        rng.shuffle(bucket)
        while len(bucket) >= n:
            blocks.append(bucket[:n])
            bucket = bucket[n:]
        odd.extend(bucket)
    rng.shuffle(odd)
    blocks.extend(odd[i : i + n] for i in range(0, len(odd), n))
    for block in blocks:
        # Offsets three apart give the reverse sequence. Keep those pairs
        # together when assigning the final block of four.
        half = list(range(3))
        rng.shuffle(half)
        offsets = [j for i in half for j in (i, i + 3)][: len(block)]
        rng.shuffle(offsets)
        rng.shuffle(conditions)
        for sweep, step in zip(rounds, (0, 1, 5, 2, 4, 3)):
            sweep.extend(
                [
                    [t, *conditions[(step + offset) % n]]
                    for t, offset in zip(block, offsets)
                ]
            )
    result = []
    for sweep in rounds:
        recent = {t for t, _, _ in result[-8:]}
        # Keep a gap even at a sweep boundary.
        first = rng.sample([row for row in sweep if row[0] not in recent], 8)
        rest = [row for row in sweep if row not in first]
        rng.shuffle(rest)
        result.extend(first + rest)
    return result


def prompt_hashes(brief, hits, render, sha):
    out = {}
    for arm in ARMS:
        add = render(hits, arm)
        out[arm] = sha(brief + ("\n" + add if add else ""))
    return out
