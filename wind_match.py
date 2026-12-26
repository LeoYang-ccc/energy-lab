"""Match hourly wind generation to simultaneous demand."""

import argparse
import csv
import sys
from fractions import Fraction


def match(source):
    reader = csv.reader(source, strict=True)
    if next(reader, None) != ["hour", "wind_kw", "load_kw"]:
        raise ValueError("expected header hour,wind_kw,load_kw")
    results = []
    for hour, row in enumerate(reader):
        if len(row) != 3 or not all(x.isascii() and x.isdecimal() for x in row):
            raise ValueError(f"line {reader.line_num}: expected three unsigned integers")
        index, wind, load = map(int, row)
        if index != hour:
            raise ValueError(f"line {reader.line_num}: expected hour {hour}")
        used = min(wind, load)
        results.append((hour, used, wind - used, load - used))
    if not results:
        raise ValueError("no hourly data")
    return results


def match_storage(source, capacity_kwh, charge_efficiency=1, discharge_efficiency=1,
                  *, initial_kwh=0, max_charge_kw=None, max_discharge_kw=None):
    """Return hourly flows and end-of-hour stored energy, starting with initial_kwh stored."""
    try:
        capacity, eta_in, eta_out = (
            Fraction(str(value))
            for value in (capacity_kwh, charge_efficiency, discharge_efficiency)
        )
        stored = Fraction(str(initial_kwh))
        charge_limit = None if max_charge_kw is None else Fraction(str(max_charge_kw))
        discharge_limit = None if max_discharge_kw is None else Fraction(str(max_discharge_kw))
    except (ValueError, ZeroDivisionError) as error:
        raise ValueError("storage parameters must be finite numbers") from error
    if any(limit is not None and limit < 0 for limit in (charge_limit, discharge_limit)):
        raise ValueError("power limits must be nonnegative")
    if capacity < 0:
        raise ValueError("capacity must be nonnegative")
    if not (0 < eta_in <= 1 and 0 < eta_out <= 1):
        raise ValueError("efficiencies must be in (0, 1]")

    if not 0 <= stored <= capacity:
        raise ValueError("initial energy must be between zero and capacity")

    results = []
    for hour, used, surplus, deficit in match(source):
        # Both charge and discharge are measured outside the battery.
        charge = min(surplus, (capacity - stored) / eta_in)
        discharge = min(deficit, stored * eta_out)
        # AC power (kW) times one hour gives the energy limit in kWh.
        if charge_limit is not None:
            charge = min(charge, charge_limit)
        if discharge_limit is not None:
            discharge = min(discharge, discharge_limit)
        added = charge * eta_in
        withdrawn = discharge / eta_out
        stored += added - withdrawn
        loss = (charge - added) + (withdrawn - discharge)
        results.append((hour, used, surplus - charge, deficit - discharge,
                        charge, discharge, loss, stored))
    return results


def summarize(rows):
    """Sum flows but carry only the last end-of-hour inventory."""
    totals = [sum(col) for col in list(zip(*rows))[1:]]
    if len(rows[0]) == 8:
        totals[-1] = rows[-1][-1]
    return totals


def csv_number(value):
    return value.numerator if value.denominator == 1 else format(float(value), ".12g")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_csv")
    parser.add_argument("--capacity-kwh", type=float, help="enable storage")
    parser.add_argument("--initial-kwh", help="energy already stored in kWh (default: 0)")
    parser.add_argument("--exact-stored-kwh", action="store_true",
                        help="write stored_kwh as an integer or fraction for --initial-kwh")
    parser.add_argument("--charge-efficiency", type=float)
    parser.add_argument("--discharge-efficiency", type=float)
    parser.add_argument("--max-charge-kw", type=float, help="AC input limit in kW")
    parser.add_argument("--max-discharge-kw", type=float, help="AC output limit in kW")
    args = parser.parse_args()
    storage = args.capacity_kwh is not None
    efficiencies = (args.charge_efficiency, args.discharge_efficiency)
    limits = (args.max_charge_kw, args.max_discharge_kw)
    options = efficiencies + limits + (args.initial_kwh,)
    if not storage and (args.exact_stored_kwh or any(value is not None for value in options)):
        parser.error("storage options require --capacity-kwh")
    try:
        with open(args.input_csv, encoding="utf-8-sig", newline="") as source:
            if storage:
                factors = [1 if value is None else value for value in efficiencies]
                rows = match_storage(source, args.capacity_kwh, *factors,
                                     initial_kwh=0 if args.initial_kwh is None else args.initial_kwh,
                                     max_charge_kw=args.max_charge_kw,
                                     max_discharge_kw=args.max_discharge_kw)
            else:
                rows = match(source)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))

    writer = csv.writer(sys.stdout, lineterminator="\n")
    header = ["hour", "used_kwh", "surplus_kwh", "deficit_kwh"]
    if storage:
        header.extend(["charge_kwh", "discharge_kwh", "loss_kwh", "stored_kwh"])
    writer.writerow(header)

    def format_row(values):
        if args.exact_stored_kwh:
            return [*map(csv_number, values[:-1]), str(values[-1])]
        return list(map(csv_number, values))

    writer.writerows(format_row(row) for row in rows)
    writer.writerow(["total", *format_row(summarize(rows))])


if __name__ == "__main__":
    main()
