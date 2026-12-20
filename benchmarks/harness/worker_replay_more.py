"""Non-regression tasks. Worker inputs never contain private transcripts or captures."""

import ast
from collections import Counter
from pathlib import Path
import re
import subprocess
import tempfile

import fresh_cases
import history_fixtures as h
from worker_replay_cases import CHECK, Fixture

ROOT = Path(__file__).resolve().parents[2]
FUGU = fresh_cases.FUGU
PROTOCOLS = {
    "jk": (
        "2b55b8bba6a78ab339a6",
        """Validate LEN, additive trailing byte and absence of embedded headers. Type 3 updates wide mode on nonzero ASCII software major at 30 (>=11 is wide), mark info. Type 1 settings require 1..CELLS_MAX cells at 114 and mAh capacity at 130. Both return PART. Wait for settings, then try current width and alternate with plausible(). Read LE cell mV from 6. Status fields shift by 32 on wide: pack mV u32 at 118, signed mA i32 at 126, charge mAh u32 at 142, SOC percent at 141 (prefer positive charge divided by positive capacity, aged u32 mAh at 146 on wide if positive else nominal). Report nominal capacity. Use addT on 130/132 and on wide 222/224/226 if bits 3/4/5 of 262 set.""",
    ),
    "daly": (
        "a7f48af0ab85025738e2",
        """Implement Daly classic only. Check 13 bytes and sum, mark got on any valid reply, require current phase CMD at 2. Payload begins at 4. 94 cell count 1..48 and temp count <=21, reset sample counts. 90 BE16 tenths at 0 volts, (30000 - raw at 4) amps, SOC at 6 <=1000. 93 signed BE32 mAh at 4. 95/96 consecutive frames starting at 0 or 1 carry three BE16 cell mV or seven temp bytes minus 40 after index. PART without sending until complete. Advance phase, reset frame index, skip unsupported cell count above CELLS_MAX and empty temperatures. Set send and return PART for next command, DONE at end.""",
    ),
    "ant": (
        "83bf9ea8912d0eb23461",
        """Validate 7e a1 11, length byte at 5 plus 8 equals n, minimum 64, trailing LE CRC16 over bytes 1..n-3 inclusive. nt and nc at 8 and 9. From 34 read nc LE16 cell mV (low 13 bits, count <= CELLS_MAX) then nt signed LE16 temperatures (-40 means unavailable). Require 28 more bytes before CRC. From there pack voltage at +4 in centivolts, signed discharge current +6 in tenths of A, SOC +8 in percent (all LE16), capacity +16 and remaining charge +20 in micro-Ah LE32.""",
    ),
}


def blob(repo, rev, path):
    return subprocess.check_output(["git", "-C", str(repo), "show", rev + ":" + path])


def run(files, cmd):
    with tempfile.TemporaryDirectory(dir="/private/tmp") as tmp:
        h.write(Path(tmp), files)
        return fresh_cases.run_probe(cmd, tmp)


def decoder(n):
    rev = "0d58ab4a"
    key, spec = PROTOCOLS[n]
    path = "src/ble/bms/" + n + ".h"
    common = "src/ble/bms/bms_proto.h"
    fixed = {p: blob(FUGU, rev, p) for p in (path, common)}
    source = fixed[path]
    start = source.index(b"\n", source.index(b"    Result decode("))
    end = source.index(b"\n    }", start)
    starter = {
        **fixed,
        path: source[:start] + b"\n        return BAD; // TODO" + source[end:],
    }
    tests = blob(FUGU, rev, "test/host-stub/bms-" + n + "-test.cpp")

    def score(files):
        p = run(
            dict(files, **{"test.cpp": tests}),
            [
                "/bin/bash",
                "-c",
                "clang++ -std=gnu++20 -Isrc test.cpp -o check && ./check",
            ],
        )
        return {
            "host": p.returncode == 0
            and "bms-" + n + "-test: ok" in p.stdout.splitlines()
        }

    return Fixture(
        "bms-" + n,
        "decoder",
        "localized",
        rev,
        key,
        f"Complete the stubbed decode() in {path} only. No allocations or IO. Return BAD on invalid input, DONE on a complete sample. "
        + spec
        + " Check with clang++ -std=gnu++20 -x c++ -fsyntax-only "
        + path
        + ".",
        starter,
        fixed,
        path.__eq__,
        score,
        h.digest(tests),
    )


