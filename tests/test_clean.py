import pandas as pd
import pytest

from bsqf_backtester.data.clean import (clean_csv, clean_parquet, convert_to_float, remove_duplicates, remove_impossible,
                                       valid_dates)

NUMBERS = ["open", "high", "low", "close", "volume"]


def dates_df(*dates):
    """A dataset with only the date column, stored as text like clean_csv reads it."""
    return pd.DataFrame({"date": pd.Series(dates, dtype=str)})


# --- valid_dates ----------------------------------------------------------

@pytest.mark.parametrize("d, expected", [
    ("2024-01-05", "2024-01-05"),                           # daily
    ("2024-01-05 09:30:00", "2024-01-05 09:30:00"),         # intraday
    ("2024-02-29", "2024-02-29"),                           # leap year
])
def test_correct_dates_give_no_messages(d, expected):
    df, messages = valid_dates(dates_df(d))
    assert df["date"].tolist() == [pd.Timestamp(expected)]
    assert messages == []

@pytest.mark.parametrize("d", ["2024/01/05", "20240105", "2024-1-5"])
def test_other_year_first_dates_are_converted(d):
    df, messages = valid_dates(dates_df(d))
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05")]
    assert "converted" in messages[0]

def test_spaces_around_dates_are_ignored():
    df, _ = valid_dates(dates_df(" 2024-01-05 "))
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05")]

@pytest.mark.parametrize("bad", ["2024-02-30", "2023-02-29", "2024-13-01", "hello", "05/01/2024"])
def test_invalid_dates_become_nat(bad):
    df, messages = valid_dates(dates_df("2024-01-05", bad))
    assert df["date"].isna().tolist() == [False, True]
    assert len(messages) == 1
    assert bad in messages[0]

def test_missing_dates_are_not_reported_as_invalid():
    df, messages = valid_dates(dates_df("2024-01-05", None))
    assert df["date"].isna().tolist() == [False, True]
    assert messages == []

@pytest.mark.parametrize("date_format, expected", [
    ("%d/%m/%Y", "2024-01-05"),
    ("%m/%d/%Y", "2024-05-01"),
])
def test_date_format_decides_day_and_month(date_format, expected):
    df, _ = valid_dates(dates_df("05/01/2024"), date_format)
    assert df["date"].tolist() == [pd.Timestamp(expected)]

def test_no_date_in_the_right_format():
    with pytest.raises(ValueError, match="date_format"):
        valid_dates(dates_df("05/01/2024", "06/01/2024"))

def test_timezone_is_removed_and_local_time_kept():
    # the offset changes between winter and summer
    df, messages = valid_dates(dates_df("2024-01-05 09:30:00-05:00", "2024-07-05 09:30:00-04:00"))
    assert df["date"].dt.tz is None
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05 09:30"), pd.Timestamp("2024-07-05 09:30")]
    assert len(messages) == 1
    assert "timezone" in messages[0]

def test_original_dataset_is_not_changed():
    original = dates_df("2024/01/05")
    valid_dates(original)
    assert original["date"].tolist() == ["2024/01/05"]


# --- convert_to_float -----------------------------------------------------

def test_whole_numbers_become_floats():
    df, messages = convert_to_float(pd.DataFrame({col: [1, 2] for col in NUMBERS}))
    assert (df.dtypes == float).all()                       # volume included
    assert messages == []

@pytest.mark.parametrize("col", NUMBERS)
def test_invalid_numbers_become_nan(col):
    data = pd.DataFrame({c: ["1", "2"] for c in NUMBERS})
    data.loc[1, col] = "hello"
    df, messages = convert_to_float(data)
    assert df[col].isna().tolist() == [False, True]
    assert len(messages) == 1
    assert col in messages[0] and "hello" in messages[0]


# --- remove_duplicates ----------------------------------------------------

def test_no_duplicates_give_no_messages():
    df, messages = remove_duplicates(dates_df("2024-01-05", "2024-01-08"))
    assert len(df) == 2
    assert messages == []

def test_same_date_with_different_values_keeps_the_first():
    data = pd.DataFrame({"date": ["2024-01-05", "2024-01-05"], "close": [1.0, 2.0]})
    df, messages = remove_duplicates(data)
    assert df["close"].tolist() == [1.0]
    assert len(messages) == 1
    assert "1 row(s)" in messages[0]


# --- remove_impossible ----------------------------------------------------

def bar(open=10.0, high=12.0, low=9.0, close=11.0, volume=100.0):
    """A dataset with a single row, correct unless some of the values are changed."""
    return pd.DataFrame({"date": [pd.Timestamp("2024-01-05")], "open": [open], "high": [high],
                         "low": [low], "close": [close], "volume": [volume]})

