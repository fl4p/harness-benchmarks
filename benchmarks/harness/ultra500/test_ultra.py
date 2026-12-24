import timeit
import unittest
from schedule500 import FIRST, load, verified, rotate, ARMS
from route500 import MODEL, BASE, price, require_route
import native500


class TestUltra(unittest.TestCase):
    def test_route(self):
        r = dict(provider="fireworks", model=MODEL, effort="high", web="offline")
        c = ("https://api.fireworks.ai/inference/v1", "dummy")
        require_route(r, c)
        for v in [BASE, "", MODEL + "-other"]:
            with self.assertRaises(ValueError):
                require_route(dict(r, model=v), c)
            with self.assertRaises(ValueError):
                native500.forward({"model": v}, r, c, None, None)
        print(
            "route check us",
            timeit.timeit(lambda: require_route(r, c), number=100000) * 10,
        )

    def test_cost(self):
        s = dict(requests=2, metered=2, input=2000, cached=1000, output=1000)
        self.assertAlmostEqual(price(s), 0.0018825)
        for bad in [
            dict(metered=1),
            dict(metered=0),
            dict(cached=2001),
            dict(input=None),
            dict(partial_usage={"input": 123}),
        ]:
            self.assertIsNone(price(s | bad))

    def test_control(self):
        a, b = load()
        x = a[FIRST[0]]
        self.assertTrue(verified(x))
        with self.assertRaises(ValueError):
            verified(x | {"image": "bad"})
        print("control check ms", timeit.timeit(lambda: verified(x), number=1000))

    def test_schedule(self):
        a, b = load()
        keys = FIRST + [k for k in a | b if k not in FIRST][:495]
        full = [k for r in range(1, 4) for k in rotate(keys, r)]
        self.assertEqual(full[:25], list(rotate(FIRST, 1)))
        self.assertEqual(
            set(full), {(r, k, arm) for r in range(1, 4) for k in keys for arm in ARMS}
        )
        self.assertEqual(len(full), 7500)


if __name__ == "__main__":
    unittest.main()
