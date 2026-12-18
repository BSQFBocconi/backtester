import pandas as pd
import pytest

from bsqf_backtester import clean_csv, clean_parquet, fetch_bars, load_csv, load_parquet
from bsqf_backtester.data import fetch

COLUMNS = ["date", "open", "high", "low", "close", "volume"]
NUMBERS = COLUMNS[1:]
HEADER = "date,open,high,low,close,volume\n"
GOOD_ROWS = "2024-01-05,1,3,1,2,100\n2024-01-08,2,4,2,3,200\n"
LOADERS = [(load_csv, ".csv"), (load_parquet, ".parquet")]


def bars(**columns):
    """Two correct bars, unless some of the columns are changed or added."""
    data = {"date": pd.to_datetime(["2024-01-05", "2024-01-08"]), "open": [1.0, 2.0], "high": [3.0, 4.0],
            "low": [1.0, 2.0], "close": [2.0, 3.0], "volume": [100.0, 200.0]}
    data.update(columns)
    return pd.DataFrame(data)

@pytest.fixture
def csv_file(tmp_path):
    """Write the text to a csv and return its path."""
    def write(text, name="prices.csv"):
        path = tmp_path / name
        path.write_text(text)
        return path
    return write

@pytest.fixture
def parquet_file(tmp_path):
    """Save the dataset as parquet and return its path."""
    def write(df, name="prices.parquet"):
        path = tmp_path / name
        df.to_parquet(path, index=False)
        return path
    return write

def assert_standard_format(df):
    """The format promised to the engine: see docs/data.md."""
    assert df.columns.tolist() == COLUMNS
    assert pd.api.types.is_datetime64_dtype(df["date"]) and df["date"].dt.tz is None
    assert (df[NUMBERS].dtypes == float).all()
    assert df["date"].is_monotonic_increasing
    assert df.index.tolist() == list(range(len(df)))


# --- valid files ----------------------------------------------------------

def test_valid_csv(csv_file):
    df = load_csv(csv_file(HEADER + GOOD_ROWS))
    assert_standard_format(df)
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05"), pd.Timestamp("2024-01-08")]
    assert df["close"].tolist() == [2.0, 3.0]

def test_valid_parquet(parquet_file):
    df = load_parquet(parquet_file(bars()))
    assert_standard_format(df)
    pd.testing.assert_frame_equal(df, bars())

def test_path_can_be_a_string(csv_file):
    assert len(load_csv(str(csv_file(HEADER + GOOD_ROWS)))) == 2

def test_intraday_times_are_kept(csv_file):
    df = load_csv(csv_file(HEADER + "2024-01-05 09:30:00,1,3,1,2,100\n2024-01-05 09:31:00,2,4,2,3,200\n"))
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05 09:30"), pd.Timestamp("2024-01-05 09:31")]

def test_extra_columns_are_ignored(csv_file, parquet_file):
    csv = load_csv(csv_file("date,open,high,low,close,volume,dividends\n2024-01-05,1,3,1,2,100,0\n"))
    parquet = load_parquet(parquet_file(bars(dividends=[0.0, 0.0])))
    assert csv.columns.tolist() == COLUMNS
    assert parquet.columns.tolist() == COLUMNS

def test_columns_in_another_order_are_reordered(csv_file):
    df = load_csv(csv_file("volume,close,low,high,open,date\n100,2,1,3,1,2024-01-05\n"))
    assert df.columns.tolist() == COLUMNS
    assert df.loc[0, NUMBERS].tolist() == [1, 3, 1, 2, 100]

