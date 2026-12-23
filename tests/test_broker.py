import dataclasses

import pandas as pd
import pytest

from bsqf_backtester import Broker, Commission, Fill, Rejection, Slippage
from bsqf_backtester.execution import Order
from bsqf_backtester.execution.order import next_order_id


# The bar used in the worked examples of issue #18: the orders were placed on
# bar 0 and are filled on bar 1.
BAR = pd.Series({"open": 100.0, "high": 102.0, "low": 98.5, "close": 101.0})
INDEX = 1

# Enough cash and shares that the trading rules never get in the way, for the
# tests that are only about prices.
LOTS_OF_CASH = 1_000_000.0
LOTS_OF_SHARES = 10_000


def make_order(side, size=100, limit=None, bar=0):
    """An order placed on bar 0 (by default), with a fresh id."""
    return Order(id=next_order_id(), side=side, size=size, limit=limit, bar=bar)


def example_broker():
    """The broker from the worked examples: 5 bps + 1 per fill, 10 bps slippage."""
    return Broker(commission=Commission(bps=5, fixed=1), slippage=Slippage(bps=10))


def execute_one(order, broker=None, cash=LOTS_OF_CASH, position=LOTS_OF_SHARES):
    """Run the broker on a single order, on BAR."""
    broker = broker or example_broker()
    return broker.execute([order], BAR, INDEX, cash, position)


# Worked examples (issue #18)

def test_market_buy_fills_at_open_plus_slippage():
    order = make_order("buy")

    fills, open_orders, rejected = execute_one(order)

    assert open_orders == [] and rejected == []
    [fill] = fills
    assert fill.price == pytest.approx(100.10)        # 100 * (1 + 10 bps)
    assert fill.commission == pytest.approx(6.005)    # 5 bps of 10,010 + 1


@pytest.mark.parametrize("limit, expected_price", [
    (99.0,   99.00),     # open above limit, low below it: base 99, slipped 99.099, capped to 99
    (101.0,  100.10),    # open below limit: base 100, slipped 100.10, still below the limit
    (100.05, 100.05),    # open below limit: base 100, slipped 100.10, capped to 100.05
])
def test_limit_buy_fill_price(limit, expected_price):
    order = make_order("buy", limit=limit)

    fills, open_orders, rejected = execute_one(order)

    assert open_orders == [] and rejected == []
    [fill] = fills
    assert fill.price == pytest.approx(expected_price)


def test_limit_buy_commission_uses_the_capped_price():
    order = make_order("buy", limit=99.0)

    [fill], _, _ = execute_one(order)

    assert fill.commission == pytest.approx(5 / 10_000 * 100 * 99.0 + 1)   # 5.95


def test_limit_buy_not_filled_when_low_only_touches_the_limit():
    order = make_order("buy", limit=98.5)    # low == 98.5

    fills, open_orders, rejected = execute_one(order)

    assert fills == [] and rejected == []
    assert open_orders == [order]


def test_limit_sell_not_filled_when_high_only_touches_the_limit():
    order = make_order("sell", limit=102.0)    # high == 102

    fills, open_orders, rejected = execute_one(order)

    assert fills == [] and rejected == []
    assert open_orders == [order]


def test_market_buy_rejected_when_cash_is_short():
    order = make_order("buy")

    # costs 10,010 + 6.005 in commission, more than the 10,000 available
    fills, open_orders, rejected = execute_one(order, cash=10_000.0)

    assert fills == [] and open_orders == []
    [rejection] = rejected
    assert rejection.order is order
    assert rejection.reason == "not enough cash"
    assert rejection.bar == INDEX
    assert rejection.price == pytest.approx(100.10)


# Limit sell, the mirror image of the limit buy

def test_market_sell_fills_at_open_minus_slippage():
    order = make_order("sell")

    [fill], _, _ = execute_one(order)

    assert fill.price == pytest.approx(99.90)        # 100 * (1 - 10 bps)


@pytest.mark.parametrize("limit, expected_price", [
    (99.0,  99.90),     # open above limit: base 100, slipped 99.90, still above the limit
    (100.0, 100.00),    # open equals limit: base 100, slipped 99.90, capped to 100
    (101.0, 101.00),    # open below limit, high above it: base 101, slipped 100.899, capped to 101
])
def test_limit_sell_fill_price(limit, expected_price):
    order = make_order("sell", limit=limit)

    fills, open_orders, rejected = execute_one(order)

    assert open_orders == [] and rejected == []
    [fill] = fills
    assert fill.price == pytest.approx(expected_price)


def test_limit_sell_above_the_high_stays_open():
    order = make_order("sell", limit=105.0)

    fills, open_orders, rejected = execute_one(order)

    assert fills == [] and rejected == []
    assert open_orders == [order]


def test_limit_buy_below_the_low_stays_open():
    order = make_order("buy", limit=95.0)

    fills, open_orders, rejected = execute_one(order)

    assert fills == [] and rejected == []
    assert open_orders == [order]


# No look-ahead

@pytest.mark.parametrize("order_bar", [INDEX, INDEX + 1])
def test_order_cannot_fill_on_its_own_bar_or_earlier(order_bar):
    order = make_order("buy", bar=order_bar)

    with pytest.raises(ValueError):
        execute_one(order)


# Trading rules: orders are checked oldest first, against the running cash and position

