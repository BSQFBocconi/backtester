
class Commission:
    def __init__(self, bps=0.0, fixed=0.0, minimum=0.0):
        for inpt in [bps, fixed, minimum]:
            if inpt < 0:
                raise ValueError(f"{inpt} cannot be negative!")
        self.bps = bps # basis point (1 bp = 0.01%)
        self.fixed = fixed
        self.minimum = minimum

    def cost(self, size, price):
        """
        Calculates the commission charged on one fill, given the quantity and price of the asset.

        The fee is the same for buys and sells (at least for now).

        Formula:
            fee = max(minimum, bps / 10_000 * size * price + fixed)

        So the fee is a percentage of the traded value plus a fixed amount per fill,
        and it is never lower than `minimum`.

        Args (set in __init__):
            bps:     commission in basis points of traded value (1 bp = 0.01%, so
                    bps=10 means 0.1% of size * price). Default 0.
            fixed:   flat fee per fill, in the same currency as the price. Default 0.
            minimum: lowest fee charged per fill, in the same currency as the price.
                    It applies to the whole fee (bps part + fixed part). Default 0.
            All three must be numbers >= 0, otherwise ValueError is raised.
            Commission() with no arguments charges nothing.

        Args (cost):
            size:  number of units traded. Must not be 0.
            price: fill price per unit, in the account currency. Must be > 0.

        Returns:
            The fee for this fill, in the same currency as the price.

        Raises:
            ValueError: if size is 0 or price <= 0.
        """

        if price <= 0:
            raise ValueError("The price must be strictly positive!")
        if size <= 0:
            raise ValueError("The quantity must be strictly positive!")
            # because we are applying the same fee to sell and buy 
        fee = max(self.minimum, (self.bps / 10000) * size * price +self.fixed)

        return fee 

class Slippage: 
    def __init__(self, bps=0.0):
        if not isinstance(bps, (int, float)): 
            raise ValueError("bps should be a number (integer or float)")

        if bps < 0:
            raise ValueError(f"The slippage must be used with a positive bps, you were trying to use bps={bps}!")

        self.bps = bps

    def apply(self, side, price):
        """
        Returns the fill price after slippage, given the side of the trade and the price.

        Slippage models the bid-ask spread and the price moving while the order
        executes. It always moves the price against the trader: a buy pays more,
        a sell receives less.

        Formula:
            buy:  fill_price = price * (1 + bps / 10_000)
            sell: fill_price = price * (1 - bps / 10_000)

        Example:
            Slippage(bps=10).apply("buy", 100.00)  -> 100.10
            Slippage(bps=10).apply("sell", 100.00) -> 99.90

        Limit orders never fill worse than their limit: the broker caps the price
        after slippage at the limit price. That cap is applied by the broker, not here.

        Args (set in __init__):
            bps: slippage in basis points of the price (1 bp = 0.01%, so bps=10
                 means the price moves by 0.1%). Must be a number >= 0, otherwise
                 ValueError is raised. Default 0.
            Slippage() with no arguments returns the price unchanged.

        Args (apply):
            side:  "buy" or "sell".
            price: price per unit before slippage, in the account currency. Must be > 0.

        Returns:
            The price per unit after slippage, in the same currency as the price.

        Raises:
            ValueError: if side is not "buy" or "sell", or price <= 0.
        """
        if price <= 0:
            raise ValueError(f"The price should be positive, the price you set is {price}")

        if side == "buy":
            return price * (1+self.bps/10000)
        elif side == "sell":
            return price * (1-self.bps/10000)
        else: 
            raise ValueError("Warning: the only options for the side are: buy and sell. The returned value is 0 as none of the two was applied!")
