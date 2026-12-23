import dataclasses

import numpy as np
import pytest

from bsqf_backtester.execution import Order
from bsqf_backtester.execution.order import next_order_id


def test_order_keeps_its_fields():
    order = Order(id=1, side="buy", size=100, limit=150.0, bar=4)

    assert (order.id, order.side, order.size, order.limit, order.bar) == (1, "buy", 100, 150.0, 4)


def test_market_order_has_no_limit():
    order = Order(id=1, side="sell", size=50, limit=None, bar=0)

    assert order.limit is None


def test_order_cannot_be_modified():
    order = Order(id=1, side="buy", size=100, limit=None, bar=0)

    with pytest.raises(dataclasses.FrozenInstanceError):
        order.size = 200


def test_next_order_id_never_repeats():
    ids = [next_order_id() for _ in range(5)]

    assert len(set(ids)) == 5
    assert ids == sorted(ids)


def test_invalid_side_raises_value_error():
    with pytest.raises(ValueError):
        Order(id=1, side="hold", size=100, limit=None, bar=0)


@pytest.mark.parametrize("size", [0, -5, 1.5, "100", True])
def test_invalid_size_raises_value_error(size):
    with pytest.raises(ValueError):
        Order(id=1, side="buy", size=size, limit=None, bar=0)


@pytest.mark.parametrize("limit", [0, -10, float("nan"), float("inf"), "150", True])
def test_invalid_limit_raises_value_error(limit):
    with pytest.raises(ValueError):
        Order(id=1, side="buy", size=100, limit=limit, bar=0)


def test_whole_number_limit_is_accepted():
    order = Order(id=1, side="buy", size=100, limit=150, bar=0)

    assert order.limit == 150


@pytest.mark.parametrize("size", [np.int64(100), np.int32(100)])
def test_numpy_whole_number_size_is_accepted_and_stored_as_int(size):
    order = Order(id=1, side="buy", size=size, limit=None, bar=0)

    assert order.size == 100
    assert type(order.size) is int


@pytest.mark.parametrize("limit", [np.float32(150.0), np.float64(150.0), np.int64(150)])
def test_numpy_limit_is_accepted_and_stored_as_float(limit):
    order = Order(id=1, side="buy", size=100, limit=limit, bar=0)

    assert order.limit == 150.0
    assert type(order.limit) is float


@pytest.mark.parametrize("size", [np.bool_(True), np.float32(100.0)])
def test_numpy_bool_or_decimal_size_raises_value_error(size):
    with pytest.raises(ValueError):
        Order(id=1, side="buy", size=size, limit=None, bar=0)


def test_numpy_bool_limit_raises_value_error():
    with pytest.raises(ValueError):
        Order(id=1, side="buy", size=100, limit=np.bool_(True), bar=0)
