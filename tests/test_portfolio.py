import pandas as pd
import pytest

from bsqf_backtester import Broker, Commission, Fill, Portfolio, Slippage
from bsqf_backtester.execution import Order
from bsqf_backtester.execution.order import next_order_id


COLUMNS = ["date", "cash", "position", "close", "equity"]


def make_fill(side, size=100, price=100.10, commission=6.005, bar=1):
    """A fill of an order placed on the bar before, with a fresh order id."""
    order = Order(id=next_order_id(), side=side, size=size, limit=None, bar=bar - 1)
    return Fill(order=order, bar=bar, side=side, size=size, price=price, commission=commission)


# Worked example (issue #19)

def test_worked_example_buy_then_mark():
    # start with 100,000; on bar 1 buy 100 at 100.10 with commission 6.005; close is 101
    portfolio = Portfolio(cash=100_000)
    portfolio.apply(make_fill("buy", size=100, price=100.10, commission=6.005, bar=1))
    portfolio.mark(index=1, date="2024-01-02", close=101)

    assert portfolio.cash == pytest.approx(89_983.995)       # 100,000 - 100 * 100.10 - 6.005
    assert portfolio.position == 100
    assert portfolio.equity == pytest.approx(100_083.995)    # 89,983.995 + 100 * 101


def test_worked_example_through_the_broker():
    # the same numbers, with the fill coming from the broker of issue #18
    broker = Broker(commission=Commission(bps=5, fixed=1), slippage=Slippage(bps=10))
    order = Order(id=next_order_id(), side="buy", size=100, limit=None, bar=0)
    bar = pd.Series({"open": 100.0, "high": 102.0, "low": 98.5, "close": 101.0})
    portfolio = Portfolio(cash=100_000)

    fills, _, _ = broker.execute([order], bar, 1, portfolio.cash, portfolio.position)
    for fill in fills:
        portfolio.apply(fill)
    portfolio.mark(index=1, date="2024-01-02", close=bar["close"])

    assert portfolio.cash == pytest.approx(89_983.995)
    assert portfolio.position == 100
    assert portfolio.equity == pytest.approx(100_083.995)


# Applying fills

def test_sell_raises_cash_and_lowers_position():
    portfolio = Portfolio(cash=100_000)
    portfolio.apply(make_fill("buy", size=100, price=100.0, commission=0.0, bar=1))
    portfolio.mark(index=1, date="2024-01-02", close=100.0)

    portfolio.apply(make_fill("sell", size=40, price=102.0, commission=3.0, bar=2))

    assert portfolio.cash == pytest.approx(90_000 + 40 * 102.0 - 3.0)   # cash += size * price - commission
    assert portfolio.position == 60


def test_buy_and_sell_on_the_same_bar_applied_in_order():
    portfolio = Portfolio(cash=100_000)
    portfolio.apply(make_fill("buy", size=100, price=100.0, commission=5.0, bar=1))
    portfolio.apply(make_fill("sell", size=30, price=101.0, commission=2.0, bar=1))
    portfolio.mark(index=1, date="2024-01-02", close=102.0)

    expected_cash = 100_000 - (100 * 100.0 + 5.0) + (30 * 101.0 - 2.0)
    assert portfolio.cash == pytest.approx(expected_cash)
    assert portfolio.position == 70
    assert portfolio.equity == pytest.approx(expected_cash + 70 * 102.0)


def test_selling_the_whole_position_leaves_only_cash():
    portfolio = Portfolio(cash=100_000)
    portfolio.apply(make_fill("buy", size=100, price=100.0, commission=0.0, bar=1))
    portfolio.mark(index=1, date="2024-01-02", close=100.0)
    portfolio.apply(make_fill("sell", size=100, price=110.0, commission=0.0, bar=2))
    portfolio.mark(index=2, date="2024-01-03", close=120.0)

    assert portfolio.position == 0
    assert portfolio.equity == portfolio.cash == pytest.approx(101_000)


# Equity

def test_new_portfolio_has_cash_only():
    portfolio = Portfolio(cash=50_000)

    assert portfolio.cash == 50_000
    assert portfolio.position == 0
    assert portfolio.equity == 50_000


def test_equity_equals_cash_while_position_is_zero():
    portfolio = Portfolio(cash=50_000)
    for index, close in enumerate([10.0, 12.5, 9.0]):
        portfolio.mark(index=index, date=f"2024-01-0{index + 1}", close=close)
        assert portfolio.equity == portfolio.cash == 50_000


def test_equity_is_only_updated_by_mark():
    portfolio = Portfolio(cash=100_000)
    portfolio.apply(make_fill("buy", size=100, price=100.10, commission=6.005, bar=1))

    # cash and position change straight away, equity waits for mark()
    assert portfolio.cash == pytest.approx(89_983.995)
    assert portfolio.position == 100
    assert portfolio.equity == 100_000

    portfolio.mark(index=1, date="2024-01-02", close=101)
    assert portfolio.equity == pytest.approx(100_083.995)


