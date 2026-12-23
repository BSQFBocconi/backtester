# Execution

## Trading rules

- No leverage: you cannot buy with more cash than you have available.
- No short selling: you can only sell shares that you hold.
- No fractional shares: sizes are whole numbers.
- Cash is checked when the order is filled, not when it's placed.
- The cash check includes commissions and slippage.
- When there are several orders on the same bar, the orders are filled in FIFO order: oldest first, and cash and position are updated before the next order is checked.
- When an order is rejected, it is removed from the open orders and logged with the reason.
- No partial fills: if cash covers only part of an order, the full order is rejected.
- A sell is rejected if its commission would push cash below zero.

## Commission

`Commission` computes the fee charged on one fill (one executed buy or sell order). Import it from the package:

    from bsqf_backtester import Commission

### Formula

    fee = max(minimum, bps / 10_000 * size * price + fixed)

The fee is a percentage of the traded value (`size * price`) plus a flat amount per fill, and it is never lower than `minimum`. Buys and sells pay the same fee.

### Arguments and units

| argument  | default | unit                        | description                                            |
| --------- | ------- | --------------------------- | ------------------------------------------------------ |
| `bps`     | `0.0`   | basis points (1 bp = 0.01%) | share of the traded value: `bps=5` on €10,000 costs €5 |
| `fixed`   | `0.0`   | currency per fill           | flat fee added to every fill, whatever its size        |
| `minimum` | `0.0`   | currency per fill           | lowest fee charged on a fill, applied to the whole fee |

All three must be numbers `>= 0`, otherwise `ValueError` is raised. `Commission()` with no arguments charges nothing, and is the default.

`cost(size, price)` takes the number of units traded and the fill price per unit, both `> 0` (otherwise `ValueError`), and returns the fee in the same currency as the price.

### Example

A broker charging 5 bps plus €1 per order, with a €2 minimum:

    commission = Commission(bps=5, fixed=1, minimum=2)

    commission.cost(size=100, price=100)  # 5 / 10_000 * 10_000 + 1 = 6.0
    commission.cost(size=1, price=50)     # 0.025 + 1 = 1.025, below the minimum, so 2

Different fees for buys and sells, tiered fees and taxes (e.g. stamp duty) are not supported, and `Commission` only computes the fee: removing it from cash is done by the broker and portfolio.

## Slippage

`Slippage` computes the price an order actually fills at. In the backtest a market order fills at the bar's open price, but in reality you usually get a slightly worse price, because of the bid-ask spread and because the price moves while the order executes. Ignoring this makes strategies that trade often look better than they are. Import it from the package:

    from bsqf_backtester import Slippage

### Formula

Slippage always moves the price **against the trader**:

| side   | price after slippage         |                  |
| ------ | ---------------------------- | ---------------- |
| `buy`  | `price * (1 + bps / 10_000)` | you pay more     |
| `sell` | `price * (1 - bps / 10_000)` | you receive less |

### Arguments and units

| argument | default | unit                        | description                                                 |
| -------- | ------- | --------------------------- | ----------------------------------------------------------- |
| `bps`    | `0.0`   | basis points (1 bp = 0.01%) | how far the price moves against you: `bps=10` moves it 0.1% |

`bps` must be a number `>= 0`, otherwise `ValueError` is raised. `Slippage()` with no arguments leaves the price unchanged, and is the default.

`apply(side, price)` takes the side of the order (`"buy"` or `"sell"`) and the price per unit before slippage (`> 0`), and returns the price per unit after slippage, in the same currency. Any other `side`, or a `price <= 0`, raises `ValueError`.

### Example

With 10 bps of slippage, an order at €100.00:

    slippage = Slippage(bps=10)

    slippage.apply("buy", 100.00)   # 100 * (1 + 0.001) = 100.10
    slippage.apply("sell", 100.00)  # 100 * (1 - 0.001) = 99.90

### Limit orders

**A limit order never fills worse than its limit.** If the price after slippage is past the limit (above it for a buy, below it for a sell), the fill price is capped at the limit. `Slippage` does not know about order types, so this cap is applied by the broker, not by `apply`.

Slippage that depends on order size or volume (e.g. larger orders slipping more), and capping the order size at a fraction of the bar's volume, are not supported.

## Broker

`Broker` fills orders. On each bar it decides **whether** each open order fills, **at what price** and **at what cost**. It does not hold cash or positions, which are the portfolio's job. It is given the current cash and position only to apply the [trading rules](#trading-rules). Import it from the package:

    from bsqf_backtester import Broker, Commission, Slippage

### Usage

    broker = Broker(commission=Commission(bps=5, fixed=1), slippage=Slippage(bps=10))

    fills, open_orders, rejected = broker.execute(
        orders,          # open orders from earlier bars, oldest first
        bar=df.iloc[t],  # the current bar
        index=t,
        cash=cash,
        position=position,
    )

`Broker()` with no arguments uses `Commission()` and `Slippage()`, which cost nothing: a market order then fills exactly at the open with no fee.

See [`examples/broker.py`](../examples/broker.py) for a complete example, bar by bar: a market fill, a limit order that waits, and a rejection. Run it with `uv run python examples/broker.py`.

