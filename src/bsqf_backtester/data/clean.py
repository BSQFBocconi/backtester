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

def convert_to_float(df):
    """
    Ensure that the numbers are stored as floats
    """
    messages = []
    df = df.copy()
    for col in NUMERIC_COLUMNS:
        converted = pd.to_numeric(df[col], errors="coerce").astype(float)

        bad = converted.isna() & df[col].notna()
        if bad.any():
            examples = df.loc[bad, col].unique()[:5].tolist()
            messages.append(f"{bad.sum()} value(s) in '{col}' are not valid numbers and were set to NaN: {examples}")

        df[col] = converted
    return df, messages

def valid_dates(df, date_format=None):
    """
    Ensure that the dates are stored as datetimes, in the exchange's local time with no timezone attached.
    By default the dates must be year first (YYYY-MM-DD, with or without the time). Any other format has to be
    specified with date_format (e.g. "%d/%m/%Y"), as 05/01/2024 could be either the 5th of January or the 1st of May
    """
    messages = []
    df = df.copy()
    text = df["date"].astype("string").str.strip()

    # remove the UTC offset after the time (e.g. 09:30:00-05:00), the local time doesn't change
    local = text.str.replace(UTC_OFFSET, r"\1", regex=True)
    had_offset = (local != text).fillna(False)
    if had_offset.any():
        messages.append(f"The timezone was removed from {had_offset.sum()} date(s), the local time was kept")

    converted = pd.to_datetime(local, format=date_format or "ISO8601", errors="coerce")

    bad = converted.isna() & text.notna()
    if bad.any():
        examples = df.loc[bad, "date"].unique()[:5].tolist()
        if converted.isna().all():
            raise ValueError(f"None of the dates match the format {date_format or 'YYYY-MM-DD'}: {examples}. "
                             "Use date_format to specify the correct one, e.g. date_format='%d/%m/%Y'")
        messages.append(f"{bad.sum()} value(s) in 'date' are not valid dates and were set to NaT: {examples}")

    reformatted = converted.notna() & (local.str[:10] != converted.dt.strftime("%Y-%m-%d")).fillna(False)
    if reformatted.any():
        messages.append(f"{reformatted.sum()} date(s) were converted to the format YYYY-MM-DD")

    df["date"] = converted
    return df, messages

def remove_duplicates(df):
    """
    If there are duplicate rows (same timestamp), keep only the first one 
    """
    messages = []
    before = len(df)
    df = df.drop_duplicates(subset="date", keep="first")
    removed = before - len(df)

    if removed > 0:
        messages.append(f"{removed} row(s) removed, due to having a duplicate date!")

    return df, messages

def remove_empty(df):
    """
    If there are empty rows, or some missing values inside of it, remove the row
    """
    messages = []
    for col in REQUIRED_COLUMNS:
        missing = df[col].isna().sum()
        if missing > 0:
            messages.append(f"'{col}' has {missing} missing value(s)")

    before = len(df)
    df = df.dropna(subset=REQUIRED_COLUMNS)
    removed = before - len(df)
    if removed > 0:
        messages.append(f"Removed {removed} rows with missing values")

    return df, messages


def remove_impossible(df):
    """
    Remove the rows with values that can't exist: infinite values, prices that are zero or negative, negative volume,
    high below low, open or close outside of the low-high range
    """
    messages = []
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
            messages.append(f"{bad.sum()} row(s) with {problem}: {examples}")
        impossible = impossible | bad

    if impossible.any():
        messages.append(f"Removed {impossible.sum()} row(s) with impossible values")

    return df[~impossible], messages


def clean_csv(path, out_path, decimal=".", separator=",", thousands=None, date_format=None):
    """
    The csv dataset is cleaned to follow the expected format, and saved in out_path (the original file is not changed).
    A message is displayed, explaining all the stuff that was changed. Returns the path of the cleaned file
    """
    out_path = Path(out_path)
    if out_path.resolve() == Path(path).resolve():
        raise ValueError("out_path must be different from path, otherwise the original file is overwritten!")

    # read the date column as text, so that "thousands" can't alter it
    header = pd.read_csv(path, sep=separator, nrows=0).columns
    date_as_text = {col: str for col in header if str(col).strip().lower() == "date"}
    df = pd.read_csv(path, decimal=decimal, sep=separator, thousands=thousands, dtype=date_as_text)
    messages = []

    columns_names = df.columns
    changed_names, message_valid_col = valid_column_names(columns_names)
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
        raise ValueError("No valid rows left after cleaning. Check decimal, separator and thousands.\n" + "\n".join(messages))

    # sort by date 
    if not df["date"].is_monotonic_increasing:
        messages.append("The rows were sorted by date, from oldest to newest")
    df = df.sort_values("date", kind="stable", ignore_index=True)

    # same layout as the files saved by fetch_bars
    df = df[REQUIRED_COLUMNS]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)

    if messages:
        print("The following changes have been applied:")
        for message in messages:
            print(message)

    return out_path
