import csv
import io
import subprocess
import sys
import unittest
from fractions import Fraction
from pathlib import Path

from wind_match import match, match_storage, summarize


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
    def test_initial_empty_and_full(self):
        data = HEADER + "0,4,0\n1,0,6"
        self.assertEqual(match_storage(io.StringIO(data), 4, initial_kwh=0),
                         match_storage(io.StringIO(data), 4))
        self.assertEqual(match_storage(io.StringIO(data), 4, initial_kwh=4), [
            (0, 0, 4, 0, 0, 0, 0, 4),
            (1, 0, 0, 2, 0, 4, 0, 0),
        ])

    def test_invalid_initial_energy(self):
        for value in (-0.1, 4.01, True, None, "bad", "nan", "inf", "-inf"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                match_storage(io.StringIO(HEADER + "0,0,0"), 4, initial_kwh=value)
        with self.assertRaises(ValueError):
            match_storage(io.StringIO(HEADER + "0,0,0"), 0, initial_kwh=1)

    def test_split_at_midnight(self):
        def run(pairs, initial):
            data = HEADER + "".join(f"{i},{w},{d}\n" for i, (w, d) in enumerate(pairs))
            return match_storage(io.StringIO(data), 10, 0.8, 0.9, initial_kwh=initial,
                                 max_charge_kw=5, max_discharge_kw=2)

        pairs = [(1, 1)] * 22 + [(9, 0), (0, 6), (0, 5), (7, 1)]
        whole = run(pairs, 2)
        first = run(pairs[:24], 2)
        second = run(pairs[24:], first[-1][-1])
        self.assertEqual([row[1:] for row in first + second], [row[1:] for row in whole])
        a, b = summarize(first), summarize(second)
        combined = [x + y for x, y in zip(a[:-1], b[:-1])] + [b[-1]]
        self.assertEqual(combined, summarize(whole))
        used, surplus, deficit, charge, discharge, loss, final = combined
        self.assertEqual((charge, discharge), (10, 4))
        self.assertEqual(sum(w for w, _ in pairs), used + surplus + charge)
        self.assertEqual(2 + charge, discharge + loss + final)
        self.assertEqual(sum(d for _, d in pairs), used + discharge + deficit)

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

    def test_zero_power_in_each_direction(self):
        data = HEADER + "0,10,0\n1,0,10"
        blocked = match_storage(io.StringIO(data), 10, max_charge_kw=0)
        self.assertEqual(blocked, [row + (0, 0, 0, 0) for row in match(io.StringIO(data))])
        held = match_storage(io.StringIO(data), 10, max_discharge_kw=0)
        self.assertEqual(held[-1], (1, 0, 0, 10, 0, 0, 0, 10))

    def test_ac_limits_with_capacity_and_losses(self):
        data = HEADER + "0,10,0\n1,10,0\n2,0,8\n3,0,8"
        rows = match_storage(io.StringIO(data), 6, 0.8, 0.5,
                             max_charge_kw=5, max_discharge_kw=2)
        self.assertEqual(rows, [
            (0, 0, 5, 0, 5, 0, 1, 4),
            (1, 0, 7.5, 0, 2.5, 0, 0.5, 6),
            (2, 0, 0, 6, 0, 2, 2, 2),
            (3, 0, 0, 7, 0, 1, 1, 0),
        ])

    def test_invalid_power_limits(self):
        for key in ("max_charge_kw", "max_discharge_kw"):
            for value in (-0.1, True, float("nan"), float("inf"), "bad"):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    match_storage(io.StringIO(HEADER + "0,0,0"), 1, **{key: value})

    def test_storage_options_require_capacity(self):
        for flags in (["--max-charge-kw", "0"], ["--max-discharge-kw", "0"],
                      ["--initial-kwh", "0"], ["--exact-stored-kwh"]):
            result = subprocess.run(
                [sys.executable, "-B", "wind_match.py", "sample.csv", *flags],
                cwd=Path(__file__).resolve().parent, text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("--capacity-kwh", result.stderr.splitlines()[-1])
            self.assertEqual(result.stdout, "")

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
        for capacity, limits in [(0, {}), (2.5, {}), (17, {}),
                                 (17, dict(max_charge_kw=1.5, max_discharge_kw=0.75))]:
            rows = match_storage(io.StringIO(data), capacity, 0.83, 0.91, **limits)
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
                if limits:
                    self.assertLessEqual(charge, limits["max_charge_kw"])
                    self.assertLessEqual(discharge, limits["max_discharge_kw"])
                previous = stored
                total += used + discharge + surplus + loss
            self.assertEqual(total + previous, sum(w for w, _ in pairs))

    def sample_rows(self, *flags):
        output = subprocess.check_output(
            [sys.executable, "-B", "wind_match.py", "sample.csv", *flags],
            cwd=Path(__file__).resolve().parent, text=True,
        )
        return list(csv.reader(io.StringIO(output)))

    def test_exact_full_capacity_cli(self):
        capacity = "1.234567890126789"
        flags = ("--capacity-kwh", capacity)
        rounded = self.sample_rows(*flags)
        exact = self.sample_rows(*flags, "--exact-stored-kwh")
        self.assertEqual(rounded[0], exact[0])
        self.assertEqual([r[:-1] for r in rounded], [r[:-1] for r in exact])
        self.assertGreater(Fraction(rounded[-1][-1]), Fraction(capacity))
        closing = exact[-1][-1]
        self.assertEqual(Fraction(closing), Fraction(capacity))
        self.assertEqual(exact[-2][-1], closing)
        resumed = self.sample_rows(*flags, "--initial-kwh", closing, "--exact-stored-kwh")
        self.assertEqual(resumed[1][-1], closing)

    def test_exact_cli_continuation(self):
        flags = ("--capacity-kwh", "200", "--max-charge-kw", "0",
                 "--discharge-efficiency", "0.9", "--exact-stored-kwh")
        first = self.sample_rows(*flags, "--initial-kwh", "200")
        self.assertEqual(first[-1][-1], "350/3")
        second = self.sample_rows(*flags, "--initial-kwh", first[-1][-1])
        self.assertEqual(second[-1][-1], "100/3")

        sample = Path(__file__).with_name("sample.csv").read_text(encoding="utf-8")
        pairs = [line.split(",", 1)[1] for line in sample.splitlines()[1:]]
        data = HEADER + "".join(f"{i},{pair}\n" for i, pair in enumerate(pairs * 2))
        continuous = match_storage(io.StringIO(data), 200, discharge_efficiency=0.9,
                                   initial_kwh=200, max_charge_kw=0)
        split = first[1:-1] + second[1:-1]
        self.assertEqual([Fraction(r[-1]) for r in split], [r[-1] for r in continuous])
        self.assertEqual(200, sum(r[5] + r[6] for r in continuous) + Fraction(second[-1][-1]))

    def test_sample_cli(self):
        for flags, expected in [
            ([], "total,225,75,75"),
            (["--capacity-kwh", "40", "--initial-kwh", "40"], "total,225,35,35,40,40,0,40"),
            (["--capacity-kwh", "40", "--charge-efficiency", "0.8",
              "--discharge-efficiency", "0.9"], "total,225,5,60.6,70,14.4,15.6,40"),
            (["--capacity-kwh", "40", "--charge-efficiency", "0.8",
              "--discharge-efficiency", "0.9", "--max-charge-kw", "10",
              "--max-discharge-kw", "5"], "total,225,45,67.8,30,7.2,6.8,16"),
        ]:
            output = subprocess.check_output(
                [sys.executable, "-B", "wind_match.py", "sample.csv", *flags],
                cwd=Path(__file__).resolve().parent, text=True,
            )
            self.assertEqual(output.splitlines()[-1], expected)
