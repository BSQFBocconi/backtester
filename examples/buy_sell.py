"""How a strategy places, sees and cancels orders.

The engine doesn't exist yet, so this script plays the engine's part by hand:
it goes through the bars one at a time and carries the open orders from one
bar to the next. No order is ever filled here, because filling orders is the
broker's job: see examples/broker.py for that.

Run it with:  uv run python examples/buy_sell.py
"""

import pandas as pd

from bsqf_backtester import Strategy
from bsqf_backtester.strategy import StrategyContext

# Five days of made-up prices, so the example needs no data file or internet.
data = pd.DataFrame(
    {
        "date": pd.date_range("2026-01-05", periods=5, freq="D"),
        "open": [100.0, 101.0, 102.0, 101.0, 103.0],
        "high": [101.5, 102.5, 103.0, 102.0, 104.0],
        "low": [99.5, 100.5, 101.0, 100.0, 102.5],
        "close": [101.0, 102.0, 101.5, 101.8, 103.5],
        "volume": [1000.0, 1200.0, 900.0, 1100.0, 1300.0],
    }
)


class BuyTheDip(Strategy):
    """On the first bar, place a market buy and a limit buy 2% below the close.
    Cancel the limit order if it is still waiting after two more bars."""

    def __init__(self):
        self.limit_order = None  # kept so we can cancel it later
        self.bars_waited = 0

    def on_bar(self, ctx):
        if self.limit_order is None:
            close = ctx.history("close", 1)[-1]  # today's close
            ctx.buy(size=10)  # market order: filled at the next bar's open
            # Limit order: buy only at 2% below today's close, or cheaper.
            self.limit_order = ctx.buy(size=10, limit=round(close * 0.98, 2))
            return

        if self.limit_order in ctx.open_orders:
            self.bars_waited += 1
            if self.bars_waited == 2:
                ctx.cancel(self.limit_order)  # changed our mind


strategy = BuyTheDip()
open_orders = []  # the engine's list of orders waiting to be filled
position = 0  # nothing is filled in this example, so it stays 0

for index in range(len(data)):
    ctx = StrategyContext(data=data, index=index, position=position, open_orders=open_orders)
    strategy.on_bar(ctx)
    # After on_bar, the engine reads the open orders back: this single list
    # carries both new orders and cancellations to the next bar.
    open_orders = ctx.open_orders

    print(f"bar {index} ({data['date'].iloc[index]:%Y-%m-%d}): {len(open_orders)} open order(s)")
    for order in open_orders:
        kind = "market" if order.limit is None else f"limit {order.limit}"
        print(f"    order {order.id}: {order.side} {order.size} shares, {kind}, placed on bar {order.bar}")

# With the broker, the market order would be filled at bar 1's open and leave
# the list. Here it stays, because this script doesn't call the broker
# (examples/broker.py does).