def test_file_saved_by_fetch_bars(monkeypatch, tmp_path):
    # what yfinance returns: capitalised columns, extra ones, and a timezone. Nothing is downloaded
    history = pd.DataFrame(
        {"Open": [1.0, 2.0], "High": [3.0, 4.0], "Low": [1.0, 2.0], "Close": [2.0, 3.0], "Volume": [100, 200],
         "Dividends": [0.0, 0.0], "Stock Splits": [0.0, 0.0]},
        index=pd.to_datetime(["2024-01-05", "2024-01-08"]).tz_localize("America/New_York"))

    class FakeSearch:
        def __init__(self, ticker, max_results):
            self.quotes = [{"symbol": ticker}]

    class FakeTicker:
        def __init__(self, ticker):
            pass
        def history(self, **kwargs):
            return history

    monkeypatch.setattr(fetch.yf, "Search", FakeSearch)
    monkeypatch.setattr(fetch.yf, "Ticker", FakeTicker)

    df = load_csv(fetch_bars("MSFT", "2024-01-01", "2024-02-01", data_dir=tmp_path))
    assert_standard_format(df)
    assert df["close"].tolist() == [2.0, 3.0]


# --- the file itself ------------------------------------------------------

@pytest.mark.parametrize("load, extension", LOADERS)
def test_file_that_does_not_exist(tmp_path, load, extension):
    with pytest.raises(FileNotFoundError, match=f"missing{extension}"):
        load(tmp_path / f"missing{extension}")

@pytest.mark.parametrize("load, extension", LOADERS)
def test_folder_instead_of_file(tmp_path, load, extension):
    folder = tmp_path / f"data{extension}"                  # right extension, so only the folder is wrong
    folder.mkdir()
    with pytest.raises(IsADirectoryError):
        load(folder)

@pytest.mark.parametrize("load, name, match", [
    (load_csv, "prices.parquet", "load_parquet"),
    (load_parquet, "prices.csv", "load_csv"),
    (load_csv, "prices.xlsx", "only .csv and .parquet"),
    (load_csv, "prices", "only .csv and .parquet"),
])
def test_wrong_extension(tmp_path, load, name, match):
    path = tmp_path / name
    path.write_text(HEADER + GOOD_ROWS)
    with pytest.raises(ValueError, match=match):
        load(path)

def test_extension_is_not_case_sensitive(csv_file):
    assert len(load_csv(csv_file(HEADER + GOOD_ROWS, name="PRICES.CSV"))) == 2

@pytest.mark.parametrize("load, extension", LOADERS)
def test_empty_file(tmp_path, load, extension):
    path = tmp_path / f"empty{extension}"
    path.touch()
    with pytest.raises(ValueError, match="is empty"):
        load(path)

def test_csv_with_only_blank_lines(csv_file):
    with pytest.raises(ValueError, match="is empty"):
        load_csv(csv_file("\n\n  \n"))

def test_csv_with_no_rows(csv_file):
    with pytest.raises(ValueError, match="no rows"):
        load_csv(csv_file(HEADER))

def test_parquet_with_no_rows(parquet_file):
    with pytest.raises(ValueError, match="no rows"):
        load_parquet(parquet_file(bars().iloc[:0]))


# --- columns --------------------------------------------------------------

def test_missing_column_is_named(csv_file):
    with pytest.raises(ValueError, match=r"missing: \['volume'\]\. Rename or add"):
        load_csv(csv_file("date,open,high,low,close\n2024-01-05,1,3,1,2\n"))

@pytest.mark.parametrize("load, write, fix", [
    (load_csv, lambda make, _: make("Date,Open,high,low,close,volume\n2024-01-05,1,3,1,2,100\n"), "clean_csv"),
    (load_parquet, lambda _, make: make(bars().rename(columns={"date": "Date"})), "clean_parquet"),
])
def test_wrong_capitalisation_points_to_cleaning(csv_file, parquet_file, load, write, fix):
    with pytest.raises(ValueError, match="wrong name") as error:
        load(write(csv_file, parquet_file))
    assert fix in str(error.value)

def test_wrong_separator(csv_file):
    with pytest.raises(ValueError, match="separator"):
        load_csv(csv_file("date;open;high;low;close;volume\n2024-01-05;1;3;1;2;100\n"))


