from app.services.bidding_service import compute_bid_amount


def test_first_bid_uses_starting_bid_when_higher_than_step():
    assert compute_bid_amount(starting_bid=500, current_bid=0, step=100) == 500


def test_first_bid_uses_step_when_higher_than_starting_bid():
    assert compute_bid_amount(starting_bid=50, current_bid=0, step=100) == 100


def test_subsequent_bid_adds_step_to_current_bid():
    assert compute_bid_amount(starting_bid=100, current_bid=900, step=100) == 1000
