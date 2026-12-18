"""Data loading.

Reads pre-gathered OHLCV files (CSV / Parquet), validates their columns,
and serves bars to the engine one at a time. Strategies can only access
past bars through this module (no look-ahead).
"""

from .fetch import fetch_bars
from .clean import clean_csv

__all__ = ["fetch_bars", "clean_csv"]