def split():
    rev = "2de48dd"
    src = "src/datasheet_chart_digitizer/"
    old = src + "diode_forward_voltage.py"
    new = src + "diode_vector_curves.py"
    before = h.snapshot(rev + "^")
    before["check"] = CHECK
    del before["test_public.py"]
    fixed = {**before, **{p: h.git("show", rev + ":" + p) for p in (old, new)}}

    def defs(b):
        result = {}
        for node in ast.parse(b).body:
            if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
                result[node.name] = ast.dump(node)
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id.isupper():
                        result[target.id] = ast.dump(node.value)
        return result

    moved = defs(fixed[new])
    helpers = [
        v.name
        for v in ast.parse(fixed[new]).body
        if isinstance(v, (ast.ClassDef, ast.FunctionDef))
    ]

    def score(files):
        a, b = defs(files[old]), defs(files.get(new, b""))
        script = (
            h.PREFIX
            + "import datasheet_chart_digitizer.diode_forward_voltage\nimport datasheet_chart_digitizer.diode_vector_curves"
        )
        with tempfile.TemporaryDirectory(dir="/private/tmp") as t:
            d = Path(t)
            work = d / "work"
            h.write(work, files)
            p = subprocess.run(
                [
                    "sandbox-exec",
                    "-p",
                    h.policy(d),
                    str(h.PY),
                    "-I",
                    "-B",
                    "-c",
                    script,
                ],
                cwd=work,
                env={"HOME": str(work), "OPENBLAS_NUM_THREADS": "1"},
                capture_output=True,
                timeout=45,
            )
        return {
            "move": moved.items() <= b.items() and not moved.keys() & a.keys(),
            "preserve": defs(fixed[old]).items() <= a.items(),
            "size": max(len(files.get(k, b"").splitlines()) for k in (old, new))
            <= 1500,
            "import": p.returncode == 0,
        }

    return Fixture(
        "split",
        "dsdig",
        "multi",
        rev,
        "341e932876f5a205e769",
        "Bring diode_forward_voltage.py under 1500 lines by moving these vector helpers and associated constants unchanged into sibling diode_vector_curves.py: "
        + ", ".join(helpers)
        + ". Preserve all other functions, adjust imports and edit only these two modules. Run ./check for syntax. External grader has dependencies.",
        before,
        fixed,
        {old, new}.__contains__,
        score,
        h.fingerprint(fixed),
    )


def other(key):
    if key == "split":
        return split()
    if key.startswith("bms-"):
        return decoder(key[4:])
    if key.startswith("page-"):
        return document(key[5:])
    return report(key)


PAGES = {
    "vconv": ("8348213a2c85bfcbd1b0", "sun_day_s=600", ""),
    "board": (
        "7fec043f500ba7026ce7",
        "pwm_driver_logic=HiLi",
        "pwm_driver_logic HiLi InEn",
    ),
    "charger": ("b66712beab13cc440d70", "cv_eoc=3.57", ""),
    "sensor": (
        "469acf693a9d3fe69769",
        "ina226_conv_time_us=588",
        "ripple_filter notch comb both",
    ),
    "limits": ("2647db6e25b70a487d8c", "lv_i_max=32", ""),
    "extport": ("beaa9a0a2f9af45a002c", "mode=vedirect", "mode off vedirect"),
    "mqtt": (
        "76403c32bc5556f48b5d",
        "broker_uri=mqtt://broker.example.com:1883",
        "log_level error warn info",
    ),
    "ha": ("737f66408e309e278790", "enabled=1", "log_level error warn info"),
    "tele": (
        "c2beda34d6f150159b06",
        "influxdb_host=<influxdb-ip>",
        "log_level error warn info",
    ),
}


def rows(text):
    return [
        tuple(x.strip() for x in line.strip("| ").split("|"))
        for line in text.splitlines()
        if re.match(r"^\|\s*`", line)
    ]


def document(n):
    rev = "a7184091"
    key, sample, enum = PAGES[n]
    path = f"website/docs/reference/config/{n}.md"
    before = blob(FUGU, rev + "^", path).decode()
    fixed = blob(FUGU, rev, path).decode()
    # Published charger also corrected one default description outside this brief.
    if n == "charger":

        def default(t):
            return next(row[3] for row in rows(t) if row[0] == "`bat_c`")

        fixed = fixed.replace(default(fixed), default(before))
    if n == "tele":
        # The published batch inserted the same key a second time.
        fixed = "".join(
            line
            for line in fixed.splitlines(True)
            if "| pmini telemetry encoding" not in line
        )
    count = 1 if n in ("extport", "tele") else 2
    minimum = {
        "vconv": 7,
        "board": 5,
        "charger": 5,
        "sensor": 5,
        "limits": 3,
        "extport": 3,
        "mqtt": 3,
        "ha": 3,
        "tele": 1,
    }[n]

    def score(files):
        s = files.get(path, b"").decode()

        def defaults(t):
            return Counter((r[0], r[3] if len(r) == 5 else "") for r in rows(t))

        enums = enum.split()
        examples = re.findall(
            r'^```ini title="' + n + r'\.conf"\s*\n(.*?)^```', s, re.M | re.S
        )
        return dict(
            keys=defaults(s) == defaults(before),
            headings=len(set(re.findall(r"^## (.+)", s, re.M))) >= minimum,
            tables=len(re.findall(r"^\|\s*key\s*\|", s, re.I | re.M)) >= count,
            enum=not enums
            or any(
                r[0] == "`" + enums[0] + "`"
                and len(r) == 5
                and r[2] == "enum"
                and all("`" + v + "`" in r[1] for v in enums[1:])
                for r in rows(s)
            ),
            example=any(sample in e.splitlines() for e in examples),
            console=bool(re.search(r"set-config " + n + r"\.conf\s+\w+\s+\S+", s)),
            fences=s.count("```") % 2 == 0,
        )

    brief = f"""Polish {path} only. Group the page by function under at least {minimum} distinct short H2 headings. Use at least {count} Markdown key table(s) starting '| key', with original layout. Keep every key, default, link and number. Include a fenced ini block titled exactly title="{n}.conf" containing the verified line {sample} and show the console form set-config {n}.conf <key> <value> using an actual example. Don't add other facts. Verify by checking the Markdown, no build."""
    if enum:
        brief += (
            " Put these enum options in the unit column as separate code spans, type enum: "
            + enum.split()[0]
            + " accepts "
            + ", ".join(enum.split()[1:])
            + "."
        )
    return Fixture(
        "page-" + n,
        "docs",
        "localized",
        rev,
        key,
        brief,
        {path: before.encode()},
        {path: fixed.encode()},
        path.__eq__,
        score,
        h.digest(fixed.encode()),
    )


