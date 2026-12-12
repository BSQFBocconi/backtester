from bsqf_backtester.data.fetch import fetch_bars
from pathlib import Path
import pandas as pd 

ticker = "MSFT"
start = "2025-01-01" # both start and end should follow the schema YYYY-MM-DD
end = "2026-01-01"
interval = "1d" # the intervals available are: 1m, 2m, 5m, 15m, 30m, 60m, 90m, 1h, 1d, 5d, 1wk, 1mo, 3mo

data_dir = fetch_bars(ticker=ticker, start=start, end=end, interval=interval)

bars = pd.read_csv(data_dir)

print(bars.head())

