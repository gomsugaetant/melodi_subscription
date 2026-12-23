from __future__ import annotations

from typing import Any, Optional, TypedDict


class SubscriptionEventPayload(TypedDict, total=False):
    subscription_id: str
    reference: str
    plan_id: str
    product_id: Optional[str]
    plan_code: str
    scope: str
    external_ref: Optional[str]
    subscriber_type: str
    subscriber_id: str
    status: str
    quantity: int
    total_amount: float
    currency_code: str
    current_period_start: Optional[str]
    current_period_end: Optional[str]
    grace_until: Optional[str]
    billing_cycle_id: Optional[str]
    entitlements: dict[str, Any]
    metadata: dict[str, Any]
