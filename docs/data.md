# Data

## Format

Data files go in the `data/` folder. They are **not** committed to git.

Each file contains OHLCV bars for one instrument, sorted by date:

| column   | type     | description   |
| -------- | -------- | ------------- |
| `date`   | datetime | bar timestamp |
| `open`   | float    | opening price |
| `high`   | float    | highest price |
| `low`    | float    | lowest price  |
| `close`  | float    | closing price |
| `volume` | float    | traded volume |

The `date` column format depends on the bar interval:

- daily and above (`1d`, `5d`, `1wk`, `1mo`, `3mo`): `YYYY-MM-DD`
- intraday (`1m` … `90m`, `1h`): `YYYY-MM-DD HH:MM:SS`

Timestamps are in the exchange's local time, with no timezone attached.
Load the files with `load_csv` or `load_parquet` (see [Loading data](#loading-data)), which also check that they follow this format.

## Where the data comes from

The engine does not download anything: every member gathers data in advance and places the files in `data/` locally.

For now the only supported source to download data from is yfinance (see [Fetching data](#fetching-data)). Files from any other source have to be cleaned first (see [Bring your own data](#bring-your-own-data)). The library allows to gather OHLCV data for all US stock + most european stocks. The smallest time frame allowed is 1m. For more info regarding the data available, time frames, and API limits check [yfinance](https://ranaroussi.github.io/yfinance/) official documentation.

In the future we plan to add sources that also provide the volumes for the asset, taken from the order book.
Moreover, we plan to add the possibility of generating synthetic data that follows a precise distribution(more details on this in the future).

## What not to commit

The contents of `data/` are git-ignored. Never commit data files, in particular:

- **licensed or proprietary data** (exports from Bloomberg, Refinitiv/LSEG, FactSet or university databases): their licenses do not allow redistribution;
- **large files**: keep the repository light and document where to get the data instead.

Commit the code that fetches or processes the data, not the data itself.

## Fetching data

Use `fetch_bars` from `bsqf_backtester.data.fetch` to download bars from yfinance into `data/`:

    fetch_bars(ticker="MSFT", start="2025-01-01", end="2026-01-01", interval="1d")

- `start` and `end` are always written as `YYYY-MM-DD`, whatever interval you pick, including intraday ones like `1m` or `1h`.
- `end` is exclusive: data stops the day before `end`, so `start` must be strictly before `end`.
- Neither date can be in the future.
- Intraday intervals only go back a limited time (Yahoo's limits, checked December 2026):
  - `1m`: last 30 days, at most 7 days per request
  - `2m`–`90m`: last 60 days
  - `60m` / `1h`: last 730 days

## Bring your own data

Files downloaded with `fetch_bars` are already in the format above. For any other CSV (Excel, Bloomberg or university database exports), use `clean_csv` from `bsqf_backtester.data.clean` to convert it (for Parquet files, see [Parquet files](#parquet-files)):

    clean_csv("downloads/aapl_raw.csv", "data/AAPL.csv")

It reads the first file, saves the cleaned version in the second, and returns the path of the cleaned file. The original is never modified, but if the output file already exists it is replaced.

### Arguments

| argument      | default        | description                                                  |
| ------------- | -------------- | ------------------------------------------------------------ |
| `path`        | required       | file to clean                                                |
| `out_path`    | required       | where to save the cleaned file, must be different from `path` and end with `.csv` |
| `decimal`     | `"."`          | decimal separator                                            |
| `separator`   | `","`          | character between the columns                                |
| `thousands`   | `None`         | thousands separator, if the numbers have one                 |
| `date_format` | year first     | format of the dates, e.g. `"%d/%m/%Y"` for `31/01/2024`      |

For example, for a European file with rows like `05/01/2024;1.000,50;...`:

    clean_csv("downloads/eni_raw.csv", "data/ENI.csv",
              decimal=",", separator=";", thousands=".", date_format="%d/%m/%Y")

**Number and date formats are never guessed.** `1.234` is 1234 in a European file and 1.234 in a US one, and `05/01/2024` can be the 5th of January or the 1st of May: the file alone can't tell which. With the wrong `decimal` or `thousands`, prices can be wrong by a factor of 1000 without any error, so always compare a few rows with the original.

### What it does

The steps are applied in this order.

**1. Format**

| problem in the file                                        | what happens                                   |
| ---------------------------------------------------------- | ---------------------------------------------- |
| column names with different capitalisation or extra spaces | renamed (`Close` → `close`)                    |
| the same column appears twice after renaming               | `ValueError`                                   |
| a required column is missing                               | `ValueError` with the names of the missing ones |
| extra columns (`Adj Close`, `Dividends`, ...)              | removed                                        |
| numbers stored as text                                     | converted to floats                            |
| dates in a different format                                | converted, using `date_format`                 |
| no date matches the format                                 | `ValueError`                                   |
| dates with a UTC offset (`09:30:00-05:00`)                 | offset removed, the time is not converted      |
| missing values, or values that can't be read               | the row is removed                             |

- Columns with a different name (e.g. `Last Price` instead of `close`) are not recognised: rename them before using `clean_csv`.
- As times are not converted, a file in UTC stays in UTC. Convert it to the exchange's local time first.
- Missing values are never filled in. Using a later row to fill an earlier one would be look-ahead.

**2. Impossible values**

A row is removed if it has:

- `high` lower than `low`
- `open` or `close` outside of the `low`–`high` range
- a price that is zero or negative
- a negative volume
- an infinite value

Adjusted prices can end up slightly outside of the range due to rounding, so relative differences up to 0.0001% are accepted. A volume of zero is also accepted, as a bar can have no trades.

**3. Duplicates and order**

If a date appears more than once, only the first valid row is kept. The rows are then sorted from oldest to newest.

If there are no rows left at the end, a `ValueError` is raised and nothing is saved. This usually means that `decimal`, `separator` or `thousands` is wrong.

### The report

Everything that was changed is printed. For example:

    The following changes have been applied:
    The column's name Close was changed to close!
    The column Adj Close was removed as it is not one of the permitted columns!
    5 date(s) are not in the format YYYY-MM-DD, they were converted
    'volume' has 1 missing value(s)
    Removed 1 rows with missing values
    1 row(s) with high below low: ['2024-01-09']
    Removed 1 row(s) with impossible values
    1 row(s) with a duplicate date (an earlier row has the same date): ['2024-01-08'], they were removed
    The rows were sorted by date, from oldest to newest

If nothing had to be changed, nothing is printed.

### Parquet files

For Parquet files use `clean_parquet`, which does the same steps and saves the result as Parquet:

    clean_parquet("downloads/aapl_raw.parquet", "data/AAPL.parquet")

| argument      | default    | description                                                       |
| ------------- | ---------- | ----------------------------------------------------------------- |
| `path`        | required   | file to clean                                                     |
| `out_path`    | required   | where to save the cleaned file, must be different from `path` and end with `.parquet` |
| `date_format` | year first | only needed if the dates are stored as text in another format     |

There is no `decimal`, `separator` or `thousands`: Parquet stores numbers as numbers, so they can't be misread. Two things are specific to Parquet:

- if the dates were saved as the index (for example a yfinance dataset saved with `to_parquet()`), they are moved back to a `date` column
- dates saved with a timezone have it removed, and the local time is kept, as for a CSV

### What it does not check

`clean_csv` and `clean_parquet` do not look for values that are suspicious but possible: outliers (a price that jumps and comes straight back), gaps in the dates, and stock splits that were not adjusted for. Check for these yourself before running a backtest: an unadjusted 2:1 split, for example, looks like a 50% loss in one bar.

## Loading data

Use `load_csv` or `load_parquet` to read a file into the format the engine works with:

    from bsqf_backtester import fetch_bars, clean_csv, load_csv

    # yfinance data
    path = fetch_bars("MSFT", "2025-01-01", "2026-01-01")
    data = load_csv(path)

    # your own file: clean it once, then load it whenever you need it
    clean_csv("downloads/eni_raw.csv", "data/ENI.csv", decimal=",", separator=";", thousands=".", date_format="%d/%m/%Y")
    data = load_csv("data/ENI.csv")

Both return a `pandas.DataFrame` with:

- the columns `date, open, high, low, close, volume`, in this order. Any other column in the file is ignored
- `date` as a datetime with no timezone, the other columns as floats
- the rows sorted from oldest to newest, one row per bar
- the index `0, 1, 2, ...` (`date` is a normal column, not the index)

### Loading never cleans

The file is checked, never changed. Files saved by `fetch_bars`, `clean_csv` or `clean_parquet` always pass: the checks are the same ones `clean_csv` uses to decide what to fix. If something is wrong, a single error lists every problem found and says what to do:

    data/AAPL.csv has the following problems:
    1 value(s) in 'volume' are not valid numbers: ['abc']
    'volume' has 1 missing value(s)
    1 row(s) with a price that is zero or negative: ['2024-01-05']
    1 row(s) with a duplicate date (an earlier row has the same date): ['2024-01-05']
    The rows are not sorted by date, from oldest to newest
    Run clean_csv on the file first, then load the cleaned one

| problem                                                                   | error                                                                  |
| ------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| the file doesn't exist                                                    | `FileNotFoundError` with the full path                                 |
| the path is a folder                                                      | `IsADirectoryError`                                                    |
| wrong extension                                                           | `ValueError`, suggesting `load_csv` or `load_parquet` if one fits      |
| empty file, or no rows                                                    | `ValueError`                                                           |
| column names with different capitalisation or extra spaces                | `ValueError`: clean the file                                           |
| a required column is missing                                              | `ValueError` naming it: rename or add it in the file                   |
| a CSV read as a single column                                             | `ValueError`: the separator is not `,`, use `clean_csv` with `separator` |
| numbers or dates that can't be read, dates with a timezone or not written as `YYYY-MM-DD` | `ValueError`: clean the file. If no date can be read, it also suggests `date_format` |
| missing or [impossible](#what-it-does) values                             | `ValueError`: clean the file                                           |
| duplicate dates, or rows not sorted                                       | `ValueError`: clean the file                                           |

"Clean the file" means `clean_csv` for a CSV and `clean_parquet` for a Parquet file. Like the cleaning functions, the loaders don't look for values that are suspicious but possible (see [What it does not check](#what-it-does-not-check)).
