"""The ``StrategyContext`` passed to ``Strategy.on_bar`` on every bar."""

import numbers
from collections.abc import Iterable

import numpy as np
import pandas as pd

from ..execution.order import Order, next_order_id

FIELDS = ("open", "high", "low", "close", "volume")


class StrategyContext:
    """What a strategy can see and do on the current bar.

    The engine creates a context for every bar and passes it to
    ``Strategy.on_bar``. It only gives access to data up to and including
    the current bar, never later bars (no look-ahead). Orders placed through
    it are queued, not filled: the earliest fill is the next bar.

    Args:
        data: price table with one row per bar, oldest first, and the
            columns ``open``, ``high``, ``low``, ``close`` and ``volume``.
        index: position of the current bar in ``data`` (0 is the first bar).
        position: number of shares currently held.
        open_orders: orders placed on earlier bars that are still waiting to
            be filled, oldest first. Passed in by the engine.

    Example::

        ctx = StrategyContext(data=df, index=4, position=0)
        ctx.history("close", 3)  # closes of bars 2, 3 and 4
        ctx.buy(size=100)        # market order, filled at bar 5's open
    """

    def __init__(
        self,
        data: pd.DataFrame,
        index: int,
        position: int = 0,
        open_orders: Iterable[Order] = (),
    ) -> None:
        if not 0 <= index < len(data):
            raise ValueError(
                f"index must be between 0 and {len(data) - 1}, got {index}"
            )
        self._data = data
        self._index = index
        self._position = position
        # Our own list, so later changes here never touch the engine's list.
        self._open_orders = list(open_orders)

    @property
    def position(self) -> int:
        """Number of shares currently held (0 at the start)."""
        return self._position

    def history(self, field: str, n: int) -> np.ndarray:
        """Return the last ``n`` values of ``field``, oldest first.

        The current bar is included; later bars never are. At the start of
        the data, when fewer than ``n`` bars exist, only the available bars
        are returned.

        Args:
            field: ``"open"``, ``"high"``, ``"low"``, ``"close"`` or ``"volume"``.
            n: how many bars to return, counting back from the current one.

        Raises:
            ValueError: if ``field`` is not one of the columns above, or
                ``n`` is not a positive whole number.
        """
        if field not in FIELDS:
            raise ValueError(f"unknown field {field!r}, expected one of {FIELDS}")
        # Same rule as an order's size: NumPy integers are fine, bools are not.
        if isinstance(n, bool) or not isinstance(n, numbers.Integral) or n < 1:
            raise ValueError(f"n must be a positive whole number, got {n!r}")

        start = max(0, self._index - n + 1)
        end = self._index + 1  # stop right after the current bar: no look-ahead
        return self._data[field].iloc[start:end].to_numpy(copy=True)

    def buy(self, size: int, limit: float | None = None) -> Order:
        """Place an order to buy ``size`` shares.

        The order is queued, not filled: ``position`` does not change now.
        The broker fills it on a later bar (see ``docs/strategy.md``).

        Args:
            size: number of shares, a positive whole number.
            limit: highest price you accept to pay, in the same currency as
                the price data. ``None`` (the default) places a market order,
                filled at the next bar's open.

        Returns:
            The new ``Order``. Keep it if you may want to ``cancel`` it later.

        Raises:
            ValueError: if ``size`` is not a positive whole number, or
                ``limit`` is given and is not a positive price.
        """
        return self._place("buy", size, limit)

    def sell(self, size: int, limit: float | None = None) -> Order:
        """Place an order to sell ``size`` shares.

        Works like ``buy``. ``limit`` is the lowest price you accept to
        receive. Selling more shares than ``position`` is accepted here:
        whether it is allowed is the broker's decision (trading rules).

        Raises:
            ValueError: if ``size`` is not a positive whole number, or
                ``limit`` is given and is not a positive price.
        """
        return self._place("sell", size, limit)

    def _place(self, side: str, size: int, limit: float | None) -> Order:
        """Create an order on the current bar and add it to the open orders."""
        # Order checks side, size and limit itself and raises ValueError.
        order = Order(id=next_order_id(), side=side, size=size, limit=limit, bar=self._index)
        self._open_orders.append(order)
        return order

    @property
    def open_orders(self) -> list[Order]:
        """Orders not yet filled or cancelled, oldest first.

        Includes the orders passed in from earlier bars and the ones placed
        on this bar. Returns a copy: changing it does not change the context.
        """
        return list(self._open_orders)

    def cancel(self, order: Order) -> None:
        """Remove ``order`` from the open orders.

        Raises:
            ValueError: if the order is not open (already filled, already
                cancelled, or never placed).
        """
        if order not in self._open_orders:
            # repr, not order.id: the argument may not be an Order at all (None).
            raise ValueError(f"{order!r} is not an open order, so it can't be cancelled")
        self._open_orders.remove(order)
