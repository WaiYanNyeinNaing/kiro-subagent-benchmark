from app.pricing import apply_discount


def test_twenty_percent_off():
    assert apply_discount(100, 20) == 80.0


def test_zero_discount():
    assert apply_discount(50, 0) == 50.0
