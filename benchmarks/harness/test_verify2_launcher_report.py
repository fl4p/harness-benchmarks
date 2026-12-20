"""Public replay tests use synthetic workers and no model access."""

import unittest
from verify2_launcher_report import ARMS, replay


def cases():
    rows = []
    for i in range(8):
        for arm in ARMS:
            revision = arm == "low-repair" and i == 0
            rows.append(
                dict(
                    task=str(i),
                    arm=arm,
                    public_pass=1,
                    replay_pass=1,
                    hidden_pass=int(i != 1),
                    revision=int(revision),
                    input=1000,
                    cached=500,
                    output=100,
                    reasoning=40,
                    requests=2,
                    tools=1,
                    usd=0.0001365,
                    selection_s=0.25,
                    process_s=10,
                    worker_s=8,
                    model_s=6,
                    gap_s=1,
                    candidates=12,
                    memory="same note",
                    initial=str(i),
                    starter=str(i),
                    runs=str(len(rows)) + (" retry" if revision else ""),
                )
            )
    return rows


class LauncherReplay(unittest.TestCase):
    def test_repair_ledger(self):
        a = replay(cases())["low-repair"]
        self.assertEqual((a["verified"], a["revision"], a["false_accepts"]), (7, 1, 1))
        self.assertEqual(a["seconds_per_verified"], 82 / 7)
        self.assertEqual(a["median_overhead_s"], 2)
        self.assertAlmostEqual(a["usd_per_verified"], 0.0001365 * 8 / 7)

    def test_damaged_records(self):
        for change in (
            dict(usd=0),
            dict(memory="different"),
            dict(runs="1 retry"),
            dict(initial="other"),
            dict(worker_s=4),
            dict(arm="high-repair"),
        ):
            rows = cases()
            rows[0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                replay(rows)
        with self.assertRaises(ValueError):
            replay(cases()[:-1])
