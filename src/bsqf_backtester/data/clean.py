from pathlib import Path

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ["date", "open", "high", "low", "close", "volume"]
NUMERIC_COLUMNS = ["open", "high", "low", "close", "volume"]
PRICE_COLUMNS = ["open", "high", "low", "close"]
PRICE_TOLERANCE = 1e-6 # relative, adjusted prices can be slightly outside of high/low due to rounding
UTC_OFFSET = r"(:\d{2}(?:\.\d+)?)\s*(?:Z|[+-]\d{2}:?\d{2})$" # only matches after a time, never inside of a date

def valid_column_names(columns):
    """
    Assumes that columns, if exist, have the correct name. The only mistake is related to capitalization or trailing/leading spaces 
    """
    messages = []
    new_col_name = {}
    for col in columns: 
        if str(col).strip().lower() in REQUIRED_COLUMNS:
            if not isinstance(col, str):
                        messages.append(f"the column's name {str(col)} should be a string!")

            if str(col) != str(col).strip().lower():
                messages.append(f"The column's name {str(col)} was changed to {str(col).strip().lower()}!")

            new_col_name[col] = str(col).strip().lower()

    return new_col_name, messages

def check_needed_cols_exist(columns):
    """
    Check that all the required columns exist inside of the dataset
    """
    missing = set(REQUIRED_COLUMNS)-set(columns)
    return not missing, missing

def drop_extra_columns(columns):
    """
    For now the only columns considered are date, open, close, high, low, volume. If there are more columns they are deleted
    """
    messages = []
    col_to_remove = []
    for col in columns: 
        if str(col).strip().lower() not in REQUIRED_COLUMNS:
            messages.append(f"The column {col} was removed as it is not one of the permitted columns!")
            col_to_remove.append(col)

    return col_to_remove, messages

# --- detection -------------------------------------------------------------
# These functions only find the problems, they never remove anything. They are shared by clean_csv (which fixes the
# problems) and the loaders (which raise an error), so that both agree on what a valid file is.
# The problems are described without saying what is done about them: each caller adds that part.

def parse_numbers(df):
    """
    Convert the numeric columns to float. The values that are not valid numbers become NaN.
    Returns the converted dataset and the list of problems found (empty if there are none)
    """
    problems = []
    df = df.copy()
    for col in NUMERIC_COLUMNS:
        converted = pd.to_numeric(df[col], errors="coerce").astype(float)

        bad = converted.isna() & df[col].notna()
        if bad.any():
            examples = df.loc[bad, col].unique()[:5].tolist()
            problems.append(f"{bad.sum()} value(s) in '{col}' are not valid numbers: {examples}")

        df[col] = converted
    return df, problems

def parse_dates(df, date_format=None):
    """
    Convert the date column to datetimes, in the exchange's local time with no timezone attached.
    By default the dates must be year first (YYYY-MM-DD, with or without the time). Any other format has to be
    specified with date_format (e.g. "%d/%m/%Y"), as 05/01/2024 could be either the 5th of January or the 1st of May.
    Returns the converted dataset and a dict with the problems found, using these keys (only the ones found):
        "timezone": dates with a UTC offset (it is removed, the local time is kept)
        "invalid": values that are not valid dates (they become NaT)
        "format": valid dates that are not written as YYYY-MM-DD
    """
    problems = {}
    df = df.copy()
    text = df["date"].astype("string").str.strip()

    # remove the UTC offset after the time (e.g. 09:30:00-05:00), the local time doesn't change
    local = text.str.replace(UTC_OFFSET, r"\1", regex=True)
    had_offset = (local != text).fillna(False)
    if had_offset.any():
        problems["timezone"] = f"{had_offset.sum()} date(s) have a timezone"

    converted = pd.to_datetime(local, format=date_format or "ISO8601", errors="coerce")

    bad = converted.isna() & text.notna()
    if bad.any():
        examples = df.loc[bad, "date"].unique()[:5].tolist()
        problems["invalid"] = f"{bad.sum()} value(s) in 'date' are not valid dates: {examples}"

    reformatted = converted.notna() & (local.str[:10] != converted.dt.strftime("%Y-%m-%d")).fillna(False)
    if reformatted.any():
        problems["format"] = f"{reformatted.sum()} date(s) are not in the format YYYY-MM-DD"

    df["date"] = converted
    return df, problems

