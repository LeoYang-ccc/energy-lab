import io
import subprocess
import sys
import unittest
from pathlib import Path

from wind_match import match, match_storage


HEADER = "hour,wind_kw,load_kw\n"


class WindTests(unittest.TestCase):
    def test_boundaries(self):
        rows = match(io.StringIO(HEADER + "0,0,0\n1,0,5\n2,6,0\n3,8,8"))
        self.assertEqual(rows, [(0, 0, 0, 0), (1, 0, 0, 5),
                                (2, 0, 6, 0), (3, 8, 0, 0)])

    def test_hourly_balance(self):
        for wind in range(21):
            for load in range(21):
                with self.subTest(wind=wind, load=load):
                    row, = match(io.StringIO(HEADER + f"0,{wind},{load}"))
                    _, used, surplus, deficit = row
                    self.assertEqual(used + surplus, wind)
                    self.assertEqual(used + deficit, load)
                    self.assertGreaterEqual(min(used, surplus, deficit), 0)
                    self.assertEqual(surplus * deficit, 0)

    def test_no_carryover(self):
        rows = match(io.StringIO(HEADER + "0,10,0\n1,0,10"))
        self.assertEqual(rows, [(0, 0, 10, 0), (1, 0, 0, 10)])

    def test_invalid_input(self):
        for data in ["", "wrong", HEADER, HEADER + "0,-1,2", HEADER + "0,2,",
                     HEADER + "0,1.5,2", HEADER + "0,1,2,3", HEADER + "1,1,2",
                     HEADER + "0,1,2\n0,1,2", HEADER + "0,1,2\n2,1,2"]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                match(io.StringIO(data))


class StorageTests(unittest.TestCase):
    def test_zero_capacity(self):
        data = HEADER + "0,10,0\n1,0,10"
        rows = match_storage(io.StringIO(data), 0, 0.8, 0.9)
        self.assertEqual(rows, [row + (0, 0, 0, 0) for row in match(io.StringIO(data))])

    def test_full_empty_and_partial(self):
        data = HEADER + "0,0,4\n1,10,1\n2,3,0\n3,1,3\n4,0,8"
        self.assertEqual(match_storage(io.StringIO(data), 5), [
            (0, 0, 0, 4, 0, 0, 0, 0),
            (1, 1, 4, 0, 5, 0, 0, 5),
            (2, 0, 3, 0, 0, 0, 0, 5),
            (3, 1, 0, 0, 0, 2, 0, 3),
            (4, 0, 0, 5, 0, 3, 0, 0),
        ])

    def test_conversion_losses(self):
        data = HEADER + "0,12,0\n1,0,6"
        self.assertEqual(match_storage(io.StringIO(data), 8, 0.8, 0.5), [
            (0, 0, 2, 0, 10, 0, 2, 8),
            (1, 0, 0, 2, 0, 4, 4, 0),
        ])

    def test_invalid_parameters(self):
        for index in range(3):
            for value in [-1, None, True, float("nan"), float("inf")] + ([0, 1.1] if index else []):
                args = [1, 1, 1]
                args[index] = value
                with self.subTest(args=args), self.assertRaises(ValueError):
                    match_storage(io.StringIO(HEADER + "0,0,0"), *args)

    def test_hourly_and_total_balance(self):
        pairs = [(w, d) for w in range(11) for d in range(11)]
        data = HEADER + "".join(f"{i},{w},{d}\n" for i, (w, d) in enumerate(pairs))
        for capacity in (0, 2.5, 17):
            rows = match_storage(io.StringIO(data), capacity, 0.83, 0.91)
            previous = 0
            total = 0
            for hour, used, surplus, deficit, charge, discharge, loss, stored in rows:
                wind, load = pairs[hour]
                self.assertEqual(wind, used + charge + surplus)
                self.assertEqual(load, used + discharge + deficit)
                self.assertEqual(previous + charge, stored + discharge + loss)
                self.assertGreaterEqual(min(used, surplus, deficit, charge, discharge, loss, stored), 0)
                self.assertLessEqual(stored, capacity)
                self.assertEqual(charge * discharge, 0)
                previous = stored
                total += used + discharge + surplus + loss
            self.assertEqual(total + previous, sum(w for w, _ in pairs))

    def test_sample_cli(self):
        for flags, expected in [
            ([], "total,225,75,75"),
            (["--capacity-kwh", "40", "--charge-efficiency", "0.8",
              "--discharge-efficiency", "0.9"], "total,225,5,60.6,70,14.4,15.6,40"),
        ]:
            output = subprocess.check_output(
                [sys.executable, "-B", "wind_match.py", "sample.csv", *flags],
                cwd=Path(__file__).resolve().parent, text=True,
            )
            self.assertEqual(output.splitlines()[-1], expected)
