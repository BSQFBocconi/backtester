from pathlib import Path

import pandas as pd

from bsqf_backtester.data.clean import (
    REQUIRED_COLUMNS,
    check_needed_cols_exist,
    find_duplicates,
    find_impossible,
    find_missing,
    parse_dates,
    parse_numbers,
    valid_column_names,
)

LOADERS = {".csv": "load_csv", ".parquet": "load_parquet"}

def check_path_valid(path):
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"No file found at {path.resolve()}")
    if not path.is_file():
        raise IsADirectoryError(f"{path.resolve()} is a folder, not a file")

def check_correct_extension(path, extension):
    suffix = Path(path).suffix.lower()
    if suffix != extension:
        if suffix in LOADERS:
            raise ValueError(f"{path} is a {suffix} file, use {LOADERS[suffix]} to load it!")
        raise ValueError(f"{path} has extension '{suffix}', only .csv and .parquet files are supported!")
    

def check_file_nonempty(path):
    if Path(path).stat().st_size == 0:
        raise ValueError(f"{path} is empty")


def _load(path, extension, read, how_to_fix):
    check_path_valid(path)
    check_correct_extension(path, extension)
    check_file_nonempty(path)

    try: 
        df = read(path)
    except pd.errors.EmptyDataError:
        raise ValueError(f"{path} is empty") from None
    
    if df.empty:
        raise ValueError(f"{path} has no rows")
    
    # columns: raise right away, as all the other checks need them
    all_exist, missing = check_needed_cols_exist(df.columns)
    # a single column means the whole line was read as one value: the separator isn't ","
    if not all_exist and extension == ".csv" and len(df.columns) == 1:
        raise ValueError(f"{path} was read as a single column ('{df.columns[0]}'), so its separator is not ','. "
                         "Run clean_csv on it with the right separator (e.g. separator=';'), then load the cleaned file")
    if not all_exist:
        renames, _ = valid_column_names(df.columns)
        wrong_names = {old: new for old, new in renames.items() if old != new}
        absent = sorted(missing - set(wrong_names.values()))

        column_problems = []
        if wrong_names:
            column_problems.append(f"These columns have the wrong name (case or spaces): {wrong_names}. {how_to_fix}")
        if absent:
            column_problems.append(f"These columns are missing: {absent}. Rename or add them in the file")
        raise ValueError(f"{path} doesn't have the required columns:\n" + "\n".join(column_problems))

    # extra columns are ignored
    df = df[REQUIRED_COLUMNS]

    # the converted dataset is the one returned: numbers as floats, dates as datetimes
    df, problems = parse_numbers(df)
    df, date_problems = parse_dates(df)
    problems.extend(date_problems.values())     # here every date problem is an error, timezone and format included
    if "invalid" in date_problems and df["date"].isna().all():
        problems.append("None of the dates could be read: if they are not written as YYYY-MM-DD, use clean_csv "
                        "with date_format to convert them (e.g. date_format='%d/%m/%Y')")

    for find in (find_missing, find_impossible, find_duplicates):
        _, found = find(df)
        problems.extend(found)

    # missing dates are already reported, don't also count them as unsorted
    if not df["date"].dropna().is_monotonic_increasing:
        problems.append("The rows are not sorted by date, from oldest to newest")

    if problems:
        raise ValueError(f"{path} has the following problems:\n" + "\n".join(problems) + f"\n{how_to_fix}")

    return df.reset_index(drop=True)


def load_csv(path):
    return _load(path, ".csv", pd.read_csv,
                 "Run clean_csv on the file first, then load the cleaned one")

def load_parquet(path):
    return _load(path, ".parquet", pd.read_parquet,
                 "Run clean_parquet on the file first, then load the cleaned one")


