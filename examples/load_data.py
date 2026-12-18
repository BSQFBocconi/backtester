from bsqf_backtester import load_csv

path = "data/MSFT.csv" # a file saved by fetch_bars (run fetch_data.py first) or cleaned with clean_csv

bars = load_csv(path)

print(bars.head())
