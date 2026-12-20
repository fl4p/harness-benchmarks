"""Measure Fireworks session affinity on synthetic, growing conversations."""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
from pathlib import Path
import random
import secrets
import ssl
import sys
import time

MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1214"
ARMS = ("plain", "affinity")
TURNS = 6


def schedule(pairs, seed):
    if pairs < 4 or pairs % 4:
        raise ValueError("use a positive multiple of four pairs")
    rng = random.Random(seed)
    plan = []
    for _ in range(pairs // 4):
        block = [(e, a) for e in ("high", "low") for a in ARMS]
        rng.shuffle(block)
        plan.extend(block)
    return plan


def histories(pair, nonce):
    # The nonce separates conversations even without a routing hint. Both
    # arms get the same synthetic chunks and scripted assistant messages.
    rng = random.Random(pair)
    messages = [dict(role="system", content="Reply OK to each log. Log ID " + nonce)]
    for turn in range(TURNS):
        chunk = "\n".join(
            f"job {rng.randrange(100000):05d} processed {rng.randrange(99999):05d} records"
            for _ in range(165)
        )
        messages.append(dict(role="user", content=chunk))
        yield list(messages)
        messages.append(dict(role="assistant", content="OK"))


def send(key, headers, body):
    # Match the relay's fresh HTTPS connection on each turn.
    ctx = ssl.create_default_context(cafile="/etc/ssl/cert.pem")
    conn = http.client.HTTPSConnection("api.fireworks.ai", timeout=60, context=ctx)
    start = time.monotonic()
    try:
        conn.request(
            "POST",
            "/inference/v1/chat/completions",
            json.dumps(body),
            {
                **headers,
                "Content-Type": "application/json",
                "Authorization": "Bearer " + key,
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Fireworks HTTP {response.status}")
        usage = first = None
        reported = False
        for line in response:
            if not line.startswith(b"data:"):
                continue
            raw = line[5:].strip()
            if raw == b"[DONE]":
                break
            if not raw:
                continue
            item = json.loads(raw)
            if item.get("error") or item.get("model", MODEL) != MODEL:
                raise RuntimeError("unexpected stream or model")
            reported |= item.get("model") == MODEL
            for choice in item.get("choices", []):
                delta = choice.get("delta") or {}
                if first is None and (
                    delta.get("content") or delta.get("reasoning_content")
                ):
                    first = time.monotonic() - start
            if item.get("usage"):
                usage = item["usage"]
        else:
            raise RuntimeError("incomplete stream")
        if not (reported and usage and first is not None):
            raise RuntimeError("missing model, usage or streamed text")
        return dict(
            input=usage["prompt_tokens"],
            cached=usage["prompt_tokens_details"]["cached_tokens"],
            output=usage["completion_tokens"],
            first_s=round(first, 4),
            seconds=round(time.monotonic() - start, 4),
        )
    finally:
        conn.close()


def conversation(pair, arm, effort, key, post=send):
    headers = {"x-session-affinity": secrets.token_hex(16)} if arm == "affinity" else {}
    nonce = "".join(secrets.choice("0123456789") for _ in range(24))
    rows = []
    for n, messages in enumerate(histories(pair, nonce), 1):
        body = dict(
            model=MODEL,
            messages=messages,
            stream=True,
            stream_options={"include_usage": True},
            max_tokens=24,
            thinking={"type": "enabled"},
            reasoning_effort=effort,
        )
        rows.append(
            dict(pair=pair, arm=arm, effort=effort, turn=n, **post(key, headers, body))
        )
        if n < TURNS:
            time.sleep(0.4)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--pairs", type=int, default=32)
    parser.add_argument("--seed", type=int, default=18122026)
    args = parser.parse_args()
    plan = schedule(args.pairs, args.seed)
    sys.path.insert(
        0, str(Path(__file__).resolve().parents[2] / "skills/delegate/scripts")
    )
    import routing

    reg = json.loads((Path.home() / ".pi/agent/models.json").read_text())
    _, key = routing.connection(dict(provider=routing.FIRE, model=MODEL), {}, reg)
    with args.out.open("x", newline="") as fp, ThreadPoolExecutor(2) as pool:
        writer = None
        for i, (effort, first) in enumerate(plan, 1):
            order = [first, next(a for a in ARMS if a != first)]
            tasks = [pool.submit(conversation, i, a, effort, key) for a in order]
            for t in tasks:
                rows = t.result()
                if writer is None:
                    writer = csv.DictWriter(
                        fp, fieldnames=list(rows[0]), lineterminator="\n"
                    )
                    writer.writeheader()
                writer.writerows(rows)
                fp.flush()
                print(
                    i,
                    effort,
                    rows[0]["arm"],
                    sum(r["input"] - r["cached"] for r in rows),
                    flush=True,
                )


if __name__ == "__main__":
    main()
