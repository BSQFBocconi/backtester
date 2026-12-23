from dataclasses import dataclass


# change "Order" as soon as the class is created

@dataclass(frozen=True)
class Fill: 
    """One executed order.

    order: the Order that was filled.
    bar: index of the bar the order was filled on.
    side: "buy" or "sell", same as order.side.
    size: shares filled, always the full order.size (no partial fills).
    price: fill price per share after slippage and the limit cap,
        in the price data's currency.
    commission: fee charged on this fill, in the price data's currency
        (from Commission.cost).
    """
    order: "Order" 
    bar: int
    side: str
    size: int 
    price: float
    commission: float

@dataclass(frozen=True)
class Rejection:
    """An order refused by the trading rules (see docs/execution.md#trading-rules).

    order: the Order that was refused.
    bar: index of the bar where the order was refused.
    price: price per share the order would have filled at (after slippage and
        the limit cap), in the price data's currency.
    reason: why the order was refused, one of:
        "not enough cash": a buy costs more than the cash available;
        "not enough shares": a sell is larger than the position held;
        "not enough cash after commissions": a sell's commission would push
            cash below zero.
    """
    order: "Order"
    bar: int
    price: float
    reason: str


