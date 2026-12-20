import copy
import unittest
from cross_run import ARMS, schedule
from cross_wire import OPTIONS, PROMPTS, TOOLS, transform


def frame(runtime):
    prompt = PROMPTS["pi" if runtime == "pi" else "compact"]
    task = (
        [dict(type="text", text="repair")]
        if runtime == "pi"
        else "<context>env</context>\n\nrepair\n"
    )
    return dict(
        **OPTIONS,
        tools=TOOLS,
        messages=[dict(role="system", content=prompt), dict(role="user", content=task)],
    )


class WireTests(unittest.TestCase):
    def test_paired(self):
        for prompt in ("compact", "pi"):
            a, b = [
                transform(frame(r), r + "-" + prompt, "repair") for r in ("pi", "fh")
            ]
            self.assertEqual(a, b)
            self.assertEqual(a["messages"][0]["content"], PROMPTS[prompt])

    def test_later(self):
        f = frame("pi")
        f["messages"].append(dict(role="assistant", content="later"))
        self.assertEqual(
            transform(f, "pi-compact", "repair")["messages"][2:], f["messages"][2:]
        )

    def test_reject(self):
        for n in range(5):
            f = copy.deepcopy(frame("pi"))
            if n == 0:
                f["tools"].append(f["tools"][0])
            if n == 1:
                f["messages"][0]["content"] += "oops"
            if n == 2:
                f["messages"].append(f["messages"][0])
            if n == 3:
                f["reasoning_effort"] = "low"
            if n == 4:
                f["messages"][1]["content"] = []
            with self.assertRaises(ValueError):
                transform(f, "pi-compact", "repair")

    def test_schedule(self):
        plan = list(schedule(range(36)))
        self.assertEqual(len(plan), 432)
        self.assertEqual(len(set(map(tuple, plan))), 432)
        for i in range(0, len(plan), 4):
            self.assertEqual(set(x[2] for x in plan[i : i + 4]), set(ARMS))
            self.assertEqual(len(set(x[1] for x in plan[i : i + 4])), 4)
