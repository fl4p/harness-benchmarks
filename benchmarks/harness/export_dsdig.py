"""Rebuild the numeric fixtures from dsdig's archived matched-48 Python predictions."""

import hashlib
import json
from pathlib import Path
import sys

ARCHIVE = Path.home() / ".cache/dsdig-chart-geometry/second-transfer48-external-r1"
DSDIG = Path.home() / "dev/pv/ee/dsdig-chart-geometry"
EXPORT = "ed4a3f6fe3759a1b016cdb9c2646fbb425fc919838709e86aaa0ac9386a1d122"
SELECTION = {
    "capacitance": [
        ("163079e6f45ab79b2ae5de3f", "Ciss"),
        ("dd5105cc904baa7487130b8a", "Crss"),
    ],
    "gate": [
        ("af823c439e723da3de3ead62", "VDS = 12 V"),
        ("fbf2b2387b3a9edfa7a9583c", "VDS = 36 V"),
    ],
    "transfer": [
        ("c7936a29ec40af0a0cd656ec", "Tj = 70 °C"),
        ("b476be4eb1439e3d93ba933a", "Tj = -20 °C"),
    ],
    "diode": [
        ("162d4d6409cc8d37ae42c16d", "Tj = 100 °C"),
        ("4b06df3bb07e6fa0849bba9b", "Tj = 70 °C"),
    ],
}


def read(path, digest):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Archive mismatch at {path}")
    return json.loads(data)


def main():
    sys.path[:0] = [str(DSDIG), str(DSDIG / "out/interior-readout-diagnostic-r1")]
    import readout
    from tools.chart_geometry import numeric_contract

    archive = read(ARCHIVE / "authenticated-export.json", EXPORT)

    def trace(chart, label, arm):
        (row,) = (r for r in archive["rows"] if (r["id"], r["arm"]) == (chart, arm))
        if row["state"] != "completed_audited_prediction" or row["attempt_number"] != 1:
            raise ValueError(chart)
        prediction = read(row["prediction_path"], row["prediction_sha256"])
        (points,) = (c["points"] for c in prediction["curves"] if c["id"] == label)
        return prediction["axes"], points

    def example(chart, label):
        axes, a = trace(chart, label, "astra-python")
        other, b = trace(chart, label, "fable-python")
        if axes != other or axes["x"]["scale"] != "linear":
            raise ValueError(chart)
        return dict(
            chart=chart,
            curve=label,
            axes=axes,
            a=a,
            b=b,
            metrics=readout.compare(a, b, axes),
            **(
                dict(normalized=readout.increasing(a, axes).tolist())
                if axes["y"]["quantity"] == "IS"
                else {}
            ),
        )

    data = dict(
        export=EXPORT,
        sources={
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (Path(m.__file__) for m in (readout, numeric_contract))
        },
        cases={k: [example(*pair) for pair in v] for k, v in SELECTION.items()},
    )
    print(json.dumps(data, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
