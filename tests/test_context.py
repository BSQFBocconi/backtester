import numpy as np
import pandas as pd
import pytest

from bsqf_backtester import Strategy
from bsqf_backtester.execution import Order
from bsqf_backtester.strategy import StrategyContext

FIELDS = ["open", "high", "low", "close", "volume"]


@pytest.fixture
def data():
    """Five bars with easy prices: bar i closes at 100 + i."""
    return pd.DataFrame(
        {
            "date": pd.date_range("2026-01-05", periods=5, freq="D"),
            "open": [99.0, 100.0, 101.0, 102.0, 103.0],
            "high": [101.0, 102.0, 103.0, 104.0, 105.0],
            "low": [98.0, 99.0, 100.0, 101.0, 102.0],
            "close": [100.0, 101.0, 102.0, 103.0, 104.0],
            "volume": [1000.0, 1100.0, 1200.0, 1300.0, 1400.0],
        }
    )


# --- history -------------------------------------------------------------


def test_history_returns_last_n_values_oldest_first(data):
    ctx = StrategyContext(data=data, index=4, position=0)

    result = ctx.history("close", 3)

    assert isinstance(result, np.ndarray)
    np.testing.assert_array_equal(result, [102.0, 103.0, 104.0])


def test_history_includes_the_current_bar(data):
    ctx = StrategyContext(data=data, index=2)

    assert ctx.history("close", 1)[-1] == 102.0


@pytest.mark.parametrize("field", FIELDS)
def test_history_works_for_every_field(data, field):
    ctx = StrategyContext(data=data, index=4)

    np.testing.assert_array_equal(ctx.history(field, 2), data[field].iloc[3:5])


def test_history_returns_fewer_values_at_the_start(data):
    ctx = StrategyContext(data=data, index=1)

    np.testing.assert_array_equal(ctx.history("close", 50), [100.0, 101.0])


def test_history_never_includes_future_bars(data):
    for index in range(len(data)):
        # Overwrite every bar after the current one with an obvious fake price.
        poisoned = data.copy()
        poisoned.loc[index + 1 :, FIELDS] = 999.0
        ctx = StrategyContext(data=poisoned, index=index)

        for field in FIELDS:
            values = ctx.history(field, 100)
            assert len(values) == index + 1
            assert 999.0 not in values


def test_invalid_field_raises_value_error(data):
    ctx = StrategyContext(data=data, index=4)

    with pytest.raises(ValueError):
        ctx.history("price", 3)


@pytest.mark.parametrize("n", [0, -3, 2.5, True])
def test_invalid_n_raises_value_error(data, n):
    ctx = StrategyContext(data=data, index=4)

    with pytest.raises(ValueError):
        ctx.history("close", n)


def test_history_returns_a_copy(data):
    ctx = StrategyContext(data=data, index=4)

    values = ctx.history("close", 3)
    values[:] = 0.0  # a strategy changing the numbers it was given

    assert data["close"].iloc[4] == 104.0
    np.testing.assert_array_equal(ctx.history("close", 3), [102.0, 103.0, 104.0])


# --- position ------------------------------------------------------------


def test_position_returns_the_value_it_was_given(data):
    ctx = StrategyContext(data=data, index=0, position=100)

    assert ctx.position == 100


def test_position_is_zero_by_default(data):
    ctx = StrategyContext(data=data, index=0)

    assert ctx.position == 0


def test_position_cannot_be_changed_by_the_strategy(data):
    ctx = StrategyContext(data=data, index=0, position=100)

    with pytest.raises(AttributeError):
        ctx.position = 0


# --- creating the context ------------------------------------------------


@pytest.mark.parametrize("index", [-1, 5])
def test_index_outside_the_data_raises_value_error(data, index):
    with pytest.raises(ValueError):
        StrategyContext(data=data, index=index)


# --- placing orders ------------------------------------------------------


def test_buy_creates_a_market_order_on_the_current_bar(data):
    ctx = StrategyContext(data=data, index=2)

    order = ctx.buy(100)

    assert (order.side, order.size, order.limit, order.bar) == ("buy", 100, None, 2)
    assert ctx.open_orders == [order]


def test_sell_creates_a_market_order_on_the_current_bar(data):
    ctx = StrategyContext(data=data, index=2, position=100)

    order = ctx.sell(100)

    assert (order.side, order.size, order.limit, order.bar) == ("sell", 100, None, 2)
    assert ctx.open_orders == [order]


def test_buy_and_sell_accept_a_limit(data):
    ctx = StrategyContext(data=data, index=2, position=100)

    buy = ctx.buy(100, limit=150.0)
    sell = ctx.sell(50, limit=170.0)

    assert (buy.side, buy.limit) == ("buy", 150.0)
    assert (sell.side, sell.limit) == ("sell", 170.0)


def test_every_order_gets_a_different_id(data):
    first = StrategyContext(data=data, index=0)
    second = StrategyContext(data=data, index=1)

    orders = [first.buy(10), first.buy(10), second.sell(10)]

    assert len({order.id for order in orders}) == 3


