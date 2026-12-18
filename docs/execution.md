# Execution

## Commission

`Commission` computes the fee charged on one fill (one executed buy or sell order). Import it from the package:

    from bsqf_backtester import Commission

### Formula

    fee = max(minimum, bps / 10_000 * size * price + fixed)

The fee is a percentage of the traded value (`size * price`) plus a flat amount per fill, and it is never lower than `minimum`. Buys and sells pay the same fee.

### Arguments and units

| argument  | default | unit                        | description                                                   |
| --------- | ------- | --------------------------- | ------------------------------------------------------------- |
| `bps`     | `0.0`   | basis points (1 bp = 0.01%) | share of the traded value: `bps=5` on €10,000 costs €5         |
| `fixed`   | `0.0`   | currency per fill           | flat fee added to every fill, whatever its size               |
| `minimum` | `0.0`   | currency per fill           | lowest fee charged on a fill, applied to the whole fee        |

All three must be numbers `>= 0`, otherwise `ValueError` is raised. `Commission()` with no arguments charges nothing, and is the default.

`cost(size, price)` takes the number of units traded and the fill price per unit, both `> 0` (otherwise `ValueError`), and returns the fee in the same currency as the price.

### Example

A broker charging 5 bps plus €1 per order, with a €2 minimum:

    commission = Commission(bps=5, fixed=1, minimum=2)

    commission.cost(size=100, price=100)  # 5 / 10_000 * 10_000 + 1 = 6.0
    commission.cost(size=1, price=50)     # 0.025 + 1 = 1.025, below the minimum, so 2

Commission is the only cost modelled for now. Different fees for buys and sells, tiered fees and taxes (e.g. stamp duty) are not supported, and `Commission` only computes the fee: removing it from cash is done by the broker and portfolio.
