"""Price the parent-versus-solo pilot CSV and summarize delegated costs."""

from decimal import Decimal

from price import price

MODELS = {
    "astra-6.3": "astra",
    "opus-5.5": "opus",
    "deepseek-standard": "direct",
    "deepseek-ultrafast": "ultra",
}
CLAUDE = {"opus-5.5"}
ARMS = {"parent", "child", "solo", "extra", "partial"}
CORE_ARMS = ("parent", "child", "solo")


def count(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and value.strip().isdecimal():
        return int(value)
    raise ValueError("Invalid token or request count")


def _amount(row, delta=0):
    write = count(row.get("cache_write") or 0)
    if row["model"] in CLAUDE:
        write -= delta
    return price(
        dict(
            row,
            model=MODELS[row["model"]],
            cache_write=write,
            cached=count(row["cached"]) + delta,
        )
    )["usd"]


def priced(rows):
    """Reuse the dated rate card, repricing only excess fresh input on the first solo response."""
    result = []
    seen = set()
    first = {}
    for raw in rows:
        if not isinstance(raw, dict):
            raise ValueError("Invalid usage row")
        r = raw.copy()
        for field in ("case", "arm", "model"):
            if not isinstance(r.get(field), str) or not r[field].strip():
                raise ValueError("Invalid " + field)
            r[field] = r[field].strip()
        case, arm, model = r["case"], r["arm"], r["model"]
        if arm not in ARMS or model not in MODELS:
            raise ValueError("Unknown arm or model")
        if r.get("phase") is not None and not isinstance(r["phase"], str):
            raise ValueError("Invalid phase")
        source = r.get("source")
        if type(source) not in (str, int) or not str(source).strip():
            raise ValueError("Missing source")
        text = str(source).strip()
        order = (0, int(text)) if text.isdecimal() else (1, text)
        # Mixed and attributed rows reference the same parent stream.
        stream = {"extra": "parent", "partial": "child"}.get(arm, arm)
        key = (case, stream, order)
        if key in seen:
            raise ValueError("Duplicate usage row")
        seen.add(key)
        for field in ("inputs", "output", "cached", "requests"):
            if count(r.get(field)) < int(field in ("inputs", "requests")):
                raise ValueError("Invalid " + field)
        if r.get("cache_write") in ("", None):
            if model in CLAUDE:
                raise ValueError("Missing cache creation count")
        elif count(r["cache_write"]) < 0:
            raise ValueError("Negative writes")
        if model in CLAUDE and arm == "solo":
            writes = count(r["cache_write"])
            single = count(r["requests"]) == 1
            if r.get("first_write") in (None, "") and single:
                r["first_write"] = str(writes)
            initial = count(r.get("first_write"))
            if not 0 <= initial <= writes or (single and initial != writes):
                raise ValueError("Invalid first write")
        r["usd"] = r["warm_usd"] = _amount(r)
        r["warm_read_delta"] = "0"
        result.append(r)
        if arm in ("parent", "solo"):
            pair = first.setdefault(case, {})
            if arm not in pair or order < pair[arm][0]:
                pair[arm] = (order, r)
    for pair in first.values():
        if len(pair) != 2:
            continue
        parent, solo = (pair[k][1] for k in ("parent", "solo"))
        if parent["model"] != solo["model"]:
            raise ValueError("Mismatched parent and solo models")
        if solo["model"] in CLAUDE:
            delta = count(solo["first_write"]) - count(parent["cache_write"])
        else:

            def fresh(r):
                return (
                    count(r["inputs"])
                    - count(r["cached"])
                    - count(r.get("cache_write") or 0)
                )

            delta = fresh(solo) - fresh(parent)
        solo["warm_read_delta"] = str(max(0, delta))
        solo["warm_usd"] = _amount(solo, max(0, delta))
    return result


def summarize(rows, incomplete=()):
    """Return JSON-ready per-case totals from raw or already priced rows."""
    priced_rows = priced(rows)
    if incomplete is None:
        incomplete = ()
    elif isinstance(incomplete, str):
        incomplete = (incomplete,)
    incomplete = set(incomplete)

    by_case = {}
    for row in priced_rows:
        if "incomplete" in row:
            if str(row["incomplete"]) not in ("0", "1"):
                raise ValueError("Invalid incomplete flag")
            if str(row["incomplete"]) == "1":
                incomplete.add(row["case"])
        by_case.setdefault(row["case"], []).append(row)

    result = {}
    for case in sorted(by_case):
        rows_for_case = by_case[case]
        totals = {arm: Decimal(0) for arm in ARMS}
        tokens = {arm: 0 for arm in ARMS}
        phases = {}
        present = set()
        for row in rows_for_case:
            arm = row["arm"]
            present.add(arm)
            amount = Decimal(row["usd"])
            totals[arm] += amount
            tokens[arm] += count(row["inputs"]) + count(row["output"])
            phase = row.get("phase")
            label = phase if isinstance(phase, str) and phase else arm
            phases[label] = phases.get(label, Decimal(0)) + amount

        delegated = totals["parent"] + totals["child"]
        broad = delegated + totals["extra"]
        result[case] = {
            "delegated_usd": float(delegated),
            "broad_usd": float(broad),
            "solo_usd": float(totals["solo"]),
            "warm_usd": float(
                sum(
                    Decimal(row["warm_usd"])
                    for row in rows_for_case
                    if row["arm"] == "solo"
                )
            ),
            "partial_usd": float(totals["partial"]),
            "complete": all(arm in present for arm in CORE_ARMS)
            and case not in incomplete
            and "partial" not in present,
            "delegated_tokens": tokens["parent"] + tokens["child"],
            "broad_tokens": tokens["parent"] + tokens["child"] + tokens["extra"],
            "solo_tokens": tokens["solo"],
            "phases": {key: float(value) for key, value in sorted(phases.items())},
        }
    return result