def find_missing(df):
    """
    Find the rows with at least one missing value.
    Returns a boolean Series (True = row with a missing value) and the list of problems found
    """
    problems = []
    for col in REQUIRED_COLUMNS:
        missing = df[col].isna().sum()
        if missing > 0:
            problems.append(f"'{col}' has {missing} missing value(s)")

    return df[REQUIRED_COLUMNS].isna().any(axis=1), problems

def find_impossible(df):
    """
    Find the rows with values that can't exist: infinite values, prices that are zero or negative, negative volume,
    high below low, open or close outside of the low-high range. Missing values are not counted (see find_missing).
    Returns a boolean Series (True = impossible row) and the list of problems found
    """
    problems = []
    highest = df["high"] * (1 + PRICE_TOLERANCE)
    lowest = df["low"] * (1 - PRICE_TOLERANCE)

    infinite = np.isinf(df[NUMERIC_COLUMNS]).any(axis=1)
    not_positive = (df[PRICE_COLUMNS] <= 0).any(axis=1)
    high_below_low = highest < df["low"]
    # the range makes sense only if the checks above are passed
    valid_range = ~(infinite | not_positive | high_below_low)
    outside = (df[["open", "close"]].max(axis=1) > highest) | (df[["open", "close"]].min(axis=1) < lowest)

    checks = {
        "infinite values": infinite,
        "a price that is zero or negative": not_positive,
        "a negative volume": df["volume"] < 0,
        "high below low": high_below_low,
        "open or close outside of the low-high range": valid_range & outside,
    }

    impossible = pd.Series(False, index=df.index)
    for problem, bad in checks.items():
        if bad.any():
            examples = df.loc[bad, "date"].astype(str).unique()[:5].tolist()
            problems.append(f"{bad.sum()} row(s) with {problem}: {examples}")
        impossible = impossible | bad

    return impossible, problems

def find_duplicates(df):
    """
    Find the rows with the same date as an earlier row (the first one is not counted). Missing dates are ignored.
    Returns a boolean Series (True = duplicate row) and the list of problems found
    """
    problems = []
    duplicated = df["date"].duplicated(keep="first") & df["date"].notna()
    if duplicated.any():
        examples = df.loc[duplicated, "date"].astype(str).unique()[:5].tolist()
        problems.append(f"{duplicated.sum()} row(s) with a duplicate date (an earlier row has the same date): {examples}")

    return duplicated, problems


# --- fixing (used by clean_csv) ---------------------------------------------

DATE_FIXES = {
    "timezone": "it was removed and the local time was kept",
    "invalid": "they were set to NaT",
    "format": "they were converted",
}

def convert_to_float(df):
    """
    Ensure that the numbers are stored as floats
    """
    df, problems = parse_numbers(df)
    return df, [f"{problem}, they were set to NaN" for problem in problems]

def valid_dates(df, date_format=None):
    """
    Ensure that the dates are stored as datetimes, in the exchange's local time with no timezone attached
    (see parse_dates). Raises an error if none of the dates can be read
    """
    converted, problems = parse_dates(df, date_format)

    if "invalid" in problems and converted["date"].isna().all():
        raise ValueError(f"None of the dates match the format {date_format or 'YYYY-MM-DD'} ({problems['invalid']}). "
                         "Use date_format to specify the correct one, e.g. date_format='%d/%m/%Y'")

    return converted, [f"{problem}, {DATE_FIXES[kind]}" for kind, problem in problems.items()]

def remove_duplicates(df):
    """
    If there are duplicate rows (same timestamp), keep only the first one
    """
    duplicated, problems = find_duplicates(df)
    return df[~duplicated], [f"{problem}, they were removed" for problem in problems]

def remove_empty(df):
    """
    If there are empty rows, or some missing values inside of it, remove the row
    """
    missing, messages = find_missing(df)
    if missing.any():
        messages.append(f"Removed {missing.sum()} rows with missing values")

    return df[~missing], messages

def remove_impossible(df):
    """
    Remove the rows with values that can't exist (see find_impossible)
    """
    impossible, messages = find_impossible(df)
    if impossible.any():
        messages.append(f"Removed {impossible.sum()} row(s) with impossible values")

    return df[~impossible], messages


# --- cleaning a whole file ----------------------------------------------------

