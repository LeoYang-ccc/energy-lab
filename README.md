# Energy Lab

How much wind energy can serve demand in the same hour? The six synthetic
hours in `sample.csv` have 300 kWh of wind and 300 kWh of demand. Only
225 kWh coincide. The remaining 75 kWh of surplus occur at different
times from the 75 kWh shortfall.

Run from the repository root with Python 3.10+ (standard library only).

```sh
python wind_match.py sample.csv
python -m unittest -v
```

The final CSV line should be `total,225,75,75`.

## Input and calculation

Use a UTF-8 CSV with the exact header `hour,wind_kw,load_kw`. Start at
hour 0 and advance by one per row. Both powers are nonnegative integer
hourly averages in kW. Each interval lasts one hour, so multiplying by
1 h gives the same numerical value in kWh. Invalid input exits with an
error before any results are printed.

For each hour, `used_kwh` is the smaller of wind energy and demand.
Subtract it from wind to get `surplus_kwh` and from demand to get
`deficit_kwh`. The default model assumes no storage or losses and ignores
within-hour variation. It does not assign surplus to export or curtailment.

## Shift surplus to later hours

Run the same synthetic series with a 40 kWh battery.

```sh
python wind_match.py sample.csv --capacity-kwh 40 --charge-efficiency 0.8 --discharge-efficiency 0.9
```

The final row is `total,225,5,60.6,70,14.4,15.6,40`. Direct use stays
at 225 kWh. Hour 0 puts 16 kWh into storage from 20 kWh of surplus.
Hour 2 delivers 14.4 kWh to demand, leaving 5.6 kWh unmet that hour.
The battery ends full because the last two hours have surplus and no
later demand. Of 300 kWh generated, 239.4 serve demand, 5 remain surplus,
15.6 are lost and 40 remain stored.

In Python, call `match_storage(source, capacity_kwh, charge_efficiency=1,
discharge_efficiency=1, *, initial_kwh=0, max_charge_kw=None, max_discharge_kw=None)` with the same CSV stream as `match(source)`.
Capacity must be finite and nonnegative. Each efficiency must be in
(0, 1] and defaults to 1. Zero capacity preserves the original flows
and adds four zero columns. Omit all storage options for the original CSV.

By default the battery starts empty. Each hour, after direct use (`used_kwh`),
charge from surplus up to free capacity divided by charge efficiency,
or deliver up to stored energy times discharge efficiency to meet a
shortfall. Surplus and deficit columns show what remains. Extra columns
are in this order.

- `charge_kwh` is wind sent to the battery before losses.
- `discharge_kwh` is energy delivered to demand after losses.
- `loss_kwh` includes both conversion losses.
- `stored_kwh` is end-of-hour energy. The total row reports final storage.

Each hour satisfies `previous storage + charge = stored + discharge + loss`.
Calculations use fractions. By default, noninteger CSV values are rounded to 12
significant digits. The model ignores self-discharge,
degradation and any target for final storage.

## Limit charging and discharging independently

Repeat the 40 kWh example with a 10 kW AC input limit before charging
losses and a 5 kW AC output limit after discharge losses.

```sh
python wind_match.py sample.csv --capacity-kwh 40 --charge-efficiency 0.8 --discharge-efficiency 0.9 --max-charge-kw 10 --max-discharge-kw 5
```

Each limit multiplies by 1 h to cap the corresponding hourly energy
alongside the capacity and efficiency constraints. Both flags require
`--capacity-kwh`. Each accepts a finite nonnegative value. Zero blocks
that direction. Omit either flag (Python default `None`) to leave that
direction unlimited by power.

The final row is `total,225,45,67.8,30,7.2,6.8,16`. Hour 0 stores
8 kWh. Hours 2 and 3 deliver 5 and 2.2 kWh respectively. Compared with
the unlimited example, unmet demand rises from 60.6 to 67.8 kWh and
final storage falls from 40 to 16 kWh.

## Carry stored energy across midnight

Use `--initial-kwh` with `--capacity-kwh` or pass `initial_kwh` in Python.
The initial energy must be finite and between zero and capacity, inclusive.
It is already inside the battery, so charging losses have already occurred.
Restart the hour index at zero for each input file.

For example, simulate the last hour of one day and the first hour of the
next. Run this Python snippet from the repository root.

```python
from io import StringIO
from wind_match import match_storage

header = "hour,wind_kw,load_kw\n"
settings = dict(capacity_kwh=40, charge_efficiency=0.8, discharge_efficiency=0.9)
evening = match_storage(StringIO(header + "0,20,0"), **settings)
morning = match_storage(StringIO(header + "0,0,18"), initial_kwh=evening[-1][-1], **settings)
print(evening[-1][-1], *map(float, morning[0][1:]))
```

Expected output is `16 0.0 0.0 3.6 0.0 14.4 1.6 0.0`. The second
period has zero wind. Its 16 kWh opening inventory serves 14.4 kWh of
demand and loses 1.6 kWh in conversion, leaving 3.6 kWh unmet.

For each period, wind equals direct use plus surplus plus charge.
Opening inventory plus charge equals discharge plus losses plus closing
inventory. When combining periods, add the six flow columns and keep
only the last closing inventory. In Python, pass the closing value directly
as above.

For exact CLI continuation, add `--exact-stored-kwh` and copy the final
`stored_kwh` field verbatim into the next run's `--initial-kwh`. This
option requires `--capacity-kwh`. It writes hourly and final storage as
integers or fractions, keeping the same columns and flow rounding.
Default CSV rounding can put a full battery slightly above capacity.

For example, run the sample twice with charging disabled and 90% discharge
efficiency. Each period delivers 75 kWh and draws 250/3 kWh from storage.

```sh
python wind_match.py sample.csv --capacity-kwh 200 --max-charge-kw 0 --discharge-efficiency 0.9 --initial-kwh 200 --exact-stored-kwh
python wind_match.py sample.csv --capacity-kwh 200 --max-charge-kw 0 --discharge-efficiency 0.9 --initial-kwh 350/3 --exact-stored-kwh
```

The first period ends at `350/3` kWh and the second at `100/3` kWh.
Keep the fraction as text when transferring it between runs.

AI coding tools assisted with implementation, tests and documentation.
All sample values are invented for this example.
