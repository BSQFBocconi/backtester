# Writing a strategy

A strategy is a class that inherits from `Strategy` and implements one method, `on_bar(self, ctx)`. The backtester calls `on_bar` once for every bar, oldest first. Through `ctx` (the strategy context) the strategy reads data and places orders.

```python
from bsqf_backtester import Strategy


class MyStrategy(Strategy):
    def on_bar(self, ctx):
        closes = ctx.history("close", 50)   # last 50 closes, today included
        if len(closes) < 50:
            return                          # not enough data yet
        if ctx.position == 0:
            ctx.buy(size=100)
```

| | What it does |
|---|---|
| `ctx.history(field, n)` | Last `n` values of `open`, `high`, `low`, `close` or `volume`, oldest first, including the current bar. Fewer at the start of the data. |
| `ctx.position` | Number of shares held (`0` at the start). Read-only. |
| `ctx.buy(size, limit=None)` | Place a buy order. Returns the `Order`. |
| `ctx.sell(size, limit=None)` | Place a sell order. Returns the `Order`. |
| `ctx.open_orders` | Orders not yet filled or cancelled, oldest first (a copy). |
| `ctx.cancel(order)` | Remove an open order. |

`ctx` never shows data from after the current bar (no look-ahead).

## Placing orders

There are two kinds of order:

- **Market order**: `ctx.buy(size=100)`. Filled at the next bar's open, whatever the price.
- **Limit order**: `ctx.buy(size=100, limit=150.0)` buys only at 150 or less; `ctx.sell(size=50, limit=170.0)` sells only at 170 or more. It may wait several bars to be filled.

```python
def on_bar(self, ctx):
    ctx.buy(size=100)                    # market order
    ctx.buy(size=100, limit=150.0)       # buy only at 150 or less
    ctx.sell(size=50, limit=170.0)       # sell only at 170 or more
```

**An order is queued, not filled.** When `on_bar` runs, the current bar has already closed, so the earliest an order can be filled is the next bar. On the bar where you place it:

- `ctx.position` does not change after `ctx.buy(100)`: it still shows the shares actually held;
- the order has no fill price yet.

Several orders on the same bar are allowed. Each call returns an `Order` (in `bsqf_backtester.execution`), which cannot be changed after it's created:

| Field | Meaning |
|---|---|
| `id` | unique number, so two otherwise identical orders can be told apart |
| `side` | `"buy"` or `"sell"` |
| `size` | number of shares, always a positive whole number (the direction is in `side`) |
| `limit` | limit price, in the same currency as the price data; `None` for a market order |
| `bar` | index of the bar the order was placed on (0 is the first bar) |

`buy` and `sell` raise `ValueError` if `size` is not a positive whole number (`0`, `-5`, `1.5`, `"100"`, `True`) or if `limit` is given and is not a positive price (`0`, `-10`, `nan`, `"150"`, `True`).

NumPy numbers are accepted, since `ctx.history` returns NumPy arrays: `ctx.buy(size=(closes > 100).sum())` (an `np.int64`) and `limit=np.float32(150.0)` both work. They are stored as a plain `int` and `float`.

They do **not** check whether you have enough cash, whether you are selling more shares than you hold, or anything else about what is allowed. Those trading rules are applied by the broker when the order is filled, so `ctx.sell(size=500)` while holding 100 shares is accepted and queued.

## Seeing and cancelling orders

A limit order may wait many bars, so a strategy can see its waiting orders and change its mind:

```python
def on_bar(self, ctx):
    if self.limit_order in ctx.open_orders:      # still waiting
        ctx.cancel(self.limit_order)
```

- `ctx.open_orders` lists the orders passed in from earlier bars, then the ones placed on this bar. It returns a copy: changing the returned list does not change the context.
- `ctx.cancel(order)` removes an open order. Cancelling an order that isn't open (already filled, already cancelled, or never placed) raises `ValueError`.

After `on_bar`, the engine reads `ctx.open_orders` and uses it as the new list of waiting orders. That single list is how orders and cancellations get from the strategy to the engine.

See [`examples/buy_sell.py`](../examples/buy_sell.py) for a complete example: `uv run python examples/buy_sell.py`.

## Fill rules

These rules are applied by the broker (see [Broker](execution.md#broker) for how the fill price, slippage, commission and trading rules fit together). With bar data we only know each bar's open, high, low and close, not the order in which prices happened inside the bar, so the rules take the most cautious reading:

| Order | Filled on a bar when | Fill price |
|---|---|---|
| Market buy or sell | always, on the next bar | that bar's open |
| Limit buy at L | the bar opens at or below L | the open (better than L) |
| | otherwise, the bar's low goes below L | L |
| Limit sell at L | the bar opens at or above L | the open (better than L) |
| | otherwise, the bar's high goes above L | L |

- If the price **only touches** L (for a buy, the low is exactly L), the order is **not** filled. In real markets, other orders waiting at the same price are filled first; requiring the price to go *through* L avoids results that look better than reality.
- A limit order that isn't filled stays open for the next bar.
- An order is never filled on the bar it was placed.
