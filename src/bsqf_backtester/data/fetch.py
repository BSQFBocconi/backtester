import yfinance as yf
from pathlib import Path
from datetime import date

COLUMNS = ["open", "high", "low", "close", "volume"]

def is_valid_date(date_to_check):
    """
    Check that the date follows the correct format YYYY-MM-DD and that the date is in the past 
    """
    if len(date_to_check) != 10:
        raise ValueError("The date you've put it is not valid, should be YYYY-MM-DD!")
    
    today = date.today()
    today_str = today.isoformat()

    parts_today = today_str.split("-")
    parts_check = date_to_check.split("-")

    if (len(parts_check) != 3 or
        len(parts_check[0]) != 4 or
        len(parts_check[1]) != 2 or
        len(parts_check[2]) != 2):
        raise ValueError(f"The date '{date_to_check}' is not valid, should be YYYY-MM-DD!")

    # check only using digits inside of the provided date
    if ( not parts_check[0].isdigit() or 
        not parts_check[1].isdigit() or 
        not parts_check[2].isdigit()):
        raise ValueError("You should only use digits inside of your string, apart from the -")

    if int(parts_check[1]) > 12: 
        raise ValueError("The date you provided is not valid. The correct format is YYYY-MM-DD!")
    if parts_check[1] == "00":
        raise ValueError("The month 00 is not a valid month!")

    year = int(parts_check[0])
    if (year % 400 == 0) or (year%4==0 and year%100!=0): 
        x = 29
    else: 
        x = 28 
    # get x by looking at whether the year is bisestile 
    max_day = {"01": 31, "02": x, "03": 31, "04": 30, "05": 31, "06": 30, 
               "07": 31, "08": 31, "09": 30, "10": 31, "11": 30, "12": 31}

    # check day valid given the month specified 
    if int(parts_check[2]) > max_day[parts_check[1]]: 
        raise ValueError(f"The day you provided doesn't exist, the max day for the month you selected is {max_day[parts_check[1]]}!")
    if parts_check[2] == "00":
        raise ValueError("The day 00 is not a valid day!")
    # check it is before today's date
    for i in range(3):
        if int(parts_check[i]) < int(parts_today[i]):
            break 
        elif int(parts_check[i]) > int(parts_today[i]):
            raise ValueError("The date you've put is not valid, the date cannot be in the future!")


def valid_start_end(start, end): 
    is_valid_date(start)
    is_valid_date(end)

    # check that start is before end 
    parts_start = start.split("-")
    parts_end = end.split("-")

    if int(parts_start[0]) > int(parts_end[0]):
        raise ValueError("The starting year must be smaller or equal to end year")

    same_year = same_month = False 
    if int(parts_start[0]) == int(parts_end[0]):
        same_year = True 

    if same_year:
        if int(parts_start[1]) > int(parts_end[1]):
            raise ValueError("The starting date comes later than the end date")

        if int(parts_start[1]) == int(parts_end[1]):
            same_month = True 

        if same_month:
            if int(parts_start[2]) >= int(parts_end[2]):
                raise ValueError("The start date must be strictly before the end date (end is exclusive)")
    return True 


def valid_request_window(interval, start, end):
    """
    Ensure that the chosen interval is valid, given the time window
    """

    days_back = (date.today() - date.fromisoformat(start)).days
    span = (date.fromisoformat(end) - date.fromisoformat(start)).days

    if interval == "1m": 
        if days_back>=30:
            raise ValueError("With a 1m interval you can fetch data only from the last 30 days")
        if span > 7:
            raise ValueError("With a 1m interval a single request can cover at most 7 days")
        
    if interval in ["2m", "5m", "15m", "30m", "90m"] and days_back>=60:
         raise ValueError(f"With a {interval} interval you can fetch data only from the last 60 days")

    if interval in ["60m", "1h"] and days_back >= 730:
        raise ValueError(f"With a {interval} interval you can fetch data only from the last 730 days")


def is_valid_interval(interval):
    """ 
    Ensure that the interval specified is valid 
    """
    if interval not in ["1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "1d", "5d", "1wk", "1mo", "3mo"]:
        raise ValueError("The interval you inserted is not valid. Check the valid intervals in the documentation!")
    return True 


def validate_ticker(ticker):
    ticker = ticker.strip().upper()
    try: 
        quotes = yf.Search(ticker, max_results=10).quotes
    except Exception as e: 
        raise ConnectionError(f"Could not reach Yahoo Finance to check '{ticker}': {e}") from e

    if any(q.get("symbol", "").upper() == ticker for q in quotes):
        return ticker

    suggestions = [q["symbol"] for q in quotes if q.get("symbol")][:5]
    hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
    raise ValueError(f"Ticker '{ticker}' was not found. Please ensure the ticker is valid.{hint}")


def fetch_bars(ticker, start, end, interval="1d", data_dir="data"):
    if not isinstance(ticker, str):
        raise TypeError("The ticker must be a string!")
    if not isinstance(start, str):
        raise TypeError("The start date should be a string!")
    if not isinstance(end, str):
        raise TypeError("The end date should be a string!")
    if not isinstance(interval, str):
        raise TypeError("The interval should be a string!")
    if not isinstance(data_dir, (str, Path)):
        raise TypeError("The data_dir should be a string or a path!")
    valid_start_end(start, end)
    is_valid_interval(interval)
    valid_request_window(interval, start, end)
    ticker = validate_ticker(ticker)
    data = yf.Ticker(ticker).history(
        start=start,
        end = end, # exclusive 
        interval = interval,
        auto_adjust = True # prices adjusted for splits and dividends 
    )

    if data.empty:
        raise ValueError(f"No data for {ticker} {start}→{end} at {interval}")

    data.columns = data.columns.str.lower()
    data = data[COLUMNS].astype(float)
    data.index = data.index.tz_localize(None)
    data.index.name = "date"
    data = data.sort_index()

    out_dir = Path(data_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{ticker}.csv"
    data.to_csv(path)

    return path 



