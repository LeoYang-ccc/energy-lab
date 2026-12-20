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
`deficit_kwh`. The model assumes no storage or losses and ignores
within-hour variation. It does not assign surplus to export or curtailment.

AI coding tools assisted with implementation, tests and documentation.
All sample values are invented for this example.