def test_several_orders_on_one_bar_are_kept_in_order(data):
    ctx = StrategyContext(data=data, index=4)

    orders = [ctx.buy(100), ctx.buy(100, limit=150.0), ctx.sell(50, limit=170.0)]

    assert ctx.open_orders == orders


def test_position_is_unchanged_after_buy_and_sell(data):
    ctx = StrategyContext(data=data, index=4, position=100)

    ctx.buy(100)
    ctx.sell(30)

    assert ctx.position == 100


def test_selling_more_than_the_position_is_accepted(data):
    # Whether this is allowed is the broker's decision, not the context's.
    ctx = StrategyContext(data=data, index=4, position=100)

    order = ctx.sell(500)

    assert order in ctx.open_orders


@pytest.mark.parametrize("size", [0, -5, 1.5, "100", True])
def test_invalid_size_raises_value_error_and_places_nothing(data, size):
    ctx = StrategyContext(data=data, index=4, position=100)

    with pytest.raises(ValueError):
        ctx.buy(size)
    with pytest.raises(ValueError):
        ctx.sell(size)

    assert ctx.open_orders == []


@pytest.mark.parametrize("limit", [0, -10, float("nan"), "150", True])
def test_invalid_limit_raises_value_error_and_places_nothing(data, limit):
    ctx = StrategyContext(data=data, index=4, position=100)

    with pytest.raises(ValueError):
        ctx.buy(100, limit=limit)
    with pytest.raises(ValueError):
        ctx.sell(100, limit=limit)

    assert ctx.open_orders == []


# --- open orders and cancelling ------------------------------------------


def test_orders_passed_in_come_before_new_ones(data):
    waiting = Order(id=-1, side="buy", size=100, limit=95.0, bar=1)
    ctx = StrategyContext(data=data, index=4, open_orders=[waiting])

    new = ctx.buy(10)

    assert ctx.open_orders == [waiting, new]


def test_open_orders_is_empty_by_default(data):
    ctx = StrategyContext(data=data, index=0)

    assert ctx.open_orders == []


def test_open_orders_returns_a_copy(data):
    ctx = StrategyContext(data=data, index=4)
    order = ctx.buy(100)

    returned = ctx.open_orders
    returned.clear()  # a strategy changing the list it was given

    assert ctx.open_orders == [order]


def test_context_does_not_change_the_list_passed_in(data):
    waiting = [Order(id=-1, side="buy", size=100, limit=95.0, bar=1)]
    ctx = StrategyContext(data=data, index=4, open_orders=waiting)

    ctx.buy(10)
    ctx.cancel(waiting[0])

    assert len(waiting) == 1


def test_cancel_removes_the_order(data):
    ctx = StrategyContext(data=data, index=4)
    keep = ctx.buy(100)
    drop = ctx.buy(100, limit=150.0)

    ctx.cancel(drop)

    assert ctx.open_orders == [keep]


def test_cancel_works_on_orders_from_earlier_bars(data):
    waiting = Order(id=-1, side="buy", size=100, limit=95.0, bar=1)
    ctx = StrategyContext(data=data, index=4, open_orders=[waiting])

    ctx.cancel(waiting)

    assert ctx.open_orders == []


def test_cancelling_twice_raises_value_error(data):
    ctx = StrategyContext(data=data, index=4)
    order = ctx.buy(100)
    ctx.cancel(order)

    with pytest.raises(ValueError):
        ctx.cancel(order)


def test_cancelling_an_order_never_placed_raises_value_error(data):
    ctx = StrategyContext(data=data, index=4)
    stranger = Order(id=-1, side="buy", size=100, limit=None, bar=4)

    with pytest.raises(ValueError):
        ctx.cancel(stranger)


# --- the example from the issue ------------------------------------------


def test_example_from_the_issue_creates_the_right_orders(data):
    class Example(Strategy):
        def on_bar(self, ctx):
            ctx.buy(size=100)  # market order
            ctx.buy(size=100, limit=150.0)  # buy only at 150 or less
            ctx.sell(size=50, limit=170.0)  # sell only at 170 or more

    ctx = StrategyContext(data=data, index=4)
    Example().on_bar(ctx)

    summary = [(o.side, o.size, o.limit, o.bar) for o in ctx.open_orders]
    assert summary == [("buy", 100, None, 4), ("buy", 100, 150.0, 4), ("sell", 50, 170.0, 4)]
    assert ctx.position == 0


# --- NumPy numbers (from review) -----------------------------------------


def test_buy_accepts_numbers_computed_from_history(data):
    ctx = StrategyContext(data=data, index=4)
    closes = ctx.history("close", 5)

    size = (closes > 101).sum()  # np.int64(3): closes 102, 103 and 104
    order = ctx.buy(size, limit=np.float32(150.0))

    assert (order.size, order.limit) == (3, 150.0)


def test_history_accepts_a_numpy_whole_number(data):
    ctx = StrategyContext(data=data, index=4)

    np.testing.assert_array_equal(ctx.history("close", np.int64(3)), [102.0, 103.0, 104.0])


def test_cancelling_none_raises_value_error(data):
    ctx = StrategyContext(data=data, index=4)

    with pytest.raises(ValueError):
        ctx.cancel(None)