def _check_out_path(path, out_path, extension):
    """
    The cleaned file must not overwrite the original, and must have the right extension so that it can be loaded
    """
    out_path = Path(out_path)
    if out_path.resolve() == Path(path).resolve():
        raise ValueError("out_path must be different from path, otherwise the original file is overwritten!")
    if out_path.suffix.lower() != extension:
        raise ValueError(f"out_path must end with {extension}, otherwise the cleaned file can't be loaded: {out_path}")
    return out_path

def _report(messages):
    """
    Print everything that was changed (nothing if the file was already correct)
    """
    if messages:
        print("The following changes have been applied:")
        for message in messages:
            print(message)

def _clean(df, date_format=None, empty_hint=""):
    """
    Clean a dataset that has already been read, whatever the file type.
    Returns the cleaned dataset (columns in the order of REQUIRED_COLUMNS, sorted by date) and the list of changes
    """
    messages = []

    changed_names, message_valid_col = valid_column_names(df.columns)
    if message_valid_col:
        messages.extend(message_valid_col)
        df = df.rename(columns=changed_names)

    # check if there are duplicate column names after renaming
    duplicated = df.columns[df.columns.duplicated()].unique().tolist()
    if duplicated:
        raise ValueError(f"These columns appear more than once: {duplicated}")

    all_exist, missing = check_needed_cols_exist(df.columns)
    if not all_exist:
        raise ValueError(f"Not all the required columns exist. The following are missing: {sorted(missing)}")

    col_to_remove, message_col_to_remove = drop_extra_columns(df.columns)
    if message_col_to_remove:
        messages.extend(message_col_to_remove)
        df = df.drop(columns=col_to_remove)

    df, float_messages = convert_to_float(df)
    messages.extend(float_messages)

    df, date_messages = valid_dates(df, date_format)
    messages.extend(date_messages)

    df, empty_messages = remove_empty(df)
    # before the duplicates, otherwise an impossible row could be kept instead of a correct one with the same date
    df, impossible_messages = remove_impossible(df)
    df, duplicates_messages = remove_duplicates(df)
    messages.extend(empty_messages)
    messages.extend(impossible_messages)
    messages.extend(duplicates_messages)

    if df.empty:
        raise ValueError(f"No valid rows left after cleaning. {empty_hint}\n" + "\n".join(messages))

    # sort by date
    if not df["date"].is_monotonic_increasing:
        messages.append("The rows were sorted by date, from oldest to newest")
    df = df.sort_values("date", kind="stable", ignore_index=True)

    # same layout as the files saved by fetch_bars
    return df[REQUIRED_COLUMNS], messages

def clean_csv(path, out_path, decimal=".", separator=",", thousands=None, date_format=None):
    """
    The csv dataset is cleaned to follow the expected format, and saved in out_path (the original file is not changed).
    A message is displayed, explaining all the stuff that was changed. Returns the path of the cleaned file
    """
    out_path = _check_out_path(path, out_path, ".csv")

    # read the date column as text, so that "thousands" can't alter it
    header = pd.read_csv(path, sep=separator, nrows=0).columns
    date_as_text = {col: str for col in header if str(col).strip().lower() == "date"}
    df = pd.read_csv(path, decimal=decimal, sep=separator, thousands=thousands, dtype=date_as_text)

    df, messages = _clean(df, date_format, "Check decimal, separator and thousands.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    _report(messages)
    return out_path

def clean_parquet(path, out_path, date_format=None):
    """
    The parquet dataset is cleaned to follow the expected format, and saved in out_path as parquet (the original file
    is not changed). Parquet stores the types, so there is no decimal, separator or thousands: date_format is needed
    only if the dates are stored as text in a format other than YYYY-MM-DD.
    A message is displayed, explaining all the stuff that was changed. Returns the path of the cleaned file
    """
    out_path = _check_out_path(path, out_path, ".parquet")
    df = pd.read_parquet(path)
    messages = []

    # a dataset saved with the dates as index (like the one from yfinance) is read back with them in the index
    columns = [str(col).strip().lower() for col in df.columns]
    if str(df.index.name).strip().lower() == "date" and "date" not in columns:
        df = df.reset_index()
        messages.append("The dates were moved from the index to the 'date' column")

    df, clean_messages = _clean(df, date_format, "Check that the file contains valid prices.")
    messages.extend(clean_messages)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out_path, index=False)
    _report(messages)
    return out_path
