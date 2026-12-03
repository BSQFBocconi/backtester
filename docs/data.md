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
