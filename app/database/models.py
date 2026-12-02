from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator
from pgvector.sqlalchemy import Vector

from app.rag.constants import EMBEDDING_DIMENSIONS


class Base(DeclarativeBase):
    pass


class EmbeddingVector(TypeDecorator[list[float]]):
    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(Vector(EMBEDDING_DIMENSIONS))
        return dialect.type_descriptor(JSON())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if len(value) != EMBEDDING_DIMENSIONS:
            raise ValueError(
                f"Embeddings must have {EMBEDDING_DIMENSIONS} dimensions."
            )
        return [float(dimension) for dimension in value]

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return [float(dimension) for dimension in value]


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("email", name="uq_customers_email"),
    )

    customer_id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(320))
    membership: Mapped[str] = mapped_column(String(50))


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("order_id", "customer_id", name="uq_orders_order_owner"),
        CheckConstraint("quantity > 0", name="ck_orders_quantity_positive"),
        CheckConstraint("amount >= 0", name="ck_orders_amount_nonnegative"),
    )

    order_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    customer_id: Mapped[int] = mapped_column(
        ForeignKey(
            "customers.customer_id",
            name="fk_orders_customer_id_customers",
            ondelete="RESTRICT",
        ),
        index=True,
    )
    product: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column()
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    order_status: Mapped[str] = mapped_column(String(50))
    days_since_purchase: Mapped[int | None] = mapped_column(nullable=True)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["order_id", "customer_id"],
            ["orders.order_id", "orders.customer_id"],
            name="fk_payments_order_owner",
            ondelete="RESTRICT",
        ),
        CheckConstraint("amount >= 0", name="ck_payments_amount_nonnegative"),
    )

    payment_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(100), index=True)
    customer_id: Mapped[int] = mapped_column()
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(50))


class PolicyChunk(Base):
    __tablename__ = "policy_chunks"
    __table_args__ = (
        UniqueConstraint("source", "chunk_index", name="uq_policy_chunks_source_index"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(255), index=True)
    chunk_index: Mapped[int] = mapped_column()
    content: Mapped[str] = mapped_column(Text())
    embedding: Mapped[list[float]] = mapped_column(EmbeddingVector())
