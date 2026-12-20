"""Known-bad controls for the throughput and escalation experiments."""

import unittest


import fleet_run as fleet
import fleet_report


class FleetTests(unittest.TestCase):
    def test_matched_schedule(self):
        plan = fleet.schedule(9106)
        self.assertEqual(len(plan), 450)
        self.assertEqual(
            [j["width"] for j in plan[:225:45]],
            [j["width"] for j in plan[225::45]][::-1],
        )
        for i in range(10):
            block = plan[45 * i : 45 * (i + 1)]
            self.assertEqual({j["task"] for j in block}, set(fleet.CASES))
            self.assertEqual(len({j["width"] for j in block}), 1)
            self.assertEqual(
                [j["task"] for j in block],
                [j["task"] for j in plan[225 * (i // 5) : 225 * (i // 5) + 45]],
            )

    def test_peak_and_clocks(self):
        plan = fleet.schedule(9106)
        windows = []
        rows = []
        for i in range(10):
            block = plan[45 * i : 45 * (i + 1)]
            n = block[0]["width"]
            windows.append(
                dict(width=n, repeat=block[0]["repeat"], elapsed=1 + 44 // n)
            )
            for ix, j in enumerate(block):
                t = 100 * i + ix // n
                rows.append(
                    dict(
                        j,
                        start_s=t,
                        end_s=t + 1,
                        wall_s=0.9,
                        grade="pass",
                        usd=".01",
                        inputs=100,
                        cached=0,
                        output=5,
                        reasoning=1,
                        requests=1,
                        tools=1,
                        successful_model_s=0.8,
                        successful_first_s=0.3,
                        server_errors=0,
                        stream_errors=0,
                        rejected_429=0,
                        incomplete_usage="False",
                    )
                )
        m = dict(windows=windows)
        blocks, totals = fleet_report.summarize(m, rows)
        self.assertEqual(len(totals), 5)
        self.assertEqual(totals[0]["fixes_min"], 60)
        for offset in (1, 10000):
            bad = [dict(rows[0], end_s=rows[0]["end_s"] + offset + 0.01)] + rows[1:]
            with self.assertRaises(ValueError):
                fleet_report.summarize(m, bad)
        with self.assertRaises(ValueError):
            fleet_report.summarize(dict(windows=windows[:-1]), rows)


if __name__ == "__main__":
    unittest.main()