### Arguments and units

| argument     | of          | unit                    | description                                                                |
| ------------ | ----------- | ----------------------- | -------------------------------------------------------------------------- |
| `commission` | `Broker()`  | a `Commission`          | fee charged on each fill. Default `Commission()`, which charges nothing.   |
| `slippage`   | `Broker()`  | a `Slippage`            | price moved against the trader. Default `Slippage()`, which does nothing.  |
| `orders`     | `execute()` | list of `Order`         | open orders from earlier bars, oldest first. The list is not modified.     |
| `bar`        | `execute()` | prices, in currency     | the current bar. Needs `open`, `high` and `low` (e.g. a row of the data). |
| `index`      | `execute()` | bar number (an integer) | position of the bar in the data, 0 for the first bar.                      |
| `cash`       | `execute()` | currency                | cash available, in the same currency as the prices.                        |
| `position`   | `execute()` | shares                  | shares held.                                                               |

**No look-ahead:** an order placed on bar `t` fills at the earliest on bar `t + 1`. If an order's `bar` is `>= index`, `execute` raises `ValueError`. That would be a bug in the engine, not in the strategy.

### What it returns

`execute` returns three lists:

- `fills`: one `Fill` per executed order, in the order they happened;
- `open_orders`: the limit orders that did not fill on this bar, unchanged, ready to be passed in again on the next bar;
- `rejected`: one `Rejection` per order refused by the trading rules. Rejected orders are not in `open_orders`: they are gone.

A `Fill` (in `bsqf_backtester`) cannot be changed after it's created:

| field        | unit           | meaning                                                                  |
| ------------ | -------------- | ------------------------------------------------------------------------ |
| `order`      | an `Order`     | the order that was filled                                                |
| `bar`        | bar number     | the bar the order was filled on                                          |
| `side`       | —              | `"buy"` or `"sell"`, same as `order.side`                                |
| `size`       | shares         | always the full `order.size` (no partial fills)                          |
| `price`      | currency/share | fill price after slippage and the limit cap                              |
| `commission` | currency       | fee charged on this fill, from `Commission.cost(size, price)`            |

A `Rejection` has `order`, `bar`, `price` (the price per share the order would have filled at) and `reason`, one of:

| reason                                | when                                                     |
| ------------------------------------- | -------------------------------------------------------- |
| `"not enough cash"`                   | a buy costs more than the cash: `size * price + commission > cash` |
| `"not enough shares"`                 | a sell is larger than the position: `size > position`    |
| `"not enough cash after commissions"` | a sell's commission would push cash below zero           |

### Fill price, step by step

For each order, oldest first:

1. **Does it fill, and at what base price?** A market order always fills at the bar's open. A limit order follows the [fill rules](strategy.md#fill-rules): a buy at L fills at the open if `open <= L`, otherwise at L if `low < L`; a sell at L fills at the open if `open >= L`, otherwise at L if `high > L`. If the low or high only touches L, the order does not fill and stays in `open_orders`.
2. **Slippage:** `price = slippage.apply(side, base_price)`.
3. **Limit cap:** a limit buy pays at most L (`min(price, L)`), a limit sell receives at least L (`max(price, L)`). See [Limit orders](#limit-orders).
4. **Commission:** `commission.cost(size, price)`, on the price after steps 2 and 3.

Then the trading rules are checked. Cash and position are updated after each fill, before the next order is checked, so:

- of two buys on the same bar, the second can be rejected because the first used the cash;
- a sell placed after a buy can use the shares that buy just bought (a sell placed before it can't).

These running cash and position values stay inside `execute`: they are not returned. Applying the fills to cash and positions is the [portfolio](portfolio.md)'s job.

### Worked example

`Commission(bps=5, fixed=1)` and `Slippage(bps=10)`, on a bar with open 100, high 102 and low 98.5. Each order is for 100 shares, placed on the bar before, with plenty of cash and shares unless stated:

| order                          | base price         | after slippage | fill price | commission          |
| ------------------------------ | ------------------ | -------------- | ---------- | ------------------- |
| market buy                     | 100 (open)         | 100.10         | **100.10** | 5.005 + 1 = 6.005   |
| limit buy at 99                | 99 (low below 99)  | 99.099         | **99.00** (capped)  | 4.95 + 1 = 5.95 |
| limit buy at 101               | 100 (open ≤ 101)   | 100.10         | **100.10** | 6.005               |
| limit buy at 100.05            | 100 (open ≤ 100.05)| 100.10         | **100.05** (capped) | 5.0025 + 1 = 6.0025 |
| limit buy at 98.5              | low only touches   | —              | not filled, stays open | — |
| limit sell at 102              | high only touches  | —              | not filled, stays open | — |
| market buy, cash 10,000        | 100 (open)         | 100.10         | rejected: 10,010 + 6.005 > 10,000, `"not enough cash"` | — |

These rows are tested in [`tests/test_broker.py`](../tests/test_broker.py).

Stop orders, orders that expire automatically, partial fills, capping the size at the bar's volume and more than one instrument are not supported.
