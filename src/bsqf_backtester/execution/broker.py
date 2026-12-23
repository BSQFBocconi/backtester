from .costs import Commission, Slippage
from .fill import Rejection, Fill


class Broker:
    """Simulated broker: decides whether, at what price and at what cost an order fills.

    It does not hold cash or positions (that is the portfolio's job); it is given
    them so it can apply the trading rules (docs/execution.md#trading-rules).

    commission: a Commission (bps of the traded value + fixed fee per fill, in the
        price data's currency). Default Commission() charges nothing.
    slippage: a Slippage (bps, always against the trader). Default Slippage()
        leaves the price unchanged.
    """

    def __init__(self, commission=Commission(), slippage=Slippage()):
        self.commission = commission
        self.slippage = slippage


    def execute(self, orders, bar, index, cash, position):
        """Fill the open orders on one bar.

        An order placed on bar t fills at the earliest on bar t+1. Orders are
        processed oldest first, and each fill updates the running cash and
        position before the next order is checked against the trading rules.

        orders: open orders from earlier bars, oldest first. Not modified.
        bar: the current bar; needs open, high and low, in the price data's currency.
        index: position of the bar in the data (an integer).
        cash: cash available, in the price data's currency.
        position: shares held.

        Returns (fills, open_orders, rejections):
            fills: Fill objects, in the order they happened.
            open_orders: limit orders that did not fill on this bar.
            rejections: Rejection objects for orders refused by the trading rules.

        Raises ValueError if an order was placed on this bar or a later one.
        """
        fills = []
        open_orders = []
        rejected = []

        # A row of a DataFrame holds NumPy numbers (np.float64). Convert them to
        # plain floats, as Order does, so NumPy types don't spread to the
        # fills and from there to the portfolio.
        open_price = float(bar["open"])
        high = float(bar["high"])
        low = float(bar["low"])

        for order in orders:

            if index <= order.bar:
                raise ValueError(f"order placed on bar {order.bar} cannot fill on bar {index}: "
            "orders fill at the earliest on the next bar"
            )

            if order.limit is None:
                base_price = open_price
            else: # limit order
                limit_price = order.limit
                base_price = None
                if order.side == "buy": # buy limit order
                    if open_price <= limit_price:
                        base_price = open_price
                    elif low < limit_price:
                        base_price = limit_price
                else: # sell limit order
                    if open_price >= limit_price:
                        base_price = open_price
                    elif high > limit_price:
                        base_price = limit_price

            if base_price is None: 
                open_orders.append(order)
                continue 

            price = self.slippage.apply(order.side, base_price)
            if order.limit is not None: 
                price = min(price, limit_price) if order.side == "buy" else  max(price, limit_price)
            commission = self.commission.cost(order.size, price)

            if order.side == "buy": # buy order
                if order.size * price +commission > cash: # not enough cash
                    rejected.append(Rejection(order, index, price, "not enough cash"))
                    continue 
                cash -= order.size * price +commission
                position += order.size 
                fills.append(Fill(order, index, order.side, order.size, price, commission))
            else: # sell order
                if order.size > position:
                    rejected.append(Rejection(order, index, price, "not enough shares"))
                    continue 
                if cash+price*order.size-commission <0:
                    rejected.append(Rejection(order, index, price, "not enough cash after commissions"))
                    continue
                cash += price * order.size - commission 
                position -= order.size 
                fills.append(Fill(order, index, order.side, order.size, price, commission))


        return fills, open_orders, rejected 

                