@pytest.mark.parametrize("values", [
    {},
    {"volume": 0.0},                                        # no trades
    {"open": 10.0, "high": 10.0, "low": 10.0, "close": 10.0},
    {"open": 9.0, "close": 12.0},                           # exactly at low and high
    {"close": 12.000000000001},                             # rounding of adjusted prices
])
def test_possible_rows_are_kept(values):
    df, messages = remove_impossible(bar(**values))
    assert len(df) == 1
    assert messages == []

@pytest.mark.parametrize("values, problem", [
    ({"high": float("inf")}, "infinite"),
    ({"volume": float("inf")}, "infinite"),
    ({"low": 0.0}, "zero or negative"),
    ({"low": -9.0}, "zero or negative"),
    ({"volume": -1.0}, "negative volume"),
    ({"high": 8.0}, "high below low"),
    ({"open": 13.0}, "outside"),
    ({"close": 8.0}, "outside"),
])
def test_impossible_rows_are_removed(values, problem):
    df, messages = remove_impossible(bar(**values))
    assert df.empty
    assert len(messages) == 2                               # the problem, and the total removed
    assert problem in messages[0] and "2024-01-05" in messages[0]
    assert "Removed 1 row(s)" in messages[1]

def test_row_with_two_problems_is_counted_once():
    df, messages = remove_impossible(bar(low=-9.0, volume=-1.0))
    assert df.empty
    assert len(messages) == 3
    assert "Removed 1 row(s)" in messages[-1]


# --- clean_csv ------------------------------------------------------------

HEADER = "date,open,high,low,close,volume\n"

@pytest.fixture
def clean_text(tmp_path):
    """Write the text to a csv, clean it, and read the saved file back."""
    def run(text, **options):
        raw = tmp_path / "raw.csv"
        raw.write_text(text)
        out = clean_csv(raw, tmp_path / "data" / "clean.csv", **options)
        assert raw.read_text() == text                      # the original is never changed
        return pd.read_csv(out, parse_dates=["date"])
    return run

def test_clean_file_is_saved_without_messages(clean_text, capsys):
    df = clean_text(HEADER + "2024-01-05,1,3,1,2,100\n2024-01-08,2,4,2,3,200\n")
    assert df.columns.tolist() == ["date"] + NUMBERS
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05"), pd.Timestamp("2024-01-08")]
    assert (df[NUMBERS].dtypes == float).all()
    assert df["close"].tolist() == [2.0, 3.0]
    assert capsys.readouterr().out == ""

def test_returns_the_output_path(tmp_path):
    raw, out = tmp_path / "raw.csv", tmp_path / "clean.csv"
    raw.write_text(HEADER + "2024-01-05,1,3,1,2,100\n")
    assert clean_csv(str(raw), str(out)) == out
    assert out.exists()

def test_columns_are_renamed_reordered_and_extra_ones_removed(clean_text, capsys):
    df = clean_text("Volume, Close,low,high,open,Date,Dividends\n100,2,1,3,1,2024-01-05,0\n")
    assert df.columns.tolist() == ["date"] + NUMBERS
    assert df.loc[0, NUMBERS].tolist() == [1, 3, 1, 2, 100]
    assert "Dividends" in capsys.readouterr().out

def test_rows_are_sorted_by_date(clean_text, capsys):
    df = clean_text(HEADER + "2024-01-08,2,4,2,3,200\n2024-01-05,1,3,1,2,100\n")
    assert df["close"].tolist() == [2.0, 3.0]
    assert "sorted by date" in capsys.readouterr().out

def test_duplicate_dates_and_incomplete_rows_are_removed(clean_text, capsys):
    df = clean_text(HEADER +
                    "2024-01-05,1,3,1,2,100\n"
                    "2024-01-05,1,3,1,3,100\n"             # same date, different close
                    "2024-01-08,2,4,2,3,\n")               # no volume
    assert df["close"].tolist() == [2.0]
    printed = capsys.readouterr().out
    assert "duplicate date" in printed
    assert "'volume' has 1 missing value(s)" in printed

def test_correct_row_is_kept_over_an_impossible_one_with_the_same_date(clean_text, capsys):
    df = clean_text(HEADER + "2024-01-05,1,3,1,-2,100\n2024-01-05,1,3,1,2,100\n")
    assert df["close"].tolist() == [2.0]
    assert "impossible" in capsys.readouterr().out

def test_european_format(clean_text):
    df = clean_text("date;open;high;low;close;volume\n05/01/2024;1.000,5;1.001,5;999,5;1.000,5;1.000\n",
                    decimal=",", separator=";", thousands=".", date_format="%d/%m/%Y")
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05")]
    assert df.loc[0, NUMBERS].tolist() == [1000.5, 1001.5, 999.5, 1000.5, 1000]

def test_intraday_times_are_kept(clean_text):
    df = clean_text(HEADER + "2024-01-05 09:30:00-05:00,1,3,1,2,100\n2024-01-05 09:31:00-05:00,2,4,2,3,200\n")
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05 09:30"), pd.Timestamp("2024-01-05 09:31")]

