"""Independent paired quality scoring for delegated versus solo outputs."""

import hashlib
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile

ARMS = ("delegated", "solo")
GRADES = ("pass", "fail", "unknown")


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _grade_ok(grade):
    if isinstance(grade, str):
        return grade in GRADES
    if isinstance(grade, dict) and grade:
        return all(
            isinstance(name, str)
            and name.strip()
            and isinstance(value, str)
            and value in GRADES
            for name, value in grade.items()
        )
    return False


def blind(answers):
    """Map two answer strings onto opaque, content-bound labels."""
    if not isinstance(answers, dict) or set(answers) != set(ARMS):
        raise ValueError("answers must contain exactly delegated and solo")
    if any(
        not isinstance(answers[arm], str) or not answers[arm].strip() for arm in ARMS
    ):
        raise ValueError("answers must be strings")

    labels = {}
    used = set()
    for arm in ARMS:
        while True:
            label = f"{secrets.token_hex(16)}-{_digest(answers[arm])}"
            if label not in used:
                used.add(label)
                labels[arm] = label
                break

    order = list(ARMS)
    secrets.SystemRandom().shuffle(order)
    packet = {labels[arm]: answers[arm] for arm in order}
    key = {labels[arm]: arm for arm in order}
    return packet, key


def unblind(packet, key, grades):
    """Validate the packet/key binding and map grades back to arms."""
    if not isinstance(packet, dict) or not isinstance(key, dict):
        raise ValueError("packet and key must be dicts")
    if len(packet) != len(ARMS) or len(key) != len(ARMS) or set(packet) != set(key):
        raise ValueError("packet and key labels do not match")
    if set(key.values()) != set(ARMS):
        raise ValueError("key must map one label to each arm")
    for label, answer in packet.items():
        if not isinstance(label, str) or not isinstance(answer, str):
            raise ValueError("invalid packet entry")
        if not label.endswith(_digest(answer)):
            raise ValueError("packet label does not match answer")
    if not isinstance(grades, dict) or set(grades) != set(packet):
        raise ValueError("grades must cover exactly the packet labels")

    mapped = {}
    for label, arm in key.items():
        grade = grades[label]
        if not _grade_ok(grade):
            raise ValueError("invalid grade")
        mapped[arm] = dict(grade) if isinstance(grade, dict) else grade
    return {arm: mapped[arm] for arm in ARMS}


def score(evidence):
    """Combine per-criterion grades, with fail dominating unknown dominating pass."""
    if not isinstance(evidence, dict) or set(evidence) != set(ARMS):
        raise ValueError("evidence must contain exactly delegated and solo")
    criteria = None
    for arm in ARMS:
        entry = evidence[arm]
        if not isinstance(entry, dict) or not entry:
            raise ValueError("criterion evidence must be a nonempty dict")
        for name, grade in entry.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError("invalid criterion name")
            if not isinstance(grade, str) or grade not in GRADES:
                raise ValueError("invalid grade")
        if criteria is None:
            criteria = set(entry)
        elif set(entry) != criteria:
            raise ValueError("arms must have identical criteria")

    result = {}
    for arm in ARMS:
        values = set(evidence[arm].values())
        if "fail" in values:
            result[arm] = "fail"
        elif "unknown" in values:
            result[arm] = "unknown"
        else:
            result[arm] = "pass"
    return result


def regression(command, cwd, timeout=30):
    """Run a trusted argv on a disposable snapshot and classify its exit status."""
    try:
        if not isinstance(command, (list, tuple)) or not command:
            return "unknown"
        argv = []
        for part in command:
            if isinstance(part, os.PathLike):
                part = os.fspath(part)
            if not isinstance(part, str) or not part:
                return "unknown"
            argv.append(part)
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
        ):
            return "unknown"
        source = Path(cwd)
        if not source.is_dir() or any(p.is_symlink() for p in source.rglob("*")):
            return "unknown"
        with tempfile.TemporaryDirectory(prefix="parent-quality-") as tmp:
            snapshot = Path(tmp) / "snapshot"
            shutil.copytree(source, snapshot, symlinks=False)
            proc = subprocess.run(
                argv,
                cwd=snapshot,
                timeout=timeout,
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if proc.returncode == 0:
            return "pass"
        if proc.returncode == 1:
            return "fail"
        return "unknown"
    except Exception:
        return "unknown"


def paired_regression(argv, baseline, delegated, solo):
    """A test of a fix must first detect the original bug."""
    control = regression(argv, baseline)
    if control != "fail":
        return dict(baseline=control, delegated="unknown", solo="unknown")
    return dict(
        baseline=control,
        delegated=regression(argv, delegated),
        solo=regression(argv, solo),
    )