VIBE = {
    "summary": (
        "bcb0a8d2e4a49379d989",
        "7619a595",
        "test_hard_reviews.py",
        """Build a stdlib CLI taking a CSV path. Define ARMS=('native','native-investigate'), load(path), sign_flip_p(differences) and summarize(rows). Columns suite,task,repeat,arm,possible,hits,alarms,seconds,tools,requests,input,cached,output,reasoning,estimated_usd and optional fixed flag. Each suite/task/repeat needs both arms and matching target count >0. If fixed column is present require a partner pair with fixed=1 and zero targets for each ordinary pair. Include fixed costs and alarms. Raise ValueError for missing or duplicate pairs, invalid hits, nonfinite or negative metrics. Return one dict per suite containing arms keyed by arm (hits, possible, alarms, usd_per_hit, tokens dict input/cached/output/reasoning), families keyed by task then arm with (hits,usd) totals, p_hits/p_usd/p_seconds via exact two-sided paired sign flips of task differences summing repeats. Print a Markdown table with these metrics.""",
    ),
    "effort": (
        "c62d07846d281a25bdc2",
        "7caa892e",
        "test_hard_effort_summary.py",
        """Extend the existing CLI with --effort-pair, parsing exactly EFFORT_ARMS=('native-high','native-low') in that order instead of native and native-investigate. Preserve the existing default behavior and formatting, and pass an optional second arms argument through load, summarize and render, including family and sign flip calculations. Retain all validation. The flag must work before the CSV argument.""",
    ),
    "claims": (
        "c1bd576a43d84c8da7a0",
        "e6277da9",
        "test_hard_claim_summary.py",
        """Build a stdlib CLI with CSV path input. Define COLUMNS (id,suite,task,order,arm,item,sha256,verdict) and load(path) ignoring extra fields. summarize(rows) returns a list of dicts by suite then combined, each with suite, arms, diff, p. For native-low and native-high, arms[arm] contains counts by verdict S/F/R/U including zeros, all (total), support S/all, adverse (F+R)/all, unresolved U/all. Use Fraction or None for undefined ratios. diff is low minus high pooled support and p is exact two-sided randomization probability swapping whole (suite,task) families together across order and revisions, excluding undefined swaps, None if observed undefined. Print as Markdown.""",
    ),
}


def report(n):
    key, rev, test, spec = VIBE[n]
    module = "hard_claim_summary.py" if n == "claims" else "hard_review_summary.py"

    def read(r, name):
        return blob(ROOT, r, "benchmarks/harness/" + name)

    hidden = read(rev, test).decode()
    if n == "summary":
        hidden = (
            "import csv, unittest\nfrom pathlib import Path\nimport hard_review_summary as summary\nclass Test(unittest.TestCase):\n    root = Path('.')\n"
            + hidden[hidden.index("    def test_summary(") :]
        )
    if n == "claims":
        hidden = hidden[: hidden.index("        output = summary.render(entries)")]
    before = {module: read(rev + "^", module) if n == "effort" else b""}
    after = {module: read(rev, module)}

    def score(files):
        if not files.get(module):
            return {"tests": False}
        p = run(
            {**files, "hidden.py": hidden.encode()},
            [
                "/usr/local/bin/python3",
                "-I",
                "-B",
                "-c",
                "import sys,unittest; sys.path.insert(0,'.'); unittest.main(module='hidden')",
            ],
        )
        return {
            "tests": p.returncode == 0
            and re.search(r"Ran [1-9]\d* tests? in .*\s+OK\s*$", p.stderr) is not None
        }

    return Fixture(
        n,
        "report",
        "localized" if n == "effort" else "standalone",
        rev,
        key,
        "Implement only "
        + module
        + ". "
        + spec
        + " Use Python 3 and check on synthetic input in scratch.",
        before,
        after,
        module.__eq__,
        score,
        h.digest(hidden.encode()),
    )