def test_second_buy_rejected_because_the_first_used_the_cash():
    first, second = make_order("buy"), make_order("buy")

    # each buy costs 10,016.005; 15,000 covers only one
    fills, open_orders, rejected = example_broker().execute(
        [first, second], BAR, INDEX, cash=15_000.0, position=0)

    assert [f.order for f in fills] == [first]
    assert [r.order for r in rejected] == [second]
    assert rejected[0].reason == "not enough cash"
    assert open_orders == []


def test_rejected_buy_does_not_use_cash():
    too_big, small = make_order("buy", size=1_000), make_order("buy", size=10)

    fills, _, rejected = example_broker().execute(
        [too_big, small], BAR, INDEX, cash=5_000.0, position=0)

    assert [r.order for r in rejected] == [too_big]
    assert [f.order for f in fills] == [small]


def test_sell_allowed_because_the_buy_before_it_filled():
    buy, sell = make_order("buy"), make_order("sell")

    fills, open_orders, rejected = example_broker().execute(
        [buy, sell], BAR, INDEX, cash=20_000.0, position=0)

    assert [f.order for f in fills] == [buy, sell]
    assert rejected == [] and open_orders == []


def test_sell_before_the_buy_is_rejected():
    sell, buy = make_order("sell"), make_order("buy")

    fills, _, rejected = example_broker().execute(
        [sell, buy], BAR, INDEX, cash=20_000.0, position=0)

    assert [r.order for r in rejected] == [sell]
    assert [f.order for f in fills] == [buy]


def test_selling_more_than_the_position_is_rejected():
    order = make_order("sell", size=100)

    fills, open_orders, rejected = execute_one(order, position=50)

    assert fills == [] and open_orders == []
    [rejection] = rejected
    assert rejection.order is order
    assert rejection.reason == "not enough shares"


def test_selling_exactly_the_position_is_allowed():
    order = make_order("sell", size=100)

    fills, _, rejected = execute_one(order, position=100)

    assert rejected == []
    assert [f.order for f in fills] == [order]


def test_sell_rejected_when_commission_pushes_cash_below_zero():
    # selling 1 share for 100 cannot pay a 1,000 fee with no cash
    broker = Broker(commission=Commission(fixed=1_000))
    order = make_order("sell", size=1)

    fills, _, rejected = execute_one(order, broker=broker, cash=0.0, position=1)

    assert fills == []
    [rejection] = rejected
    assert rejection.reason == "not enough cash after commissions"


def test_buy_costing_exactly_the_cash_is_allowed():
    # 100 shares at 100 with no costs: exactly 10,000
    order = make_order("buy")

    fills, _, rejected = execute_one(order, broker=Broker(), cash=10_000.0)

    assert rejected == []
    assert [f.order for f in fills] == [order]


# What execute returns

def test_unfilled_limit_order_is_returned_unchanged_and_others_are_not():
    filled = make_order("buy")
    rejected_order = make_order("sell", size=2 * LOTS_OF_SHARES)
    waiting = make_order("buy", limit=95.0)

    fills, open_orders, rejected = example_broker().execute(
        [filled, rejected_order, waiting], BAR, INDEX, LOTS_OF_CASH, LOTS_OF_SHARES)

    assert len(open_orders) == 1
    assert open_orders[0] is waiting
    assert [f.order for f in fills] == [filled]
    assert [r.order for r in rejected] == [rejected_order]


def test_open_orders_keep_their_order():
    first, second = make_order("buy", limit=95.0), make_order("sell", limit=105.0)

    _, open_orders, _ = example_broker().execute(
        [first, second], BAR, INDEX, LOTS_OF_CASH, LOTS_OF_SHARES)

    assert open_orders == [first, second]


def test_input_orders_list_is_not_modified():
    orders = [make_order("buy"), make_order("buy", limit=95.0), make_order("sell", size=2 * LOTS_OF_SHARES)]
    before = list(orders)

    example_broker().execute(orders, BAR, INDEX, LOTS_OF_CASH, LOTS_OF_SHARES)

    assert len(orders) == len(before)
    assert all(a is b for a, b in zip(orders, before))


def test_fill_records_the_order_details():
    order = make_order("sell", size=30)

    [fill], _, _ = execute_one(order)

    assert isinstance(fill, Fill)
    assert fill.order is order
    assert fill.bar == INDEX
    assert fill.side == "sell"
    assert fill.size == 30


@pytest.mark.parametrize("limit", [None, 99.0])
def test_prices_are_plain_floats_when_the_bar_is_a_pandas_row(limit):
    # BAR is a pandas Series, so its values are np.float64
    [fill], _, _ = execute_one(make_order("buy", limit=limit))
    _, _, [rejection] = execute_one(make_order("buy", limit=limit), cash=0.0)

    assert type(fill.price) is float
    assert type(fill.commission) is float
    assert type(rejection.price) is float


def test_fill_and_rejection_cannot_be_modified():
    [fill], _, _ = execute_one(make_order("buy"))
    _, _, [rejection] = execute_one(make_order("buy"), cash=0.0)

    assert isinstance(rejection, Rejection)
    with pytest.raises(dataclasses.FrozenInstanceError):
        fill.price = 0
    with pytest.raises(dataclasses.FrozenInstanceError):
        rejection.reason = "other"


def test_no_orders_gives_nothing():
    assert example_broker().execute([], BAR, INDEX, LOTS_OF_CASH, 0) == ([], [], [])


# Defaults

def test_default_broker_fills_market_order_at_the_open_for_free():
    order = make_order("buy")

    [fill], _, _ = execute_one(order, broker=Broker())

    assert fill.price == 100.0
    assert fill.commission == 0
