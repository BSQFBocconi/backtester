"""How the broker fills the orders a strategy places.

The engine and the portfolio don't exist yet, so this script plays their part
by hand. On every bar it:

1. asks the broker to fill the orders placed on earlier bars (at this bar's open);
2. applies the fills to cash and position (the portfolio's job);
3. runs the strategy, which sees the new position and may place more orders.

The broker runs before the strategy: fills happen at the bar's open, while
on_bar runs after the bar has closed. So an order placed on bar t is filled at
the earliest on bar t + 1 (no look-ahead).

The bars are chosen so that each case happens once:
    bar 1: a market buy fills at the open, plus slippage and commission
    bar 2: a sell larger than the position is rejected; the limit buy at 99
           is not filled, because the low only touches 99
    bar 3: the limit buy fills at 99, after waiting two bars
    bar 4: a market sell of the whole position fills

Run it with:  uv run python examples/broker.py
"""

import pandas as pd

from bsqf_backtester import Broker, Commission, Slippage, Strategy, StrategyContext

# Five days of made-up prices, so the example needs no data file or internet.
data = pd.DataFrame(
    {
        "date": pd.date_range("2026-01-05", periods=5, freq="D"),
        "open": [100.0, 101.0, 100.5, 99.5, 100.0],
        "high": [101.0, 102.0, 101.0, 100.0, 101.0],
        "low": [99.5, 100.5, 99.0, 98.6, 99.8],
        "close": [100.5, 101.5, 99.5, 99.2, 100.6],
        "volume": [1000.0, 1200.0, 900.0, 1100.0, 1300.0],
    }
)


class BuyThenSell(Strategy):
    """Buy 10 shares at market and 10 more with a limit at 99, then sell.

    On bar 1 it tries to sell 20 shares while holding only 10: the second buy
    is still waiting. The context accepts the order; the broker rejects it.
    """

    def __init__(self):
        self.bar = -1  # the context does not give the bar number, so we count

    def on_bar(self, ctx):
        self.bar += 1
        if self.bar == 0:
            ctx.buy(size=10)  # market order: filled at the next bar's open
            ctx.buy(size=10, limit=99.0)  # filled only at 99 or cheaper
        elif self.bar == 1:
            ctx.sell(size=20)  # on purpose: only 10 shares are held
        elif self.bar == 3:
            ctx.sell(size=ctx.position)  # sell everything held


# 5 bps of the traded value + 1 per fill, and 10 bps of slippage, so the fill
# prices visibly differ from the open.
broker = Broker(commission=Commission(bps=5, fixed=1), slippage=Slippage(bps=10))
strategy = BuyThenSell()

cash = 5_000.0  # in the price data's currency
position = 0  # shares held
open_orders = []  # orders waiting to be filled, oldest first


def describe(order):
    kind = "market" if order.limit is None else f"limit {order.limit:.2f}"
    return f"order {order.id}: {order.side} {order.size}, {kind}, placed on bar {order.bar}"


print(f"start: cash {cash:,.2f}, position {position}")

for index in range(len(data)):
    bar = data.iloc[index]
    print(f"\nbar {index} ({bar['date']:%Y-%m-%d}): open {bar['open']}, high {bar['high']}, low {bar['low']}")

    # 1. The broker fills the orders placed on earlier bars.
    fills, open_orders, rejected = broker.execute(open_orders, bar, index, cash, position)

    # 2. The portfolio's job, done by hand: apply each fill to cash and position.
    for fill in fills:
        if fill.side == "buy":
            cash -= fill.size * fill.price + fill.commission
            position += fill.size
        else:
            cash += fill.size * fill.price - fill.commission
            position -= fill.size
        print(f"    filled   {describe(fill.order)} -> {fill.size} @ {fill.price:.2f}, commission {fill.commission:.2f}")
    for rejection in rejected:
        print(f"    rejected {describe(rejection.order)} -> {rejection.reason}")

    # 3. The strategy runs after the bar has closed and may place new orders.
    ctx = StrategyContext(data=data, index=index, position=position, open_orders=open_orders)
    strategy.on_bar(ctx)
    open_orders = ctx.open_orders
    for order in open_orders:
        if order.bar == index:
            print(f"    placed   {describe(order)}")

    print(f"    cash {cash:,.2f}, position {position}, {len(open_orders)} open order(s)")
