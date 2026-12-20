import io
import unittest

from wind_match import match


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