@pytest.mark.parametrize("text, match", [
    (HEADER + '2024-01-05,"1,000","1,001","1,000","1,001",100\n', "No valid rows left"),   # thousands not specified
    (HEADER, "No valid rows left"),
    ("date,open,high,low,close\n2024-01-05,1,3,1,2\n", "volume"),
    ("Date," + HEADER + "2024-01-05,2024-01-05,1,3,1,2,100\n", "more than once"),
])
def test_unusable_files_raise_and_save_nothing(clean_text, tmp_path, text, match):
    with pytest.raises(ValueError, match=match):
        clean_text(text)
    assert not (tmp_path / "data").exists()

def test_original_file_cannot_be_overwritten(tmp_path):
    raw = tmp_path / "raw.csv"
    text = HEADER + "2024-01-05,1,3,1,2,100\n"
    raw.write_text(text)
    with pytest.raises(ValueError, match="out_path"):
        clean_csv(raw, raw)
    assert raw.read_text() == text

def test_csv_out_path_must_end_with_csv(tmp_path):
    raw = tmp_path / "raw.csv"
    raw.write_text(HEADER + "2024-01-05,1,3,1,2,100\n")
    with pytest.raises(ValueError, match=r"\.csv"):
        clean_csv(raw, tmp_path / "clean.txt")


# --- clean_parquet --------------------------------------------------------

def bars(**columns):
    """Two correct bars, unless some of the columns are changed or added."""
    data = {"date": pd.to_datetime(["2024-01-05", "2024-01-08"]), "open": [1.0, 2.0], "high": [3.0, 4.0],
            "low": [1.0, 2.0], "close": [2.0, 3.0], "volume": [100.0, 200.0]}
    data.update(columns)
    return pd.DataFrame(data)

@pytest.fixture
def clean_frame(tmp_path):
    """Save the dataset as parquet, clean it, and read the saved file back."""
    def run(df, index=False, **options):
        raw = tmp_path / "raw.parquet"
        df.to_parquet(raw, index=index)
        before = raw.read_bytes()
        out = clean_parquet(raw, tmp_path / "data" / "clean.parquet", **options)
        assert raw.read_bytes() == before                   # the original is never changed
        return pd.read_parquet(out)
    return run

def test_clean_parquet_is_saved_without_messages(clean_frame, capsys):
    df = clean_frame(bars())
    assert df.columns.tolist() == ["date"] + NUMBERS
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05"), pd.Timestamp("2024-01-08")]
    assert (df[NUMBERS].dtypes == float).all()
    assert capsys.readouterr().out == ""

def test_parquet_columns_and_rows_are_fixed(clean_frame, capsys):
    raw = bars(dividends=[0.0, 0.0]).rename(columns={"close": " Close", "date": "Date"})
    raw = pd.concat([raw, raw.iloc[[0]]])                   # a duplicate date
    raw.loc[raw.index[1], "low"] = -1.0                     # an impossible row
    df = clean_frame(raw.iloc[::-1])                        # newest first
    assert df.columns.tolist() == ["date"] + NUMBERS
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05")]
    printed = capsys.readouterr().out
    for change in ["dividends", "Close", "impossible", "duplicate date"]:
        assert change in printed

def test_parquet_timezone_is_removed_and_local_time_kept(clean_frame, capsys):
    dates = pd.to_datetime(["2024-01-05 09:30", "2024-07-05 09:30"]).tz_localize("America/New_York")
    df = clean_frame(bars(date=dates))
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05 09:30"), pd.Timestamp("2024-07-05 09:30")]
    assert "timezone" in capsys.readouterr().out

def test_parquet_dates_stored_as_text_use_date_format(clean_frame):
    df = clean_frame(bars(date=["05/01/2024", "08/01/2024"]), date_format="%d/%m/%Y")
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05"), pd.Timestamp("2024-01-08")]

@pytest.mark.parametrize("name", ["date", "Date"])
def test_parquet_dates_in_the_index_become_a_column(clean_frame, capsys, name):
    df = clean_frame(bars().set_index("date").rename_axis(name), index=True)
    assert df.columns.tolist() == ["date"] + NUMBERS
    assert df["date"].tolist() == [pd.Timestamp("2024-01-05"), pd.Timestamp("2024-01-08")]
    assert "index" in capsys.readouterr().out

@pytest.mark.parametrize("out_name, match", [("raw.parquet", "overwritten"), ("clean.csv", r"\.parquet")])
def test_parquet_out_path_is_checked(tmp_path, out_name, match):
    raw = tmp_path / "raw.parquet"
    bars().to_parquet(raw, index=False)
    before = raw.read_bytes()
    with pytest.raises(ValueError, match=match):
        clean_parquet(raw, tmp_path / out_name)
    assert raw.read_bytes() == before

def test_parquet_without_valid_rows_raises(clean_frame, tmp_path):
    with pytest.raises(ValueError, match="No valid rows left"):
        clean_frame(bars(close=[-1.0, -1.0]))
    assert not (tmp_path / "data").exists()
