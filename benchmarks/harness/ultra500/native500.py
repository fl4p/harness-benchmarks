"""Run native adapters inside the worker. Only the host contacts the fixed provider."""

import base64
import hashlib
import http.client
import json
from pathlib import Path
import select
import socket
import ssl
import subprocess as sp
import threading
import time
from types import SimpleNamespace
from urllib.parse import urlsplit

from route500 import rt, SPEC, MODEL, BASE, require_route

PYTHON = "/opt/arms/venv/bin/python"
ROOT = Path(__file__).resolve().parent.parent
ENV = [
    "-e",
    "PATH=/opt/arms/bin:/opt/arms/node/bin:" + rt.CONTAINER_PATH,
    "-e",
    "LD_LIBRARY_PATH=/opt/arms/lib",
    "-e",
    "LITELLM_LOCAL_MODEL_COST_MAP=True",
    "-e",
    "SHELL=/bin/bash",
    "-e",
    "HOME=/tmp/fourhome",
    "-e",
    "CONDA_DEFAULT_ENV=testbed",
    "-e",
    "PYTHONDONTWRITEBYTECODE=1",
    "-e",
    "LC_ALL=C.UTF-8",
]


def forward(data, route, conn, stream, meter):
    require_route(route, conn)
    if data["model"] != MODEL:
        raise ValueError("unexpected requested model")
    data["reasoning_effort"] = route["effort"]
    streaming = bool(data.get("stream"))
    if streaming:
        data.setdefault("stream_options", {})["include_usage"] = True
    content = json.dumps(data["messages"][0]["content"]).encode()
    meter.stats.setdefault("system_sha256", hashlib.sha256(content).hexdigest())
    meter.stats.setdefault(
        "tool_names", [t["function"]["name"] for t in data.get("tools") or []]
    )
    url, key = conn
    u = urlsplit(url)
    api = http.client.HTTPSConnection(
        u.hostname,
        u.port,
        timeout=180,
        context=ssl.create_default_context(cafile="/etc/ssl/cert.pem"),
    )
    meter.stats["requests"] += 1
    try:
        api.connect()
        meter.active = api.sock
        api.request(
            "POST",
            u.path + "/chat/completions",
            json.dumps(data).encode(),
            {"Content-Type": "application/json", "Authorization": "Bearer " + key},
        )
        response = api.getresponse()
        if response.status != 200:
            raise ValueError(
                f"Provider HTTP {response.status}: {response.read(500).decode(errors='replace')}"
            )
        stream.write(
            b"200 "
            + (b"text/event-stream" if streaming else b"application/json")
            + b"\n"
        )
        usage = None
        reported = False
        done = not streaming
        for line in response if streaming else [response.read()]:
            packet = (
                line[5:].strip()
                if streaming and line.startswith(b"data:")
                else (b"" if streaming else line)
            )
            if packet == b"[DONE]":
                done = True
            elif packet:
                obj = json.loads(packet)
                if obj.get("error") or obj.get("model", MODEL) not in (MODEL, BASE):
                    raise ValueError("provider error or model mismatch")
                if obj.get("model"):
                    reported = True
                    meter.stats["reported_model"] = obj["model"]
                usage = obj.get("usage") or usage
            stream.write(base64.b64encode(line) + b"\n")
            stream.flush()
            if done:
                break
        if not (reported and done and usage):
            raise ValueError("Incomplete model response or usage")
        meter.usages.append(usage)
        rt.delegate_runtime.record_usage(meter, usage)
        stream.write(b"\n")
        stream.flush()
    finally:
        api.close()
        meter.active = None


def native(name, arm, task, folder, timeout):
    route, conn = rt.resolve_worker_route(
        harness="pi-minimal",
        prompt_name=None,
        model_spec=SPEC,
        effort="high",
    )
    require_route(route, conn)
    route = dict(route, harness=arm, prompt="headless" if arm == "dsh" else "raw")
    meter = SimpleNamespace(
        stats={"requests": 0},
        observed={},
        run_id=None,
        usages=[],
        web=rt.delegate_runtime.web_tools.Broker("offline"),
    )
    adapter = "four_deepseek.py" if arm == "dsh" else "four_openhands.py"
    if arm == "pi-stock":
        adapter = "stock_pi.py"
    for script in ("four_bridge.py", adapter):
        source = (
            Path(__file__).with_name(script)
            if script == "stock_pi.py"
            else ROOT / script
        )
        sp.run(["podman", "cp", str(source), f"{name}:/tmp/{script}"], check=True)
    sp.run(["podman", "exec", name, "mkdir", "-p", "/tmp/fourhome"], check=True)
    cmd = ["podman", "exec", "-i", "-w", "/testbed", *ENV, name, PYTHON, "-u"]
    errors = []
    start = time.monotonic()
    tools = None
    rc = 1
    with (
        (folder / "native.log").open("wb") as log,
        sp.Popen(
            cmd + ["/tmp/four_bridge.py"], stdin=sp.PIPE, stdout=sp.PIPE, stderr=log
        ) as bridge,
    ):

        def relay():
            try:
                for line in bridge.stdout:
                    forward(
                        json.loads(base64.b64decode(line)),
                        route,
                        conn,
                        bridge.stdin,
                        meter,
                    )
            except Exception as exc:
                errors.append(str(exc))
                proc.kill()

        try:
            if not select.select([bridge.stdout], [], [], 30)[0]:
                raise TimeoutError("bridge startup")
            port = int(bridge.stdout.readline())
            thread = threading.Thread(target=relay, daemon=True)
            config = dict(
                task=task,
                model=route["model"],
                effort="high",
                base_url=f"http://127.0.0.1:{port}/v1",
                api_key="offline",
            )
            with sp.Popen(
                cmd + [f"/tmp/{adapter}"], stdin=sp.PIPE, stdout=sp.PIPE, stderr=log
            ) as proc:
                thread.start()
                try:
                    output, _ = proc.communicate(
                        json.dumps(config).encode(), timeout=timeout
                    )
                except BaseException:
                    proc.kill()
                    proc.wait()
                    raise
                rc = proc.returncode
            log.write(output)
            result = next(
                (
                    json.loads(x[12:])
                    for x in reversed(output.splitlines())
                    if x.startswith(b"FOUR_RESULT=")
                ),
                {},
            )
            tools = result.get("tools")
            if rc or not result.get("answer") or tools is None:
                errors.append(f"{arm} exit {rc} or missing result")
        except sp.TimeoutExpired:
            rc = 124
            errors.append("timeout")
        finally:
            bridge.kill()
            bridge.wait()
            sock = getattr(meter, "active", None)
            if sock is not None:
                try:
                    socket.socket.shutdown(sock, socket.SHUT_RDWR)
                except OSError:
                    pass
            if "thread" in locals() and thread.is_alive():
                thread.join()
    stats = meter.stats
    rt.delegate_runtime.summarize(stats, meter, tools, start)

    return stats, rc, errors
