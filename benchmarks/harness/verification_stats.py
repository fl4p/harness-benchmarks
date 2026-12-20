"""Stdlib summary and paired whole-task bootstrap statistics for verification rows."""

import math
import random
import statistics

_FIELDS = ("task", "sample", "failed", "decision", "usd", "seconds")


def _ratio(num, den):
    return num / den if den else None


def _index(rows):
    idx = {}
    for row in rows:
        if not isinstance(row, dict) or any(k not in row for k in _FIELDS):
            raise ValueError("row must be a dict with all required fields")
        task, sample = row["task"], row["sample"]
        if (
            not isinstance(task, str)
            or not task
            or not isinstance(sample, str)
            or not sample
        ):
            raise ValueError("task and sample must be non-empty strings")
        if type(row["failed"]) is not bool or row["decision"] not in (
            "flag",
            "clear",
            "unknown",
        ):
            raise ValueError("invalid failed or decision")
        for k in ("usd", "seconds"):
            v = row[k]
            if (
                type(v) is bool
                or not isinstance(v, (int, float))
                or not math.isfinite(v)
                or v < 0
            ):
                raise ValueError(k + " must be a finite number >= 0")
        key = (task, sample)
        if key in idx:
            raise ValueError("duplicate (task, sample): %r" % (key,))
        idx[key] = row
    return idx


def _stats(idx):
    c = dict.fromkeys(("tp", "fp", "tn", "fn", "unknown_bad", "unknown_good"), 0)
    for row in idx.values():
        d, failed = row["decision"], row["failed"]
        if d == "flag":
            c["tp" if failed else "fp"] += 1
        elif d == "clear":
            c["fn" if failed else "tn"] += 1
        else:
            c["unknown_bad" if failed else "unknown_good"] += 1
    bad, good = (
        c["tp"] + c["fn"] + c["unknown_bad"],
        c["fp"] + c["tn"] + c["unknown_good"],
    )
    n, flags = len(idx), c["tp"] + c["fp"]
    usd = sum(row["usd"] for row in idx.values())
    secs = [row["seconds"] for row in idx.values()]
    return {
        **c,
        "recall": _ratio(c["tp"], bad),
        "fpr": _ratio(c["fp"], good),
        "precision": _ratio(c["tp"], flags),
        "usd": usd,
        "coverage": _ratio(n - c["unknown_bad"] - c["unknown_good"], n),
        "usd_per_hit": _ratio(usd, c["tp"]),
        "median_s": statistics.median(secs) if secs else None,
    }


def summarize(rows):
    """Validate rows and return counts and derived metrics (None for zero denominators)."""
    return _stats(_index(rows))


def _ci(values):
    if not values:
        return None
    vals = sorted(values)

    def pct(p):
        pos = (len(vals) - 1) * p
        lo = int(math.floor(pos))
        hi = min(lo + 1, len(vals) - 1)
        return vals[lo] + (pos - lo) * (vals[hi] - vals[lo])

    return [pct(0.025), pct(0.975)]


def compare(a, b, seed=20261218, draws=10000):
    """Paired b-minus-a recall/fpr deltas with whole-task percentile bootstrap CIs."""
    if type(seed) is not int:
        raise ValueError("seed must be an int")
    if type(draws) is not int or draws < 1:
        raise ValueError("draws must be a positive int")
    ia, ib = _index(a), _index(b)
    if ia.keys() != ib.keys():
        raise ValueError("a and b must contain the same (task, sample) keys")
    for key in ia:
        if ia[key]["failed"] != ib[key]["failed"]:
            raise ValueError("truth mismatch for %r" % (key,))
    sa, sb = _stats(ia), _stats(ib)
    recall_delta = (
        None if None in (sa["recall"], sb["recall"]) else sb["recall"] - sa["recall"]
    )
    fpr_delta = None if None in (sa["fpr"], sb["fpr"]) else sb["fpr"] - sa["fpr"]
    tasks = sorted({key[0] for key in ia})
    if not tasks:
        return {
            "recall_delta": None,
            "recall_ci": None,
            "recall_undefined": draws,
            "fpr_delta": None,
            "fpr_ci": None,
            "fpr_undefined": draws,
        }
    cells = {}
    for key, ra in ia.items():
        rb, failed = ib[key], ra["failed"]
        cell = cells.setdefault(key[0], [0] * 8)
        base = 0 if failed else 2
        for offset, row in ((base, ra), (base + 4, rb)):
            cell[offset] += 1
            if row["decision"] == "flag":
                cell[offset + 1] += 1
    rng, n, rs, fs = random.Random(seed), len(tasks), [], []
    r_undef = f_undef = 0
    for _ in range(draws):
        s = [0] * 8
        for _ in range(n):
            for i, v in enumerate(cells[tasks[rng.randrange(n)]]):
                s[i] += v
        if s[0] and s[4]:
            rs.append(s[5] / s[4] - s[1] / s[0])
        else:
            r_undef += 1
        if s[2] and s[6]:
            fs.append(s[7] / s[6] - s[3] / s[2])
        else:
            f_undef += 1
    return {
        "recall_delta": recall_delta,
        "recall_ci": _ci(rs),
        "recall_undefined": r_undef,
        "fpr_delta": fpr_delta,
        "fpr_ci": _ci(fs),
        "fpr_undefined": f_undef,
    }
