import pytest
from sqlalchemy.exc import OperationalError

from app.tools import customer_tools
from app.tools.customer_tools import (
    check_payment_status,
    check_refund_eligibility,
    get_customer_details,
    get_order_details,
)
from app.database.models import Order


def test_get_customer_details_returns_customer():
    result = get_customer_details(101)

    assert result["found"] is True
    assert result["customer"]["name"] == "Rahul"


def test_get_customer_details_handles_unknown_customer():
    result = get_customer_details(999)

    assert result["found"] is False


def test_get_order_details_returns_order():
    result = get_order_details("ORD-1001", customer_id=101)

    assert result["found"] is True
    assert result["order"]["product"] == "Laptop"


def test_order_lookup_retries_transient_database_connection_error(
    monkeypatch,
    isolated_business_database,
):
    attempts = 0

    def intermittent_session_factory():
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise OperationalError("SELECT", {}, RuntimeError("temporary disconnect"))
        return isolated_business_database

    monkeypatch.setattr(
        customer_tools,
        "get_session_factory",
        intermittent_session_factory,
    )

    result = get_order_details("ORD-1001", customer_id=101)

    assert result["found"] is True
    assert attempts == 2


def test_get_order_details_handles_unknown_order():
    result = get_order_details("ORD-9999", customer_id=101)

    assert result["found"] is False


def test_get_order_details_hides_order_owned_by_another_customer():
    result = get_order_details("ORD-1002", customer_id=101)

    assert result["found"] is False
    assert result["message"] == "No order found with ID ORD-1002"


def test_check_payment_status_returns_payment_for_order():
    result = check_payment_status("ORD-1001", customer_id=101)

    assert result["found"] is True
    assert result["payment"]["status"] == "Completed"


def test_check_payment_status_handles_order_without_payment():
    result = check_payment_status("ORD-9999", customer_id=101)

    assert result["found"] is False


def test_check_payment_status_hides_payment_owned_by_another_customer():
    result = check_payment_status("ORD-1002", customer_id=101)

    assert result["found"] is False


def test_check_refund_eligibility_for_eligible_order():
    result = check_refund_eligibility("ORD-1003", customer_id=101)

    assert result["eligible"] is True
    assert result["refund_amount"] == 600.0


@pytest.mark.parametrize(
    ("days_since_purchase", "eligible"),
    [(30, True), (31, False)],
)
def test_refund_window_boundary(
    isolated_business_database,
    days_since_purchase,
    eligible,
):
    with isolated_business_database.begin() as session:
        order = session.get(Order, "ORD-1003")
        order.days_since_purchase = days_since_purchase

    result = check_refund_eligibility("ORD-1003", customer_id=101)

    assert result["eligible"] is eligible
