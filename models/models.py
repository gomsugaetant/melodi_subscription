from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)

from core.orm.model import BaseModel, Mapped, mapped_column
from modules.melodi_subscription.config import SubscriptionTables


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SubscriptionPlanModel(BaseModel):
    """Plan d'abonnement générique, réutilisable par tout module métier ou client final."""

    __tablename__ = SubscriptionTables.PLANS
    __table_args__ = (
        UniqueConstraint("code", name=f"uq_{SubscriptionTables.PLANS}_code"),
        CheckConstraint("price >= 0", name=f"ck_{SubscriptionTables.PLANS}_price_non_negative"),
        Index(f"ix_{SubscriptionTables.PLANS}_scope_active", "scope", "is_active"),
        Index(f"ix_{SubscriptionTables.PLANS}_external_ref", "external_ref"),
        Index(f"ix_{SubscriptionTables.PLANS}_product_id", "product_id"),
    )

    plan_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    product_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # VirtualFK -> melodi_product
    code: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    scope: Mapped[str] = mapped_column(String(50), default="generic", nullable=False)  # generic | platform | module | custom
    external_ref: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    pricing_model: Mapped[str] = mapped_column(String(32), default="fixed", nullable=False)  # fixed | per_unit | tiered
    price: Mapped[float] = mapped_column(Numeric(14, 2), default=0.00, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(10), default="XAF", nullable=False)
    billing_interval: Mapped[str] = mapped_column(String(32), default="monthly", nullable=False)  # monthly | quarterly | yearly | one_time
    trial_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    grace_days: Mapped[int] = mapped_column(Integer, default=14, nullable=False)
    entitlements_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), default=_utcnow, onupdate=_utcnow)


class SubscriptionModel(BaseModel):
    """Abonnement actif ou historique d'un souscripteur (VirtualFK sur subscriber_id)."""

    __tablename__ = SubscriptionTables.SUBSCRIPTIONS
    __table_args__ = (
        UniqueConstraint("reference", name=f"uq_{SubscriptionTables.SUBSCRIPTIONS}_reference"),
        CheckConstraint("quantity >= 1", name=f"ck_{SubscriptionTables.SUBSCRIPTIONS}_quantity_positive"),
        Index(f"ix_{SubscriptionTables.SUBSCRIPTIONS}_subscriber", "subscriber_type", "subscriber_id"),
        Index(f"ix_{SubscriptionTables.SUBSCRIPTIONS}_status_period", "status", "current_period_end"),
        Index(f"ix_{SubscriptionTables.SUBSCRIPTIONS}_plan_id", "plan_id"),
    )

    subscription_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    reference: Mapped[str] = mapped_column(String(64), nullable=False)
    plan_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey(f"{SubscriptionTables.PLANS}.plan_id", name=f"fk_{SubscriptionTables.SUBSCRIPTIONS}_plan_id"),
        nullable=False,
    )
    subscriber_type: Mapped[str] = mapped_column(String(50), default="organization", nullable=False)  # user | contact | organization | instance
    subscriber_id: Mapped[str] = mapped_column(String(120), nullable=False)
    subscriber_label: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)  # trialing | active | past_due | paused | cancelled | expired
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(14, 2), default=0.00, nullable=False)
    total_amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0.00, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(10), default="XAF", nullable=False)
    current_period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    current_period_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    grace_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), default=_utcnow, onupdate=_utcnow)


class SubscriptionItemModel(BaseModel):
    """Ligne additionnelle / add-on attachée à un abonnement (sièges, options, packs)."""

    __tablename__ = SubscriptionTables.SUBSCRIPTION_ITEMS
    __table_args__ = (
        Index(f"ix_{SubscriptionTables.SUBSCRIPTION_ITEMS}_subscription_id", "subscription_id"),
        Index(f"ix_{SubscriptionTables.SUBSCRIPTION_ITEMS}_product_id", "product_id"),
    )

    item_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    product_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)  # VirtualFK -> melodi_product
    subscription_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey(
            f"{SubscriptionTables.SUBSCRIPTIONS}.subscription_id",
            name=f"fk_{SubscriptionTables.SUBSCRIPTION_ITEMS}_subscription_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    code: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit_price: Mapped[float] = mapped_column(Numeric(14, 2), default=0.00, nullable=False)
    total_price: Mapped[float] = mapped_column(Numeric(14, 2), default=0.00, nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), default=_utcnow)


class SubscriptionBillingCycleModel(BaseModel):
    """Historique des cycles facturés d'un abonnement (VirtualFKs vers invoicing et payment)."""

    __tablename__ = SubscriptionTables.BILLING_CYCLES
    __table_args__ = (
        Index(f"ix_{SubscriptionTables.BILLING_CYCLES}_subscription_id", "subscription_id"),
        Index(f"ix_{SubscriptionTables.BILLING_CYCLES}_status", "status"),
    )

    cycle_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    subscription_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey(
            f"{SubscriptionTables.SUBSCRIPTIONS}.subscription_id",
            name=f"fk_{SubscriptionTables.BILLING_CYCLES}_subscription_id",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(14, 2), default=0.00, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(10), default="XAF", nullable=False)
    invoice_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    payment_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)  # pending | paid | failed | refunded
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"), default=_utcnow)
