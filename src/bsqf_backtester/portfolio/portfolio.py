import pandas as pd 

class Portfolio:
    """Keeps the books for one instrument: cash, position and the equity curve.

    The engine calls, on every bar, in this order:
        1. apply(fill) once for each fill the broker returned for the bar;
        2. mark(index, date, close) once, after that bar's fills.

    The portfolio does not check the trading rules (the broker already did,
    see docs/execution.md#trading-rules); it only does the arithmetic.

    cash: starting cash, in the price data's currency. Must be a number > 0.

    Example:
        portfolio = Portfolio(cash=100_000)
        portfolio.apply(fill)                   # buy 100 at 100.10, commission 6.005
        portfolio.mark(index=1, date=date, close=101)
        portfolio.cash      # 89_983.995
        portfolio.position  # 100
        portfolio.equity    # 89_983.995 + 100 * 101 = 100_083.995

    Raises TypeError if cash is not a number, ValueError if cash <= 0.
    """

    def __init__(self, cash=100000):
        if not isinstance(cash, (int, float)):
            raise TypeError("cash must be a number, either an int or a float!")
        if cash <= 0:
            raise ValueError("The starting cash must be positive")
        self._cash = cash 
        self._position = 0
        self._equity = cash # cash + position * last close
        self._last_index = None
        self._equity_hist = []

    @property 
    def cash(self):
        """Cash now, in the price data's currency (includes fills applied since the last mark)."""
        return self._cash

    @property 
    def position(self):
        """Shares held now (includes fills applied since the last mark)."""
        return self._position

    @property 
    def equity(self):
        """Equity at the last marked bar: cash + position * close, in the price data's currency.

        It is only updated by mark(), so after apply() and before the next mark()
        it still shows the previous bar's value. Equals the starting cash before
        the first mark.
        """
        return self._equity
    
    def apply(self, fill):
        """Apply one fill from the broker to cash and position.

            buy:  cash -= size * price + commission,  position += size
            sell: cash += size * price - commission,  position -= size

        fill: a Fill. Its price is per share after slippage and its commission
            is in the price data's currency, both as returned by the broker.

        Raises ValueError if fill.bar is on or before the last marked bar: that
        bar is already recorded in the equity curve and must not change.
        """
        if self._last_index is not None and fill.bar <= self._last_index:
            raise ValueError(
    f"fill for bar {fill.bar} cannot be applied: bar {self._last_index} is already marked "
    "(apply a bar's fills before marking it)"
)
        price = fill.price 
        size = fill.size
        commission = fill.commission

        if fill.side == "buy":
            self._cash -= price*size + commission 
            self._position += size
        else: # sell 
            self._cash += price*size - commission
            self._position -= size 

    def mark(self, index, date, close):
        """Record the equity at the end of a bar (mark to market).

        Called once per bar, after that bar's fills. Uses the close because the
        strategy runs after the bar has closed, so the close is the latest price
        it could know.

            equity = cash + position * close

        index: position of the bar in the data (an integer). Must be strictly
            greater than the index of the previous mark.
        date: the bar's date, as in the data.
        close: the bar's closing price, in the price data's currency per share.

        Raises ValueError if index is not greater than the last marked index.
        """
        if self._last_index is not None and index <= self._last_index:
            raise ValueError(f"bar {index} must come after the last marked bar {self._last_index}")
        self._last_index = index 
        self._equity = self._cash + self._position * close 
        self._equity_hist.append({"date":date, "cash":self._cash, 
                             "position":self._position, "close":close,
                             "equity":self._equity})
    
    def equity_curve(self):
        """Return the equity curve: one row per marked bar, oldest first.

        Columns:
            date: the bar's date, as in the data.
            cash: cash after the bar's fills, in the price data's currency.
            position: shares held after the bar's fills.
            close: the bar's close, in the price data's currency per share.
            equity: cash + position * close, in the price data's currency
                (a level, not a return).

        Returns a new DataFrame on every call, so changing it does not change
        the portfolio. Empty (with these columns) before the first mark.
        """
        return pd.DataFrame(self._equity_hist, columns=["date", "cash", "position", "close", "equity"])

