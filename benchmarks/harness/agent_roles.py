"""Recount manually coded agent assignments. Optional replay of the local parent sample.

The CLI prints aggregate counts only. Local replay reconstructs the sampled call
identities from root sessions. Role labels are a manual annotation, not a model score.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import argparse
import csv
import json
import re

OWN_SESSION = "02bca609a402c02e309f"
START, END = "2026-09-01", "2026-12-16"
HARNESSES = ("Claude", "Codex", "Pi")
DATA = Path(__file__).resolve().parents[2] / "docs/harness-samples/agent-roles.csv"


@dataclass(frozen=True)
class Launch:
    harness: str
    key: str
    parent: str = field(repr=False)
    confirmed: str
    label: str = field(repr=False)
    assignment: str = field(repr=False)
    profile: str = field(repr=False)


def key(harness, call):
    return sha256(f"roles-v1/{harness}/{call}".encode()).hexdigest()[:20]


def root_files(home, harness):
    if harness == "Claude":
        return (home / ".claude/projects").glob("*/*.jsonl")
    if harness == "Pi":
        return (home / ".pi/agent/sessions").glob("*/*.jsonl")
    return (home / ".codex/sessions").glob("*/*/*/rollout-*.jsonl")


def codex_parent(header):
    p = header.get("payload", {})
    return (
        header.get("type") == "session_meta"
        and isinstance(p.get("source"), str)
        and not p.get("parent_thread_id")
        and not p.get("forked_from_id")
    )


def launches(harness, path, counts):
    pending = {}
    with path.open("rb") as src:
        for i, line in enumerate(src):
            if harness == "Codex":
                if (
                    i
                    and b'"spawn_agent"' not in line
                    and not (pending and b'"function_call_output"' in line)
                ):
                    continue
            elif harness == "Claude":
                if (
                    b'"Agent"' not in line
                    and b'"Task"' not in line
                    and not (pending and b'"tool_use_id"' in line)
                ):
                    continue
            elif b'"subagent"' not in line and not (
                pending and b'"toolCallId"' in line
            ):
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                counts["unparseable"] += 1
                if i == 0:
                    return
                continue
            if harness == "Codex" and i == 0:
                if not codex_parent(entry):
                    return
                continue
            ts = entry.get("timestamp")
            if (
                not isinstance(ts, str)
                or not START <= ts[:10] < END
                or entry.get("isSidechain")
            ):
                continue
            mode = None
            if harness == "Codex":
                if entry.get("type") != "response_item":
                    continue
                p = entry.get("payload", {})
                cid = p.get("call_id")
                if p.get("type") == "function_call" and p.get("name") == "spawn_agent":
                    try:
                        a = json.loads(p["arguments"])
                    except ValueError:
                        counts["bad_args"] += 1
                        continue
                    pending[cid] = (
                        a.get("task_name"),
                        a.get("message") or a.get("task"),
                        "",
                    )
                    counts["dispatches"] += 1
                    continue
                if p.get("type") != "function_call_output" or cid not in pending:
                    continue
                try:
                    result = json.loads(p.get("output", ""))
                except (TypeError, ValueError):
                    result = None
                name = pending[cid][0]
                if (
                    name
                    and isinstance(result, dict)
                    and result.get("task_name", "").endswith("/" + name)
                ):
                    mode = "accepted"
            else:
                m = entry.get("message", {})
                if not isinstance(m, dict):
                    continue
                blocks = m.get("content", [])
                if not isinstance(blocks, list):
                    continue
                if m.get("role") == "assistant":
                    for p in blocks:
                        if not isinstance(p, dict):
                            continue
                        if (
                            harness == "Claude"
                            and p.get("type") == "tool_use"
                            and p.get("name") in ("Agent", "Task")
                        ):
                            a = p.get("input") or {}
                            fields = (
                                a.get("description"),
                                a.get("prompt"),
                                a.get("subagent_type", ""),
                            )
                        elif (
                            harness == "Pi"
                            and p.get("type") == "toolCall"
                            and p.get("name") == "subagent"
                        ):
                            a = p.get("arguments") or {}
                            if (
                                a.get("action")
                                or not a.get("agent")
                                or not a.get("task")
                                or a.get("workflow")
                            ):
                                counts["outside_direct_scope"] += 1
                                continue
                            fields = ("", a["task"], a["agent"])
                        else:
                            continue
                        pending[p["id"]] = fields
                        counts["dispatches"] += 1
                    continue
                if harness == "Claude":
                    if m.get("role") != "user":
                        continue
                    matched = [
                        p
                        for p in blocks
                        if isinstance(p, dict)
                        and p.get("type") == "tool_result"
                        and p.get("tool_use_id") in pending
                    ]
                    if not matched:
                        continue
                    if len(matched) != 1:
                        counts["ambiguous"] += 1
                        continue
                    block = matched[0]
                    cid = block["tool_use_id"]
                    data = entry.get("toolUseResult")
                    if (
                        not block.get("is_error")
                        and isinstance(data, dict)
                        and data.get("agentId")
                    ):
                        if data.get("status") in ("async_launched", "completed"):
                            mode = data["status"]
                else:
                    cid = m.get("toolCallId")
                    if m.get("role") != "toolResult" or cid not in pending:
                        continue
                    data = m.get("details") or {}
                    if (
                        m.get("isError") is False
                        and data.get("mode") == "single"
                        and data.get("runId")
                    ):
                        mode = "async" if data.get("asyncId") else "single"
            label, assignment, profile = pending.pop(cid)
            if (
                not mode
                or not isinstance(assignment, str)
                or not assignment.strip()
                or not cid
            ):
                counts["unconfirmed"] += 1
                continue
            yield Launch(
                harness,
                key(harness, cid),
                str(path),
                mode,
                label or "",
                assignment,
                profile or "",
            )
    counts["unmatched"] += len(pending)


def selection(home, harness):
    """Select one direct launch per parent by hash. Keep the extra Codex cases too."""
    counts = Counter()
    unique = {}
    for path in sorted(root_files(home, harness)):
        for event in launches(harness, path, counts):
            if event.key in unique:
                if unique[event.key].assignment != event.assignment:
                    raise ValueError("Conflicting launch ID")
                counts["duplicates"] += 1
            else:
                unique[event.key] = event
    grouped = defaultdict(list)
    for event in unique.values():
        if harness == "Codex":
            # Use header IDs, independent of workstation paths, to omit this conversation.
            with Path(event.parent).open("rb") as src:
                sid = json.loads(next(src))["payload"]["id"]
            if key("parent", sid) == OWN_SESSION:
                counts["own_session"] += 1
                continue
        grouped[event.parent].append(event)
    selected = {}
    for events in grouped.values():
        for i, event in enumerate(sorted(events, key=lambda e: e.key)):
            if i == 0 or harness == "Codex":
                selected[event.key] = "extra" if i else "primary"
                if i == 0:
                    if re.search(r"review|audit|verifier", event.profile, re.I):
                        counts["named_review_profile"] += 1
                    if harness == "Claude" and event.profile in ("", "general-purpose"):
                        counts["generic_profile"] += 1
                    if event.label and "review" in event.label.lower():
                        counts["review_in_label"] += 1
    counts.update(confirmed=len(unique), parents=len(grouped))
    return counts, selected


ROLES = (
    "review",
    "implementation",
    "verification",
    "investigation",
    "research",
    "planning",
    "unclear",
    "probe",
)


def recount(records):
    tables = {h: Counter() for h in (*HARNESSES, "Codex expanded")}
    basis = {h: {} for h in HARNESSES}
    for row in records:
        h, k, scope, role = (
            row[name] for name in ("harness", "launch_key", "sample", "role")
        )
        if (
            h not in HARNESSES
            or len(k) != 20
            or any(c not in "0123456789abcdef" for c in k)
            or k in basis[h]
            or role not in ROLES
            or scope not in ("primary", "extra")
            or (scope == "extra" and h != "Codex")
        ):
            raise ValueError("Invalid or duplicate coded launch")
        basis[h][k] = scope
        if scope == "primary":
            tables[h][role] += 1
        if h == "Codex":
            tables["Codex expanded"][role] += 1
    if not all(tables.values()):
        raise ValueError("Missing harness")
    return tables, basis


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-local",
        action="store_true",
        help="Re-scan local parent transcripts and compare selected launch IDs",
    )
    args = parser.parse_args()
    with DATA.open() as f:
        tables, basis = recount(csv.DictReader(f))
    if args.check_local:
        for h in HARNESSES:
            counts, selected = selection(Path.home(), h)
            print(h, dict(counts), flush=True)
            if (
                selected != basis[h]
                or counts["unparseable"]
                or counts["ambiguous"]
                or counts["bad_args"]
            ):
                raise ValueError(
                    "Local cohort differs or has unreadable candidate records"
                )
    print("sample", "non_probe", *ROLES, sep="\t")
    for title, counts in tables.items():
        print(
            title,
            sum(counts.values()) - counts["probe"],
            *(counts[k] for k in ROLES),
            sep="\t",
        )


if __name__ == "__main__":
    main()