def test_cash_position_and_equity_cannot_be_set_from_outside():
    portfolio = Portfolio(cash=100_000)
    for name in ("cash", "position", "equity"):
        with pytest.raises(AttributeError):
            setattr(portfolio, name, 0)


# Starting cash

@pytest.mark.parametrize("cash", [0, -1, -100_000.0])
def test_cash_not_positive_raises(cash):
    with pytest.raises(ValueError):
        Portfolio(cash=cash)


@pytest.mark.parametrize("cash", ["100000", None, [100_000]])
def test_cash_not_a_number_raises(cash):
    with pytest.raises(TypeError):
        Portfolio(cash=cash)


def test_float_cash_is_accepted():
    assert Portfolio(cash=1_000.5).cash == 1_000.5


# Order of calls: no rewriting history

@pytest.mark.parametrize("index", [3, 2])
def test_mark_with_an_index_that_does_not_increase_raises(index):
    portfolio = Portfolio(cash=100_000)
    portfolio.mark(index=3, date="2024-01-04", close=100.0)

    with pytest.raises(ValueError):
        portfolio.mark(index=index, date="2024-01-05", close=100.0)


def test_failed_mark_does_not_add_a_row():
    portfolio = Portfolio(cash=100_000)
    portfolio.mark(index=3, date="2024-01-04", close=100.0)
    with pytest.raises(ValueError):
        portfolio.mark(index=3, date="2024-01-04", close=100.0)

    assert len(portfolio.equity_curve()) == 1


@pytest.mark.parametrize("fill_bar", [2, 1])
def test_fill_for_an_already_marked_bar_raises(fill_bar):
    portfolio = Portfolio(cash=100_000)
    portfolio.mark(index=2, date="2024-01-03", close=100.0)

    with pytest.raises(ValueError):
        portfolio.apply(make_fill("buy", bar=fill_bar))


def test_failed_fill_does_not_change_cash_or_position():
    portfolio = Portfolio(cash=100_000)
    portfolio.mark(index=2, date="2024-01-03", close=100.0)
    with pytest.raises(ValueError):
        portfolio.apply(make_fill("buy", bar=2))

    assert portfolio.cash == 100_000
    assert portfolio.position == 0


def test_fill_for_the_next_bar_is_allowed():
    portfolio = Portfolio(cash=100_000)
    portfolio.mark(index=2, date="2024-01-03", close=100.0)
    portfolio.apply(make_fill("buy", size=10, price=100.0, commission=0.0, bar=3))

    assert portfolio.position == 10


# Equity curve

def test_equity_curve_is_empty_before_the_first_mark():
    curve = Portfolio(cash=100_000).equity_curve()

    assert isinstance(curve, pd.DataFrame)
    assert list(curve.columns) == COLUMNS
    assert curve.empty


def test_equity_curve_has_one_row_per_mark_oldest_first():
    portfolio = Portfolio(cash=100_000)
    portfolio.mark(index=0, date="2024-01-01", close=100.0)
    portfolio.apply(make_fill("buy", size=100, price=100.10, commission=6.005, bar=1))
    portfolio.mark(index=1, date="2024-01-02", close=101.0)
    portfolio.mark(index=2, date="2024-01-03", close=99.0)

    curve = portfolio.equity_curve()

    assert list(curve.columns) == COLUMNS
    assert list(curve["date"]) == ["2024-01-01", "2024-01-02", "2024-01-03"]
    assert list(curve["position"]) == [0, 100, 100]
    assert list(curve["close"]) == [100.0, 101.0, 99.0]
    assert curve["cash"].tolist() == pytest.approx([100_000, 89_983.995, 89_983.995])
    assert curve["equity"].tolist() == pytest.approx([100_000, 100_083.995, 89_983.995 + 100 * 99.0])


def test_equity_curve_keeps_the_date_as_given():
    portfolio = Portfolio(cash=100_000)
    date = pd.Timestamp("2024-01-02")
    portfolio.mark(index=0, date=date, close=100.0)

    assert portfolio.equity_curve()["date"].iloc[0] == date


def test_equity_curve_returns_a_copy():
    portfolio = Portfolio(cash=100_000)
    portfolio.mark(index=0, date="2024-01-01", close=100.0)

    curve = portfolio.equity_curve()
    curve.loc[0, "equity"] = 0.0
    curve.loc[1] = ["2024-01-02", 0.0, 0, 0.0, 0.0]

    fresh = portfolio.equity_curve()
    assert len(fresh) == 1
    assert fresh.loc[0, "equity"] == 100_000
