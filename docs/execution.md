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
