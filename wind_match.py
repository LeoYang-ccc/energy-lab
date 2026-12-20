"""Match hourly wind generation to simultaneous demand."""

import argparse
import csv
import sys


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_csv")
    args = parser.parse_args()
    try:
        with open(args.input_csv, encoding="utf-8-sig", newline="") as source:
            rows = match(source)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))

    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["hour", "used_kwh", "surplus_kwh", "deficit_kwh"])
    writer.writerows(rows)
    writer.writerow(["total", *(sum(col) for col in list(zip(*rows))[1:])])


if __name__ == "__main__":
    main()
