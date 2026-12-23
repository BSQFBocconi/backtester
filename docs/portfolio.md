# Portfolio

`Portfolio` keeps the books. It applies each fill from the [broker](execution.md#broker) to **cash** and **position**, and at the end of every bar records the account's value, the **equity**. The list of these records is the **equity curve**, and every metric (return, volatility, Sharpe, drawdown) is computed from it. Import it from the package:

    from bsqf_backtester import Portfolio

The portfolio does not check the [trading rules](execution.md#trading-rules): the broker already did. It only does the arithmetic. One instrument only, for now.

## Usage

    portfolio = Portfolio(cash=100_000)

    # on every bar t, after the broker has filled the open orders:
    for fill in fills:
        portfolio.apply(fill)
    portfolio.mark(index=t, date=df["date"].iloc[t], close=df["close"].iloc[t])

    portfolio.cash            # cash now
    portfolio.position        # shares held now
    portfolio.equity          # cash + position * close, at the last marked bar
    portfolio.equity_curve()  # one row per marked bar

`cash`, `position` and `equity` can be read but not set: only `apply` and `mark` change them.

## Arguments and units

| argument | of             | unit                    | description                                                              |
| -------- | -------------- | ----------------------- | ------------------------------------------------------------------------ |
| `cash`   | `Portfolio()`  | currency                | starting cash, in the same currency as the prices. Default `100000`.     |
| `fill`   | `apply()`      | a `Fill`                | one fill returned by `Broker.execute`.                                    |
| `index`  | `mark()`       | bar number (an integer) | position of the bar in the data, 0 for the first bar.                    |
| `date`   | `mark()`       | as in the data          | the bar's date, copied into the equity curve unchanged.                  |
| `close`  | `mark()`       | currency per share      | the bar's closing price.                                                 |

`Portfolio(cash=...)` raises `TypeError` if `cash` is not a number and `ValueError` if it is `<= 0`.

## Applying a fill

`apply(fill)` is called once for each fill. The fill's `price` is per share, after slippage and the limit cap, and its `commission` is in currency, both as the broker computed them:

| fill   | cash                                | position           |
| ------ | ----------------------------------- | ------------------ |
| `buy`  | `cash -= size * price + commission` | `position += size` |
| `sell` | `cash += size * price - commission` | `position -= size` |

## Marking to market

`mark(index, date, close)` is called once per bar, **after** that bar's fills. It computes

    equity = cash + position * close

and adds one row to the equity curve. It uses the close because the strategy runs after the bar has closed, so the close is the latest price it could know.

`apply` does not change `equity`: between a fill and the next `mark`, `portfolio.equity` still shows the previous bar's value, while `cash` and `position` already include the fill. Before the first `mark`, `equity` is the starting cash.

## Order of calls

On every bar, in this order:

1. `apply(fill)` for each fill the broker returned for the bar, in the order they happened;
2. `mark(index, date, close)` once.

History cannot be rewritten, so two calls raise `ValueError`:

- `mark` with an `index` that is not greater than the last marked bar's (each bar is marked once, oldest first);
- `apply` with a fill whose `bar` is on or before the last marked bar: that bar is already in the equity curve and must not change.

A call that raises changes nothing.

## Equity curve

`equity_curve()` returns a pandas `DataFrame` with one row per marked bar, oldest first:

| column     | unit               | meaning                                       |
| ---------- | ------------------ | --------------------------------------------- |
| `date`     | as in the data     | the bar's date                                |
| `cash`     | currency           | cash after the bar's fills                    |
| `position` | shares             | shares held after the bar's fills             |
| `close`    | currency per share | the bar's close                               |
| `equity`   | currency           | `cash + position * close` (a level, not a return) |

It returns a new DataFrame on every call, so changing it does not change the portfolio. Before the first `mark` it is empty, with the same columns.

The metrics will compute simple returns per bar from `equity`. Annualising them is done in the metrics, not here.

## Worked example

Start with 100,000. On bar 1 the broker fills a market buy of 100 shares at 100.10 with a commission of 6.005 (the first row of the [broker's worked example](execution.md#worked-example)), and the bar closes at 101:

| step                              | cash                                       | position | equity                                    |
| --------------------------------- | ------------------------------------------ | -------- | ----------------------------------------- |
| `Portfolio(cash=100_000)`         | 100,000                                    | 0        | 100,000                                   |
| `apply(fill)`                     | 100,000 − 100 × 100.10 − 6.005 = **89,983.995** | **100** | 100,000 (not marked yet)            |
| `mark(index=1, ..., close=101)`   | 89,983.995                                 | 100      | 89,983.995 + 100 × 101 = **100,083.995**  |

This example is tested in [`tests/test_portfolio.py`](../tests/test_portfolio.py).

The trade log, what happens to positions still open at the end, more than one instrument, dividends, splits, interest on cash, and margin or borrowing costs are not supported.
