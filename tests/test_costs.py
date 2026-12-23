from bsqf_backtester import Commission, Slippage
import pytest


def test_zero_cost():
    commission = Commission()

    fee = commission.cost(50, 50)
    assert fee == 0

@pytest.mark.parametrize("bps, size, price, expected", [
    (10, 100, 20, 2.0),
    (15, 32, 64, 3.072),
    (1, 1000, 50, 5.0),
])
def test_bps_only(bps, size, price, expected):
    assert Commission(bps=bps).cost(size, price) == pytest.approx(expected)

@pytest.mark.parametrize("fixed, size, price", [
    (10, 100, 20),
    (15, 32, 64),
    (1, 1000, 50),
    (0.2, 100000, 90),
    (1.5, 1, 0.01),
])
def test_fixed_only(fixed, size, price):
    assert Commission(fixed=fixed).cost(size, price) == fixed

@pytest.mark.parametrize("bps, fixed, size, price, expected", [
    (1,   10,  100,     20,   10.2),        # 0.2 + 10
    (16,  15,  32,      64,   18.2768),     # 3.2768 + 15
    (0.1, 1,   1000,    50,   1.5),         # 0.5 + 1
    (72,  0.2, 100_000, 90,   64_800.2),    # 64,800 + 0.2
    (17,  1.5, 1,       0.01, 1.500017),    # 0.000017 + 1.5
])
def test_bps_fixed(bps, fixed, size, price, expected):
    assert Commission(bps=bps, fixed=fixed).cost(size, price) == pytest.approx(expected)

@pytest.mark.parametrize("bps, fixed, minimum, size, price, expected", [
    (10, 1, 5, 100,  20, 5),     # fee 2 + 1 = 3 is below the minimum, so 5 is charged
    (10, 0, 5, 250,  20, 5),     # fee 5 equals the minimum exactly
    (0,  0, 2, 1,    1,  2),     # minimum alone, tiny trade
])
def test_minimum_applies_when_fee_is_lower(bps, fixed, minimum, size, price, expected):
    commission = Commission(bps=bps, fixed=fixed, minimum=minimum)
    assert commission.cost(size, price) == pytest.approx(expected)


@pytest.mark.parametrize("bps, fixed, minimum, size, price, expected", [
    (10, 1, 5, 1000, 20, 21),    # fee 20 + 1 = 21 is above the minimum
    (10, 0, 5, 300,  20, 6),     # fee 6, just above the minimum
])
def test_minimum_ignored_when_fee_is_higher(bps, fixed, minimum, size, price, expected):
    commission = Commission(bps=bps, fixed=fixed, minimum=minimum)
    assert commission.cost(size, price) == pytest.approx(expected)


def test_negative_values():
    with pytest.raises(ValueError):
        Commission(bps=-1)
    with pytest.raises(ValueError):
        Commission(fixed=-5)
    with pytest.raises(ValueError):
        Commission(minimum=-0.2)

def test_invalid_cost():
    with pytest.raises(ValueError):
        Commission().cost(size=0, price=1)
    with pytest.raises(ValueError):
        Commission().cost(size=1, price=0)
    with pytest.raises(ValueError):
        Commission().cost(size=-5, price=1)
    with pytest.raises(ValueError):
        Commission().cost(size=1, price=-1)
        
        
def test_zero_slippage():
    assert Slippage().apply("buy", 50) == 50
    assert Slippage().apply("sell", 20) == 20
    assert Slippage().apply("sell", 1292) == 1292

@pytest.mark.parametrize("bps, price, expected", [
    (1,  1,   1.0001),     # 1 * (1 + 0.0001)
    (1,  10,  10.001),
    (1,  100, 100.01),
    (1,  29,  29.0029),
    (10, 100, 100.10),     # example from the issue: buying at 100 fills at 100.10
])
def test_buy(bps, price, expected):
    assert Slippage(bps).apply("buy", price=price) == pytest.approx(expected)

@pytest.mark.parametrize("bps, price, expected", [
    (1,  1,   0.9999),     # 1 * (1 - 0.0001)
    (1,  10,  9.999),
    (1,  100, 99.99),
    (1,  29,  28.9971),
    (10, 100, 99.90),
])
def test_sell(bps, price, expected):
    assert Slippage(bps).apply("sell", price=price) == pytest.approx(expected)

def test_invalid():
    with pytest.raises(ValueError):
        Slippage(bps=-1).apply("buy", 50)
    with pytest.raises(ValueError):
        Slippage(bps=1).apply("buy", -1)
    with pytest.raises(ValueError):
        Slippage(bps=1).apply("buyyy", 50)
    