# --- values ---------------------------------------------------------------

@pytest.mark.parametrize("rows, match", [
    ("2024-01-05,1,3,1,abc,100\n", "not valid numbers"),
    ("2024-01-05,1,3,1,2,100\n2024-02-30,1,3,1,2,100\n", "not valid dates"),
    ("2024-01-05 09:30:00-05:00,1,3,1,2,100\n", "timezone"),
    ("2024/01/05,1,3,1,2,100\n", "YYYY-MM-DD"),
    ("2024-01-05,1,3,1,2,\n", "missing value"),
    ("2024-01-05,1,3,1,-2,100\n", "zero or negative"),
    ("2024-01-05,1,3,4,2,100\n", "high below low"),
    ("2024-01-05,1,3,1,2,100\n2024-01-05,1,3,1,2,100\n", "duplicate date"),
    ("2024-01-08,1,3,1,2,100\n2024-01-05,1,3,1,2,100\n", "not sorted"),
])
def test_invalid_csv_points_to_clean_csv(csv_file, rows, match):
    with pytest.raises(ValueError, match=match) as error:
        load_csv(csv_file(HEADER + rows))
    assert "clean_csv" in str(error.value)

def test_no_readable_dates_suggests_date_format(csv_file):
    with pytest.raises(ValueError, match="date_format"):
        load_csv(csv_file(HEADER + "05/01/2024,1,3,1,2,100\n08/01/2024,2,4,2,3,200\n"))

@pytest.mark.parametrize("columns, match", [
    ({"date": pd.to_datetime(["2024-01-05 09:30"] * 2).tz_localize("America/New_York")}, "timezone"),
    ({"close": [2.0, float("inf")]}, "infinite"),
    ({"date": pd.to_datetime(["2024-01-08", "2024-01-05"])}, "not sorted"),
])
def test_invalid_parquet_points_to_clean_parquet(parquet_file, columns, match):
    with pytest.raises(ValueError, match=match) as error:
        load_parquet(parquet_file(bars(**columns)))
    assert "clean_parquet" in str(error.value)

def test_all_problems_are_listed_in_one_error(csv_file):
    with pytest.raises(ValueError) as error:
        load_csv(csv_file(HEADER +
                          "2024-01-08,2,4,2,3,abc\n"           # invalid number
                          "2024-01-05,1,3,1,-2,100\n"          # impossible, and not sorted
                          "2024-01-05,1,3,1,2,100\n"))         # duplicate
    message = str(error.value)
    for problem in ["not valid numbers", "zero or negative", "duplicate date", "not sorted"]:
        assert problem in message


# --- loading after cleaning -----------------------------------------------

def test_european_csv_is_rejected_then_loaded_after_clean_csv(csv_file, tmp_path):
    raw = csv_file("date;open;high;low;close;volume\n"
                   "05/01/2024;1.000,5;1.001,5;999,5;1.000,5;1.000\n"
                   "08/01/2024;1.001;1.002;1.000;1.001;2.000\n", name="eni_raw.csv")
    with pytest.raises(ValueError, match="clean_csv"):
        load_csv(raw)

    out = clean_csv(raw, tmp_path / "ENI.csv", decimal=",", separator=";", thousands=".", date_format="%d/%m/%Y")
    df = load_csv(out)
    assert_standard_format(df)
    assert df.loc[0, NUMBERS].tolist() == [1000.5, 1001.5, 999.5, 1000.5, 1000]

def test_parquet_is_rejected_then_loaded_after_clean_parquet(parquet_file, tmp_path):
    raw = parquet_file(bars().iloc[::-1])                    # newest first
    with pytest.raises(ValueError, match="clean_parquet"):
        load_parquet(raw)

    df = load_parquet(clean_parquet(raw, tmp_path / "clean.parquet"))
    assert_standard_format(df)
