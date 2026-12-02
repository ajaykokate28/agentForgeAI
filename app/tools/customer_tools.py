from sqlalchemy import select
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.orm import Session
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.database.models import Customer, Order, Payment
from app.database.session import get_session_factory


_retry_transient_read = retry(
    retry=retry_if_exception_type((InterfaceError, OperationalError)),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=0.1, min=0.1, max=0.5),
    reraise=True,
)


def _customer_data(customer: Customer) -> dict:
    return {
        "customer_id": customer.customer_id,
        "name": customer.name,
        "email": customer.email,
        "membership": customer.membership,
    }


def _order_data(order: Order) -> dict:
    return {
        "order_id": order.order_id,
        "customer_id": order.customer_id,
        "product": order.product,
        "quantity": order.quantity,
        "amount": float(order.amount),
        "order_status": order.order_status,
        "days_since_purchase": order.days_since_purchase,
    }


def _payment_data(payment: Payment) -> dict:
    return {
        "payment_id": payment.payment_id,
        "order_id": payment.order_id,
        "customer_id": payment.customer_id,
        "amount": float(payment.amount),
        "status": payment.status,
    }


def _find_order(
    session: Session,
    order_id: str,
    customer_id: int,
) -> Order | None:
    return session.scalar(
        select(Order).where(
            Order.order_id == order_id,
            Order.customer_id == customer_id,
        )
    )


def _find_payment(
    session: Session,
    order_id: str,
    customer_id: int,
) -> Payment | None:
    return session.scalar(
        select(Payment)
        .where(
            Payment.order_id == order_id,
            Payment.customer_id == customer_id,
        )
        .order_by(Payment.payment_id)
        .limit(1)
    )


@_retry_transient_read
def get_customer_details(customer_id: int) -> dict:
    with get_session_factory()() as session:
        customer = session.get(Customer, customer_id)
        if customer is None:
            return {
                "found": False,
                "message": f"No customer found with ID {customer_id}",
            }
        return {"found": True, "customer": _customer_data(customer)}


@_retry_transient_read
def get_order_details(order_id: str, customer_id: int) -> dict:
    with get_session_factory()() as session:
        order = _find_order(session, order_id, customer_id)
        if order is None:
            return {
                "found": False,
                "message": f"No order found with ID {order_id}",
            }
        return {"found": True, "order": _order_data(order)}


@_retry_transient_read
def check_payment_status(order_id: str, customer_id: int) -> dict:
    """Check the payment status for an order owned by the customer."""
    with get_session_factory()() as session:
        payment = _find_payment(session, order_id, customer_id)
        if payment is None:
            return {
                "found": False,
                "message": f"No payment found for order ID {order_id}",
            }
        return {"found": True, "payment": _payment_data(payment)}


@_retry_transient_read
def check_refund_eligibility(order_id: str, customer_id: int) -> dict:
    """Check refund rules for an order owned by the customer."""
    with get_session_factory()() as session:
        order = _find_order(session, order_id, customer_id)
        if order is None:
            return {
                "eligible": False,
                "message": f"Order not found with ID {order_id}",
            }

        payment = _find_payment(session, order_id, customer_id)
        if payment is None:
            return {
                "eligible": False,
                "message": f"Payment record not found for order ID {order_id}",
            }

        if payment.status != "Completed":
            return {
                "eligible": False,
                "message": f"Payment was not successful for order ID {order_id}",
            }
        if order.order_status != "Delivered":
            return {
                "eligible": False,
                "message": f"Order ID {order_id} has not been delivered yet",
            }
        if order.days_since_purchase is None:
            return {
                "eligible": False,
                "message": f"Purchase date is unavailable for order ID {order_id}",
            }
        if order.days_since_purchase > 30:
            return {
                "eligible": False,
                "message": f"Refund period has expired for order ID {order_id}",
            }
        return {
            "eligible": True,
            "reason": "Order is eligible for a refund",
            "refund_amount": float(order.amount),
        }
