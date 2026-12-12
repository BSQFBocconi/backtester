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
Reading the file with `pd.read_csv(path, parse_dates=["date"])` handles both formats.

## Where the data comes from

The engine does not download anything: every member gathers data in advance and places the files in `data/` locally.

For now the only supported source to download data from is yfinance. The library allows to gather OHLCV data for all US stock + most european stocks. The smallest time frame allowed is 1m. For more info regarding the data available, time frames, and API limits check [yfinance](https://ranaroussi.github.io/yfinance/) official documentation.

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
