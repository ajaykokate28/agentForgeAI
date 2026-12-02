from decimal import Decimal

from sqlalchemy import select

from app.database.models import Customer, Order, Payment
from app.database.session import get_session_factory


def seed_demo_data() -> None:
    with get_session_factory().begin() as session:
        has_existing_data = any(
            session.scalar(select(primary_key).limit(1)) is not None
            for primary_key in (
                Customer.customer_id,
                Order.order_id,
                Payment.payment_id,
            )
        )
        if has_existing_data:
            raise RuntimeError("Demo data can only be loaded into an empty database.")

        session.add_all(
            [
                Customer(
                    customer_id=101,
                    name="Rahul",
                    email="rahul@example.com",
                    membership="Gold",
                ),
                Customer(
                    customer_id=102,
                    name="Jane Smith",
                    email="jane.smith@example.com",
                    membership="Silver",
                ),
                Order(
                    order_id="ORD-1001",
                    customer_id=101,
                    product="Laptop",
                    quantity=1,
                    amount=Decimal("1200.00"),
                    order_status="Shipped",
                    days_since_purchase=5,
                ),
                Order(
                    order_id="ORD-1002",
                    customer_id=102,
                    product="Smartphone",
                    quantity=2,
                    amount=Decimal("1600.00"),
                    order_status="Processing",
                    days_since_purchase=None,
                ),
                Order(
                    order_id="ORD-1003",
                    customer_id=101,
                    product="Tablet",
                    quantity=1,
                    amount=Decimal("600.00"),
                    order_status="Delivered",
                    days_since_purchase=15,
                ),
                Payment(
                    payment_id="PAY-2001",
                    order_id="ORD-1001",
                    customer_id=101,
                    amount=Decimal("1200.00"),
                    status="Completed",
                ),
                Payment(
                    payment_id="PAY-2002",
                    order_id="ORD-1002",
                    customer_id=102,
                    amount=Decimal("1600.00"),
                    status="Pending",
                ),
                Payment(
                    payment_id="PAY-2003",
                    order_id="ORD-1003",
                    customer_id=101,
                    amount=Decimal("600.00"),
                    status="Completed",
                ),
            ]
        )


if __name__ == "__main__":
    seed_demo_data()
    print("Demo customer, order, and payment records created.")
