from datetime import date, timedelta
import pandas as pd
import pytest

from bsqf_backtester.data import fetch
from bsqf_backtester.data.fetch import fetch_bars
from bsqf_backtester.data.fetch import is_valid_date, is_valid_interval, valid_start_end, valid_request_window, validate_ticker

# TESTS CREATED IN 2026


def days_ago(n):
    """The date n days before today, as a "YYYY-MM-DD" string."""
    return (date.today() - timedelta(days=n)).isoformat()


# --- is_valid_date --------------------------------------------------------

@pytest.mark.parametrize("d", ["2022-01-01", "2004-02-29", date.today().isoformat(), "2000-02-29"])
def test_valid_dates(d): 
    is_valid_date(d)

@pytest.mark.parametrize("d", ["1900-02-29", "2024-11-00", "2024-00-15", "2024-1-01", "YYYY-MM-DD", "2022/01/01", "2024-13-01", "2023-02-29", "2024-11-31", (date.today() + timedelta(days=1)).isoformat(), (date.today() + timedelta(days=40)).isoformat()])
def test_invalid_dates(d):
    with pytest.raises(ValueError):
        is_valid_date(d)

@pytest.mark.parametrize("d", ["YYYY-MM-DD", "2024-ab-01", "2024-01-0x"])
def test_dates_with_letters(d):
    with pytest.raises(ValueError, match="digits"):
        is_valid_date(d)


# --- valid_start_end ------------------------------------------------------

@pytest.mark.parametrize("start, end", [
    ("2024-06-10", "2024-06-11"),   # one day apart
    ("2024-01-31", "2024-02-01"),   # across months
    ("2023-12-31", "2024-01-01"),   # across years
    ("2024-06-20", "2024-07-05"),   # start has the bigger day, but an earlier month
    ("2023-11-20", "2024-02-05"),   # start has the bigger month, but an earlier year
])
def test_valid_start_end(start, end):
    valid_start_end(start, end)

@pytest.mark.parametrize("start, end", [
    ("2024-06-10", "2024-06-10"),   # same day (end is exclusive, so nothing to fetch)
    ("2024-06-11", "2024-06-10"),   # start one day later
    ("2024-07-01", "2024-06-30"),   # start one month later
    ("2025-01-01", "2024-12-31"),   # start one year later
    ("2024-02-30", "2024-03-10"),   # start is not a real date
    ("2024-03-01", days_ago(-1)),   # end is in the future
])
def test_invalid_start_end(start, end):
    with pytest.raises(ValueError):
        valid_start_end(start, end)


# --- is_valid_interval ----------------------------------------------------

