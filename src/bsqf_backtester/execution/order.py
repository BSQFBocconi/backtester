"""The ``Order`` a strategy places with ``ctx.buy`` and ``ctx.sell``."""

import math
from dataclasses import dataclass
from itertools import count

SIDES = ("buy", "sell")

# One counter shared by the whole program, so no two orders ever get the same
# id, even when they are placed through different contexts.
_order_ids = count(start=1)


def next_order_id() -> int:
    """Return a new order id: 1, then 2, then 3, and so on."""
    return next(_order_ids)


@dataclass(frozen=True)
class Order:
    """An instruction to buy or sell, waiting to be filled by the broker.

    An order is queued, never filled on the bar it was placed: the earliest
    fill is the next bar (no look-ahead). It is immutable (``frozen=True``):
    to change an order, cancel it and place a new one.

    Args:
        id: unique number, so two otherwise identical orders can be told apart.
        side: ``"buy"`` or ``"sell"``.
        size: number of shares, a positive whole number. The direction is in
            ``side``, so the size is never negative.
        limit: limit price, in the same currency as the price data. ``None``
            means a market order (filled at the next bar's open).
        bar: index of the bar the order was placed on (0 is the first bar).

    Raises:
        ValueError: if ``side``, ``size`` or ``limit`` is invalid.
    """

    id: int
    side: str
    size: int
    limit: float | None
    bar: int

    def __post_init__(self) -> None:
        # The checks live here, so an invalid order can't exist at all,
        # whoever creates it (the strategy now, the engine later).
        if self.side not in SIDES:
            raise ValueError(f"side must be 'buy' or 'sell', got {self.side!r}")

        # bool is checked first because Python treats True as the number 1.
        if isinstance(self.size, bool) or not isinstance(self.size, int) or self.size < 1:
            raise ValueError(f"size must be a positive whole number, got {self.size!r}")

        if self.limit is not None:
            is_number = isinstance(self.limit, (int, float)) and not isinstance(self.limit, bool)
            # isfinite rejects nan and infinity, which are not real prices.
            if not is_number or not math.isfinite(self.limit) or self.limit <= 0:
                raise ValueError(f"limit must be a positive price or None, got {self.limit!r}")
