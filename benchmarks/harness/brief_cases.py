"""Fresh offline repair fixtures. Hidden checks never enter worker trees."""

import ast
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import io
import json
from pathlib import Path
import subprocess
import tarfile
import tempfile
import textwrap

from revision_cases import r, repair, split, python, PUBLIC

ROOT = Path(__file__).parent
HIDDEN = "tests/test_hidden.py"
REPOS = {
    "layout": (
        "pv/kikit-packer",
        "2dff115de37419401e79fd868076a0fda733a7be",
        "kikit_packer",
        "__init__ geometry protocol stackup titles diagnostics fingerprint gui/__init__ gui/events gui/view_model",
    ),
    "caps": (
        "pv/ee/dcdc-tools",
        "92ba69abe12a5b6971a4db3a1e80ee56b81a2dad",
        "mlcc",
        "__init__ bank budget copper copper_matrix part select transient",
    ),
}


@dataclass
class Fixture:
    issue: str
    starter: dict
    reference: dict
    hidden: bytes
    prefix: str


def specs(repo):
    return json.loads((ROOT / f"brief_{repo}.json").read_bytes())


def historic(spec):
    rev, mod = spec["revision"], spec["module"]
    module = f"tests/test_{mod}.py"
    tests = r.h.tests(rev, mod)[0][module]
    pub, hid = set(spec["public"]), set(spec["hidden"])
    if spec["alternate"]:
        idx, substitutions = spec["alternate"]
        src = tests.decode()
        method = spec["public"][idx]
        (node,) = [
            n
            for n in ast.walk(ast.parse(src))
            if isinstance(n, ast.FunctionDef) and n.name == method
        ]
        lines = src.splitlines(keepends=True)
        body = "".join(lines[node.lineno - 1 : node.end_lineno])
        for old, new in substitutions:
            body = body.replace(old, new)
        if body == "".join(lines[node.lineno - 1 : node.end_lineno]):
            raise ValueError(method)
        lines.insert(node.end_lineno, "\n" + body.replace(method, "test_variant"))
        tests = "".join(lines).encode()
        hid.add("test_variant")
    visible, hidden = split(tests, pub, hid), split(tests, hid, pub)
    if any(n.encode() in visible for n in hid) or b"/Users/" in visible:
        raise ValueError(mod)

    def snapshot(ref):
        return {
            **{k: v for k, v in r.h.snapshot(ref).items() if k.startswith("src/")},
            "tests/__init__.py": b"",
            PUBLIC: visible,
        }

    return Fixture(spec["issue"], snapshot(rev + "^"), snapshot(rev), hidden, "src/")


def seeded(repo, spec):
    folder, rev, pkg, modules = REPOS[repo]
    paths = [f"{pkg}/{n}.py" for n in modules.split()]
    raw = subprocess.check_output(
        ["git", "-C", str(Path.home() / "dev" / folder), "archive", rev, "--", *paths]
    )
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        files = {f.name: archive.extractfile(f).read() for f in archive if f.isfile()}
    if repo == "caps":
        files.update(
            {
                "vendorpull/__init__.py": b"",
                "vendorpull/__main__.py": b'def offline(*args, **kwargs): raise RuntimeError("offline")\nread_curves = read_artifact = simple_model_from_artifacts = offline\n',
            }
        )
    path = spec["path"]
    lines = files[path].decode().splitlines(keepends=True)
    scope = ast.parse(files[path])
    for name in spec["function"].split("."):
        (scope,) = [n for n in scope.body if getattr(n, "name", None) == name]
    lines[scope.body[0].lineno - 1 : scope.end_lineno] = [
        textwrap.indent(spec["body"].strip(), " " * (scope.col_offset + 4)) + "\n"
    ]
    broken = "".join(lines).encode()
    ast.parse(broken)

    def tests(bodies):
        return (
            spec["setup"]
            + "\n\n"
            + "\n".join(
                f"def test_case_{i}():\n" + textwrap.indent(body, "    ") + "\n"
                for i, body in enumerate(bodies)
            )
        ).encode()

    files[PUBLIC] = tests(spec["examples"])
    files["tests/__init__.py"] = b""
    return Fixture(
        spec["issue"], {**files, path: broken}, files, tests(spec["hidden"]), pkg + "/"
    )


def fixture(repo, key):
    spec = specs(repo)[key]
    if repo == "dsdig":
        return historic(spec)
    return seeded(repo, spec)


def run_checks(base, files, hidden, baseline=None):
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        work = Path(tmp) / "work"
        r.h.write(work, files)
        subprocess.run(["git", "init", "-q"], cwd=work, check=True)

        def run(path, group):
            prior = repair.Result(**baseline[group]) if baseline else None
            check = repair.Check(work, work, r.route("fh-low"), python(base), path).run(
                prior
            )
            return dict(suite=check.suite, count=check.count, failure=check.failure)

        public = run(PUBLIC, "public")
        r.h.write(work, {HIDDEN: hidden})
        return dict(public=public, hidden=run(HIDDEN, "hidden"))


def identity(f):
    return dict(
        starter=r.h.fingerprint(f.starter),
        reference=r.h.fingerprint(f.reference),
        hidden_digest=r.h.digest(f.hidden),
        issue=f.issue,
    )


def calibrate(base, repo, key):
    f = fixture(repo, key)
    meta = identity(f)
    for name in ("starter", "reference"):
        meta[name + "_tests"] = run_checks(base, getattr(f, name), f.hidden)
    for kind in ("public", "hidden"):
        a, b = [meta[k + "_tests"][kind] for k in ("starter", "reference")]
        if (
            not a["failure"]
            or b["failure"]
            or a["suite"] != b["suite"]
            or a["count"] < (2 if kind == "public" else 1)
        ):
            raise ValueError((key, kind, a, b))
    path = base / repo / key
    path.mkdir(parents=True, exist_ok=True)
    r.save(path / "calibration", meta)
    print(repo, key, "calibrated", flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("repo", choices=["dsdig", *REPOS])
    parser.add_argument("keys", nargs="*")
    args = parser.parse_args()
    with ThreadPoolExecutor(6) as pool:
        futures = [
            pool.submit(calibrate, args.base.resolve(), args.repo, k)
            for k in (args.keys or specs(args.repo))
        ]
        for future in futures:
            if future.exception():
                print(repr(future.exception()), flush=True)
        if any(f.exception() for f in futures):
            raise SystemExit(1)
