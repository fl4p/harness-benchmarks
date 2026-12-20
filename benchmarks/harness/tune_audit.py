"""Rebuild trace counts, check settings on wire and replay independent grading."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import os
from pathlib import Path
import subprocess
import tune
import run
import paired
from paired_export import check
from paired_stats import write_csv
from price import price


def check_tools(timings, history, timeout=False):
    """Match each invocation to a launch or a verified pre-launch timeout rejection."""
    events = [
        e["event"] for e in timings if e["event"] in ("tool", "sandbox", "endtool")
    ]
    if timeout and events[-2:] == ["tool", "sandbox"]:
        # The worker was killed during a launched command. Its call never reached a
        # later request, so the recorded history cannot contain it.
        events = events[:-2]
    if events == ["tool", "sandbox", "endtool"] * events.count("tool"):
        return 0
    calls = [
        x
        for x in history
        if x.get("type") == "function_call" and x.get("name") == "bash"
    ]
    results = {
        x["call_id"]: x["output"]
        for x in history
        if x.get("type") == "function_call_output"
    }
    check(len(calls) == events.count("tool"), "missing Bash calls")
    expected = []
    rejected = 0
    for call in calls:
        args = json.loads(call["arguments"])
        timeout = int(
            float(args.get("timeout_s") if args.get("timeout_s") is not None else 120)
        )
        expected.append("tool")
        if not 1 <= timeout <= 86400:
            check(
                results[call["call_id"]]
                == f"bash: timeout_s must be between 1 and 86400 seconds, got {timeout}; the command was not run",
                "unexpected rejection",
            )
            rejected += 1
        else:
            expected.append("sandbox")
        expected.append("endtool")
    check(events == expected, "unverified sandbox launch")
    return rejected


def malformed_calls(history):
    """Chat Completions can reject a truncated argument before entering tool_bash."""
    outputs = {
        x["tool_call_id"]: x["content"] for x in history if x.get("role") == "tool"
    }
    count = 0
    for msg in history:
        for call in msg.get("tool_calls") or []:
            if call["function"]["name"] != "bash":
                continue
            try:
                json.loads(call["function"]["arguments"])
            except json.JSONDecodeError as exc:
                check(
                    outputs[call["id"]]
                    == f"bash: arguments are not valid JSON ({exc})",
                    "unverified malformed tool rejection",
                )
                count += 1
    return count


def response_times(timings, responses):
    """Split completed calls from failed requests and the gap before each retry."""
    starts = [e["t"] for e in timings if e["event"] == "send"]
    ends = [e["t"] for e in timings if e["event"] == "done"]
    first = [e["t"] for e in timings if e["event"] == "first"]
    success_s = first_s = failed_s = retry_s = 0.0
    for i, (end, response) in enumerate(zip(ends, responses, strict=True)):
        start = starts[i]
        check(start <= end, "reversed timing")
        if response["ok"]:
            (token,) = [t for t in first if start <= t <= end]
            success_s += end - start
            first_s += token - start
        else:
            check(starts[i + 1] >= end, "overlapping retries")
            failed_s += end - start
            retry_s += starts[i + 1] - end
    return dict(
        successful_model_s=round(success_s, 3),
        successful_first_s=round(first_s, 3),
        failed_model_s=round(failed_s, 3),
        retry_gap_s=round(retry_s, 3),
    )


def inspect_trace(root, m, j, cfg, task_prompt, *, timeout=False, models=None):
    """Verify FreeHand metering, including a request in flight at a hard timeout."""
    d = root / f"trial-{j['order']:03d}"
    r = run.read(d / "record.json")
    check(all(r[k] == v for k, v in j.items()), "identity")
    fh = d / "fh"
    (trace,) = (fh / "trace").iterdir()
    model = (tune.MODELS if models is None else models)[j["model"]]
    rc, wall = run.read(d / "result")
    check(round(wall, 3) == r["wall_s"], "wall time mismatch")
    if timeout:
        check(rc == r["rc"] == 124 and wall >= m["timeout"], "timeout mismatch")
    else:
        log = list(run.lines(d / "log"))[-1]
        check(
            rc == 0 and log["status"] == "done" and log["model"] == model, "unfinished"
        )
    check(
        run.read(fh / "sessions" / trace.name / "config.json")["status_line"]
        == cfg["status_line"],
        "status config",
    )
    blobs = {x["h"]: x["v"] for x in run.lines(trace / "blobs.jsonl")}
    events = list(run.lines(trace / "requests.jsonl"))
    requests = [x for x in events if x["kind"] == "request"]
    responses = [x for x in events if x["kind"] == "response"]
    timings = list(run.lines(fh / "timing"))

    def times(k):
        return [e["t"] for e in timings if e["event"] == k]

    # A timeout interrupts either a pending model request or a running tool, never both.
    pending_request = len(requests) - len(responses)
    pending_tool = len(times("tool")) - len(times("endtool"))
    check(
        len(requests) == len(times("send")) > 0
        and len(responses) == len(times("done"))
        and (
            (pending_request, pending_tool) == (0, 0)
            if not timeout
            else (pending_request, pending_tool) in ((1, 0), (0, 1))
        ),
        "incomplete log",
    )
    # Bound the metering by the run itself, so edited timings cannot inflate or hide time.
    stamps = [e["t"] for e in timings]
    check(
        stamps == sorted(stamps) and stamps and stamps[-1] - stamps[0] <= wall + 1,
        "timing order",
    )
    # The worker's own log must agree with the meter on every tool start and end.
    worker = [e["type"] for e in run.lines(d / "log") if e.get("type") in ("tool_start", "tool_end")]
    check(
        worker.count("tool_start") == len(times("tool"))
        and worker.count("tool_end") == len(times("endtool"))
        and (not pending_tool or worker[-1] == "tool_start"),
        "tool events disagree with the worker log",
    )
    # Verify wire bodies even for HTTP rejections. Never infer usage for missing successful responses.
    verified = subprocess.run(
        ["freehand", "trace", trace.name, "--verify"],
        env={**os.environ, "FREEHAND_HOME": str(fh)},
        capture_output=True,
        check=True,
        text=True,
    )
    check(f"{len(requests)} of {len(requests)}" in verified.stdout, "trace rebuild")
    if j["model"] not in tune.RESPONSES:
        check(
            (fh / "annotations").read_text().splitlines()
            == [m["project"]] * len(requests),
            "annotation",
        )
    history = []
    usage = []
    retry = 0
    server_errors = 0
    stream_errors = 0
    for i, q in enumerate(requests):
        check(q["keep"] == len(history), "prefix")
        history.extend(blobs[k] for k in q["add"])
        frame = blobs[q["frame"]]
        check(frame["model"] == model, "wire model")
        if "deadlines" in m:
            check(
                frame.get("thinking") == {"type": "enabled"}
                and frame.get("reasoning_effort") == j["effort"],
                "DeepSeek thinking mode",
            )
        if model == run.GLM:
            check(
                frame.get("thinking") == {"type": "enabled"}
                and frame.get("reasoning_effort") == cfg["effort"],
                "expected native GLM thinking",
            )
        else:
            effort = (
                frame["reasoning"]["effort"]
                if j["model"] in tune.RESPONSES
                else frame["reasoning_effort"]
            )
            check(effort == cfg["effort"], "wire effort")
        if model == run.ASTRA:
            check(
                history[0]["role"] == "developer" and "instructions" not in frame,
                "adapter",
            )
        if model == run.LUNA:
            check(
                frame.get("instructions") and history[0]["role"] == "user",
                "Luna adapter",
            )
        user = history[0 if model == run.LUNA else 1]
        content = user["content"]
        prompt = content if isinstance(content, str) else content[0]["text"]
        check(
            user["role"] == "user" and cfg["text"] in prompt and task_prompt in prompt,
            "user profile",
        )
        for key, text in tune.NOTES.items():
            check((text in prompt) == (key in j["variant"].split("+")), "extra note")
        status = sum("[harness] turn " in str(item.get("content")) for item in history)
        check(status == (len(usage) if cfg["status_line"] else 0), "wire status")
        if timeout and i == len(responses):
            continue
        a = responses[i]
        check(q["n"] == a["n"], "request number")
        if a["ok"] is True:
            usage.append(a["usage"])
        else:
            check(a["ok"] is False and "usage" not in a, "unknown usage")
            if a.get("status") == 429:
                retry += 1
            elif a.get("error_type") == "HTTPStatusError" and a.get("status") in {
                500,
                502,
                503,
                504,
            }:
                server_errors += 1
            elif a.get("error_type") in {"StreamInterrupted", "StreamFailure"}:
                stream_errors += 1
            else:
                raise ValueError("unrecognized failure")
    check(bool(usage) and responses[-1]["ok"] is True, "missing final response")
    rejected_tools = check_tools(timings, history, timeout)
    malformed = 0
    if not timeout and log["usage"]["tool_calls"] != len(times("tool")):
        malformed = malformed_calls(history)
        rejected_tools += malformed
    writes = [u["input_tokens_details"].get("cache_write_tokens") for u in usage]
    sums = dict(
        model_s=run.seconds(times("send")[: len(responses)], times("done")),
        first_s=run.seconds(times("send"), times("first"))
        if len(times("first")) == len(requests)
        else None,
        # Like model_s, this excludes the command a timeout interrupted.
        tool_sum_s=run.seconds(times("tool")[: len(times("endtool"))], times("endtool")),
        requests=len(usage),
        tools=len(times("tool")) + malformed,
        first_input=usage[0]["input_tokens"],
        inputs=sum(u["input_tokens"] for u in usage),
        cached=sum(u["input_tokens_details"]["cached_tokens"] for u in usage),
        cache_write=sum(writes) if None not in writes else None,
        output=sum(u["output_tokens"] for u in usage),
        reasoning=sum(u["output_tokens_details"]["reasoning_tokens"] for u in usage),
    )
    if j["model"] == "direct" or "deadlines" in m:
        sums.update(response_times(timings, responses))
    for k, t in [
        ("model_calls", "requests"),
        ("input_tokens", "inputs"),
        ("cached_tokens", "cached"),
        ("output_tokens", "output"),
        ("tool_calls", "tools"),
    ]:
        if not timeout:
            check(log["usage"][k] == sums[t], "session usage")
    check(
        sums["output"] > 0
        and sums["inputs"] > 0
        and 0 <= sums["reasoning"] <= sums["output"],
        "bad token totals",
    )
    r.update(
        rejected_tools=rejected_tools,
        rejected_429=retry,
        server_errors=server_errors,
        stream_errors=stream_errors,
        incomplete_usage=bool(timeout or retry or stream_errors or server_errors),
    )
    return r, sums


def inspect_trial(root, m, j):
    d = root / f"trial-{j['order']:03d}"
    case = paired.CASES[j["task"]]
    r, sums = inspect_trace(root, m, j, m["settings"][j["variant"]], case["prompt"])
    graded = paired.assess(case, paired.submission(d / "work"))
    # Invalid submissions never reach a test and still count against the worker.
    if graded["grade"] == "invalid":
        check(graded == {"grade": "invalid"}, "unexpected tests for invalid submission")
    else:
        check(
            graded["grade"] in ("pass", "fail")
            and all(graded[x] in ("pass", "fail") for x in ["public", "hidden"]),
            "ungraded",
        )
    if r.get("error"):
        check(
            (
                (r["incomplete_usage"] and r["error"] == "KeyError")
                or (r["rejected_tools"] and r["error"] == "RuntimeError")
            )
            and r["grade"] == "unverified",
            "unexpected runner error",
        )
        del r["error"]
    else:
        check(all(r[k] == v for k, v in {**sums, **graded}.items()), "replay mismatch")
    if graded["grade"] == "invalid":
        graded.update(public="not_run", hidden="not_run")
    r.update(**sums, **graded)
    return {**r, **price(r)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    m = run.read(root / "manifest.json")
    variants = [v for v in m["settings"] if "+" in v]
    expected = tune.make_manifest(
        argparse.Namespace(
            seed=m["seed"],
            jobs=m["jobs"],
            sample=m["sample"],
            model=m["plan"][0]["model"],
            combo=variants[0] if variants else None,
        ),
        tune.suite(m["sample"]),
    )
    check(
        {k: v for k, v in m.items() if k != "project"} == expected, "manifest mismatch"
    )
    check(len(list(root.glob("trial-*"))) == len(m["plan"]), "incomplete batch")

    def audit(job):
        try:
            return inspect_trial(root, m, job)
        except Exception as e:
            raise RuntimeError(f"Trial {job['order']}") from e

    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(audit, m["plan"]))
    write_csv(root / "tuned.csv", rows)
    print(
        Counter(r["grade"] for r in rows),
        "rejected",
        sum(r["rejected_429"] for r in rows),
        "server errors",
        sum(r["server_errors"] for r in rows),
        "stream errors",
        sum(r["stream_errors"] for r in rows),
    )


if __name__ == "__main__":
    main()
