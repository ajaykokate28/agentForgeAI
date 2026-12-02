from contextlib import asynccontextmanager
from decimal import Decimal

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.database.models import Base, Customer, Order, Payment
from app.graph import service as graph_service
from app.rag import vector_store
from app.tools import customer_tools
from tests.auth_support import TEST_AUDIENCE, TEST_ISSUER, TEST_PUBLIC_KEY


@pytest.fixture(autouse=True)
def isolated_business_database(monkeypatch):
    monkeypatch.setattr(Settings, "AUTH_JWT_PUBLIC_KEY", TEST_PUBLIC_KEY)
    monkeypatch.setattr(Settings, "AUTH_JWT_ISSUER", TEST_ISSUER)
    monkeypatch.setattr(Settings, "AUTH_JWT_AUDIENCE", TEST_AUDIENCE)

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    test_session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    with test_session_factory.begin() as session:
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

    monkeypatch.setattr(
        customer_tools,
        "get_session_factory",
        lambda: test_session_factory,
    )
    monkeypatch.setattr(
        vector_store,
        "get_session_factory",
        lambda: test_session_factory,
    )

    checkpointer = InMemorySaver()

    @asynccontextmanager
    async def open_test_checkpointer():
        yield checkpointer

    monkeypatch.setattr(
        graph_service,
        "open_checkpointer",
        open_test_checkpointer,
    )
    yield test_session_factory
    engine.dispose()