@pytest.mark.parametrize("interval", ["1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "1d", "5d", "1wk", "1mo", "3mo"])
def test_valid_intervals(interval):
    is_valid_interval(interval)

@pytest.mark.parametrize("interval", ["2h", "1D", "1M", "1 d", "", "daily"])
def test_invalid_intervals(interval):
    with pytest.raises(ValueError):
        is_valid_interval(interval)


# --- valid_request_window -------------------------------------------------
# Yahoo only keeps short intervals for a limited time, so test right at each limit.

@pytest.mark.parametrize("interval, start, end", [
    ("1m", days_ago(29), days_ago(28)),     # 1m: up to 29 days back is fine
    ("1m", days_ago(8), days_ago(1)),       # 1m: a span of exactly 7 days is fine
    ("5m", days_ago(59), days_ago(1)),      # minutes: up to 59 days back is fine
    ("1h", days_ago(729), days_ago(1)),     # hours: up to 729 days back is fine
    ("1d", "2000-01-03", days_ago(1)),      # daily: no limit
    ("1wk", "2000-01-03", days_ago(1)),     # weekly: no limit
])
def test_valid_request_window(interval, start, end):
    valid_request_window(interval, start, end)

@pytest.mark.parametrize("interval, start, end", [
    ("1m", days_ago(30), days_ago(29)),     # 1m: 30 days back is too old
    ("1m", days_ago(8), days_ago(0)),       # 1m: a span of 8 days is too long
    ("2m", days_ago(60), days_ago(1)),      # minutes: 60 days back is too old
    ("5m", days_ago(60), days_ago(1)),
    ("15m", days_ago(60), days_ago(1)),
    ("30m", days_ago(60), days_ago(1)),
    ("90m", days_ago(60), days_ago(1)),
    ("60m", days_ago(730), days_ago(1)),    # hours: 730 days back is too old
    ("1h", days_ago(730), days_ago(1)),
])
def test_invalid_request_window(interval, start, end):
    with pytest.raises(ValueError):
        valid_request_window(interval, start, end)


# --- fake Yahoo ------------------------------------------------------------
# validate_ticker and fetch_bars call Yahoo. In tests we swap Yahoo for these
# fakes, so the tests are fast, work offline and always get the same answer.

class FakeSearch:
    """Stands in for yf.Search: it only knows AAPL and AAPU, and finds nothing for "ZZZZ"."""
    def __init__(self, query, max_results=10):
        if query == "ZZZZ":
            self.quotes = []
        else:
            self.quotes = [{"symbol": "AAPL"}, {"symbol": "AAPU"}]

class FakeTicker:
    """Stands in for yf.Ticker: returns 3 bars the way Yahoo does
    (capitalised columns, an extra Dividends column, a timezone, newest bar first)."""
    def __init__(self, ticker):
        pass

    def history(self, **kwargs):
        dates = pd.to_datetime(["2024-01-05", "2024-01-04", "2024-01-03"]).tz_localize("America/New_York")
        return pd.DataFrame({
            "Open": [3, 2, 1],
            "High": [3, 2, 1],
            "Low": [3, 2, 1],
            "Close": [3, 2, 1],
            "Volume": [300, 200, 100],
            "Dividends": [0, 0, 0],
        }, index=dates)

class EmptyTicker:
    """Stands in for yf.Ticker when Yahoo has no data for the request."""
    def __init__(self, ticker):
        pass

    def history(self, **kwargs):
        return pd.DataFrame()

def broken_yahoo(*args, **kwargs):
    """Stands in for Yahoo when the internet is down."""
    raise OSError("no internet")

@pytest.fixture
def fake_yahoo(monkeypatch):
    """Use the fakes instead of the real Yahoo for one test."""
    monkeypatch.setattr(fetch.yf, "Search", FakeSearch)
    monkeypatch.setattr(fetch.yf, "Ticker", FakeTicker)

@pytest.fixture
def no_yahoo(monkeypatch):
    """Fail the test if Yahoo is called at all: the inputs must be checked first."""
    def fail(*args, **kwargs):
        pytest.fail("Yahoo was called before the inputs were checked")
    monkeypatch.setattr(fetch.yf, "Search", fail)
    monkeypatch.setattr(fetch.yf, "Ticker", fail)


# --- validate_ticker ------------------------------------------------------

@pytest.mark.parametrize("ticker", ["AAPL", "aapl", " AAPL ", "aApL"])
def test_valid_ticker_is_cleaned_up(fake_yahoo, ticker):
    assert validate_ticker(ticker) == "AAPL"

def test_unknown_ticker_suggests_alternatives(fake_yahoo):
    with pytest.raises(ValueError, match="Did you mean: AAPL, AAPU"):
        validate_ticker("AAP")

def test_unknown_ticker_with_no_suggestions(fake_yahoo):
    with pytest.raises(ValueError, match="not found"):
        validate_ticker("ZZZZ")

def test_ticker_check_without_internet(monkeypatch):
    monkeypatch.setattr(fetch.yf, "Search", broken_yahoo)
    with pytest.raises(ConnectionError):
        validate_ticker("AAPL")


# --- fetch_bars -----------------------------------------------------------

@pytest.mark.parametrize("ticker, start, end, interval, data_dir", [
    (123, "2024-01-02", "2024-01-10", "1d", "data"),            # ticker is a number
    (None, "2024-01-02", "2024-01-10", "1d", "data"),           # ticker is missing
    ("AAPL", date(2024, 1, 2), "2024-01-10", "1d", "data"),     # start is a date, not a string
    ("AAPL", "2024-01-02", 20240110, "1d", "data"),             # end is a number
    ("AAPL", "2024-01-02", "2024-01-10", 1, "data"),            # interval is a number
    ("AAPL", "2024-01-02", "2024-01-10", "1d", None),           # data_dir is missing
])
def test_fetch_bars_wrong_types(no_yahoo, ticker, start, end, interval, data_dir):
    with pytest.raises(TypeError):
        fetch_bars(ticker, start, end, interval, data_dir)

@pytest.mark.parametrize("ticker, start, end, interval", [
    ("AAPL", "2024/01/02", "2024-01-10", "1d"),             # bad date format
    ("AAPL", "2024-01-10", "2024-01-02", "1d"),             # start after end
    ("AAPL", "2024-01-02", "2024-01-10", "2h"),             # unknown interval
    ("AAPL", days_ago(100), days_ago(99), "1m"),            # too old for 1m
])
def test_fetch_bars_checks_inputs_before_calling_yahoo(no_yahoo, ticker, start, end, interval, tmp_path):
    with pytest.raises(ValueError):
        fetch_bars(ticker, start, end, interval, tmp_path)

def test_fetch_bars_saves_clean_csv(fake_yahoo, tmp_path):
    path = fetch_bars("aapl", "2024-01-02", "2024-01-10", "1d", tmp_path)

    assert path == tmp_path / "AAPL.csv"                    # name uses the cleaned ticker
    saved = pd.read_csv(path, index_col="date", parse_dates=True)
    assert list(saved.columns) == ["open", "high", "low", "close", "volume"]   # Dividends dropped
    assert saved.index.is_monotonic_increasing              # oldest bar first
    assert saved.index.tz is None                           # timezone removed
    assert list(saved["close"]) == [1.0, 2.0, 3.0]

def test_fetch_bars_creates_missing_folder(fake_yahoo, tmp_path):
    folder = tmp_path / "new" / "folder"
    path = fetch_bars("AAPL", "2024-01-02", "2024-01-10", "1d", folder)
    assert path.exists()

def test_fetch_bars_accepts_folder_as_string(fake_yahoo, tmp_path):
    path = fetch_bars("AAPL", "2024-01-02", "2024-01-10", "1d", str(tmp_path))
    assert path.exists()

def test_fetch_bars_no_data(monkeypatch, tmp_path):
    monkeypatch.setattr(fetch.yf, "Search", FakeSearch)
    monkeypatch.setattr(fetch.yf, "Ticker", EmptyTicker)
    with pytest.raises(ValueError, match="No data"):
        fetch_bars("AAPL", "2024-01-02", "2024-01-10", "1d", tmp_path)

    


