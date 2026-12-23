from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, select

from core.error_tracking import MelodiBusinessError
from modules.melodi_subscription.models.models import (
    SubscriptionBillingCycleModel,
    SubscriptionItemModel,
    SubscriptionModel,
    SubscriptionPlanModel,
)
from modules.melodi_subscription.services.plan_service import (
    SubscriptionPlanService,
    _safe_json_dumps,
    _safe_json_loads,
)

INTERVAL_DAYS = {
    "monthly": 30,
    "quarterly": 90,
    "yearly": 365,
    "one_time": None,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _compute_period_end(start: datetime, billing_interval: str) -> Optional[datetime]:
    days = INTERVAL_DAYS.get(billing_interval)
    if days is None:
        return None
    return start + timedelta(days=days)


class SubscriptionService:
    """Service métier autonome de gestion du cycle de vie des abonnements."""

    def __init__(self, app, module=None):
        self.app = app
        self.module = module
        self.plan_service = SubscriptionPlanService(app, module)

    @staticmethod
    def to_dict(
        sub: SubscriptionModel,
        plan: Optional[SubscriptionPlanModel] = None,
        items: Optional[list[SubscriptionItemModel]] = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "subscription_id": sub.subscription_id,
            "reference": sub.reference,
            "plan_id": sub.plan_id,
            "subscriber_type": sub.subscriber_type,
            "subscriber_id": sub.subscriber_id,
            "subscriber_label": sub.subscriber_label or sub.subscriber_id,
            "status": sub.status,
            "quantity": int(sub.quantity or 1),
            "unit_price": float(sub.unit_price or 0),
            "total_amount": float(sub.total_amount or 0),
            "currency_code": sub.currency_code,
            "current_period_start": sub.current_period_start.isoformat() if sub.current_period_start else None,
            "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None,
            "trial_ends_at": sub.trial_ends_at.isoformat() if sub.trial_ends_at else None,
            "grace_until": sub.grace_until.isoformat() if sub.grace_until else None,
            "auto_renew": bool(sub.auto_renew),
            "cancel_at_period_end": bool(sub.cancel_at_period_end),
            "cancelled_at": sub.cancelled_at.isoformat() if sub.cancelled_at else None,
            "cancellation_reason": sub.cancellation_reason,
            "metadata": _safe_json_loads(sub.metadata_json, {}),
            "created_at": sub.created_at.isoformat() if sub.created_at else None,
            "updated_at": sub.updated_at.isoformat() if sub.updated_at else None,
        }
        if plan is not None:
            payload["product_id"] = plan.product_id
            payload["plan_code"] = plan.code
            payload["plan_name"] = plan.name
            payload["scope"] = plan.scope
            payload["external_ref"] = plan.external_ref
            payload["billing_interval"] = plan.billing_interval
            payload["entitlements"] = _safe_json_loads(plan.entitlements_json, {})
        if items is not None:
            payload["items"] = [
                {
                    "item_id": it.item_id,
                    "product_id": it.product_id,
                    "code": it.code,
                    "name": it.name,
                    "quantity": int(it.quantity or 1),
                    "unit_price": float(it.unit_price or 0),
                    "total_price": float(it.total_price or 0),
                    "metadata": _safe_json_loads(it.metadata_json, {}),
                }
                for it in items
            ]
        return payload

    @staticmethod
    def cycle_to_dict(cycle: SubscriptionBillingCycleModel) -> dict[str, Any]:
        return {
            "cycle_id": cycle.cycle_id,
            "subscription_id": cycle.subscription_id,
            "period_start": cycle.period_start.isoformat() if cycle.period_start else None,
            "period_end": cycle.period_end.isoformat() if cycle.period_end else None,
            "amount": float(cycle.amount or 0),
            "currency_code": cycle.currency_code,
            "invoice_id": cycle.invoice_id,
            "payment_id": cycle.payment_id,
            "status": cycle.status,
            "paid_at": cycle.paid_at.isoformat() if cycle.paid_at else None,
            "created_at": cycle.created_at.isoformat() if cycle.created_at else None,
        }

    async def _publish_event(
        self,
        event_name: str,
        sub: SubscriptionModel,
        plan: SubscriptionPlanModel,
        extra: Optional[dict[str, Any]] = None,
    ) -> None:
        event_bus = getattr(self.app, "event_bus", None)
        if not event_bus:
            return
        payload = {
            "subscription_id": sub.subscription_id,
            "reference": sub.reference,
            "plan_id": plan.plan_id,
            "product_id": plan.product_id,
            "plan_code": plan.code,
            "scope": plan.scope,
            "external_ref": plan.external_ref,
            "subscriber_type": sub.subscriber_type,
            "subscriber_id": sub.subscriber_id,
            "status": sub.status,
            "quantity": int(sub.quantity or 1),
            "total_amount": float(sub.total_amount or 0),
            "currency_code": sub.currency_code,
            "current_period_start": sub.current_period_start.isoformat() if sub.current_period_start else None,
            "current_period_end": sub.current_period_end.isoformat() if sub.current_period_end else None,
            "grace_until": sub.grace_until.isoformat() if sub.grace_until else None,
            "entitlements": _safe_json_loads(plan.entitlements_json, {}),
            "metadata": _safe_json_loads(sub.metadata_json, {}),
        }
        if extra:
            payload.update(extra)
        try:
            await event_bus.publish("melodi_subscription", event_name, payload)
        except Exception as exc:
            error_tracker = getattr(self.app, "error_tracker", None)
            if error_tracker:
                await error_tracker.capture_exception(
                    exc,
                    code="melodi_subscription.event_publish_failed",
                    context={"event": event_name, "subscription_id": sub.subscription_id},
                )

    async def get_subscription(self, session, subscription_id: str) -> Optional[SubscriptionModel]:
        stmt = select(SubscriptionModel).where(SubscriptionModel.subscription_id == subscription_id)
        res = await session.execute(stmt)
        return res.scalar_one_or_none()

    async def list_subscriptions(
        self,
        session,
        *,
        subscriber_type: Optional[str] = None,
        subscriber_id: Optional[str] = None,
        status: Optional[str] = None,
        scope: Optional[str] = None,
        search: Optional[str] = None,
    ) -> list[tuple[SubscriptionModel, SubscriptionPlanModel]]:
        stmt = select(SubscriptionModel, SubscriptionPlanModel).join(
            SubscriptionPlanModel,
            SubscriptionModel.plan_id == SubscriptionPlanModel.plan_id,
        )
        if subscriber_type:
            stmt = stmt.where(SubscriptionModel.subscriber_type == subscriber_type)
        if subscriber_id:
            stmt = stmt.where(SubscriptionModel.subscriber_id == subscriber_id)
        if status:
            stmt = stmt.where(SubscriptionModel.status == status)
        if scope:
            stmt = stmt.where(SubscriptionPlanModel.scope == scope)
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                SubscriptionModel.reference.ilike(like)
                | SubscriptionModel.subscriber_label.ilike(like)
                | SubscriptionModel.subscriber_id.ilike(like)
                | SubscriptionPlanModel.name.ilike(like)
            )
        stmt = stmt.order_by(SubscriptionModel.created_at.desc())
        res = await session.execute(stmt)
        return list(res.all())

    async def list_cycles(self, session, subscription_id: Optional[str] = None) -> list[SubscriptionBillingCycleModel]:
        stmt = select(SubscriptionBillingCycleModel)
        if subscription_id:
            stmt = stmt.where(SubscriptionBillingCycleModel.subscription_id == subscription_id)
        stmt = stmt.order_by(SubscriptionBillingCycleModel.created_at.desc())
        res = await session.execute(stmt)
        return list(res.scalars().all())

    async def get_stats(self, session) -> dict[str, Any]:
        total_res = await session.execute(select(func.count(SubscriptionModel.subscription_id)))
        active_res = await session.execute(
            select(func.count(SubscriptionModel.subscription_id)).where(
                SubscriptionModel.status.in_(["active", "trialing"])
            )
        )
        past_due_res = await session.execute(
            select(func.count(SubscriptionModel.subscription_id)).where(SubscriptionModel.status == "past_due")
        )
        mrr_res = await session.execute(
            select(func.coalesce(func.sum(SubscriptionModel.total_amount), 0)).where(
                SubscriptionModel.status == "active"
            )
        )
        plans_res = await session.execute(
            select(func.count(SubscriptionPlanModel.plan_id)).where(SubscriptionPlanModel.is_active.is_(True))
        )
        return {
            "total": int(total_res.scalar() or 0),
            "active": int(active_res.scalar() or 0),
            "past_due": int(past_due_res.scalar() or 0),
            "active_revenue": float(mrr_res.scalar() or 0),
            "active_plans": int(plans_res.scalar() or 0),
        }

    async def create_subscription(
        self,
        session,
        data: dict[str, Any],
        *,
        emit_events: bool = True,
    ) -> tuple[SubscriptionModel, SubscriptionPlanModel, SubscriptionBillingCycleModel]:
        plan_id = data.get("plan_id")
        plan_code = data.get("plan_code")
        plan = await self.plan_service.get_plan(session, plan_id=plan_id, code=plan_code)
        if not plan:
            raise MelodiBusinessError(
                "Plan d'abonnement introuvable.",
                code="melodi_subscription.plan_not_found",
                http_status=404,
            )
        if not plan.is_active:
            raise MelodiBusinessError(
                "Ce plan d'abonnement n'est plus actif.",
                code="melodi_subscription.plan_inactive",
            )

        subscriber_id = str(data.get("subscriber_id") or "").strip()
        if not subscriber_id:
            raise MelodiBusinessError(
                "L'identifiant du souscripteur (subscriber_id) est obligatoire.",
                code="melodi_subscription.missing_subscriber",
            )

        quantity = max(1, int(data.get("quantity") or 1))
        catalog_total = self.plan_service.compute_amount(plan, quantity)
        unit_price = Decimal(str(plan.price or 0)).quantize(Decimal("0.01"))
        billing_waived = bool(data.get("billing_waived", False)) or (data.get("billing_enabled") is False)
        total_amount = Decimal("0.00") if billing_waived else catalog_total

        now = _utcnow()
        start_trial = (not billing_waived) and bool(data.get("start_trial", plan.trial_days > 0)) and plan.trial_days > 0
        auto_activate = True if billing_waived else bool(data.get("auto_activate", True))

        if start_trial:
            status = "trialing"
            trial_ends_at = now + timedelta(days=int(plan.trial_days))
            period_end = trial_ends_at
            cycle_status = "paid" if float(total_amount) == 0 else "pending"
            paid_at = now if cycle_status == "paid" else None
        else:
            status = "active" if auto_activate else "past_due"
            trial_ends_at = None
            period_end = _compute_period_end(now, plan.billing_interval)
            cycle_status = "paid" if auto_activate else "pending"
            paid_at = now if auto_activate else None

        grace_until = (period_end + timedelta(days=int(plan.grace_days or 14))) if period_end else None

        sub_id = data.get("subscription_id") or f"sub_{uuid.uuid4().hex[:12]}"
        ref = data.get("reference") or f"SUB-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

        meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else _safe_json_loads(data.get("metadata"), {})
        if not isinstance(meta, dict):
            meta = {}
        if billing_waived:
            meta = {
                **meta,
                "billing_waived": True,
                "free_launch_grant": True,
                "catalog_amount": float(catalog_total),
            }
        default_auto_renew = False if billing_waived else True

        sub = SubscriptionModel(
            subscription_id=sub_id,
            reference=ref,
            plan_id=plan.plan_id,
            subscriber_type=str(data.get("subscriber_type") or "organization").strip().lower(),
            subscriber_id=subscriber_id,
            subscriber_label=str(data.get("subscriber_label") or subscriber_id).strip(),
            status=status,
            quantity=quantity,
            unit_price=float(unit_price),
            total_amount=float(total_amount),
            currency_code=plan.currency_code,
            current_period_start=now,
            current_period_end=period_end,
            trial_ends_at=trial_ends_at,
            grace_until=grace_until,
            auto_renew=bool(data.get("auto_renew", default_auto_renew)),
            cancel_at_period_end=False,
            metadata_json=_safe_json_dumps(meta, "{}"),
        )
        session.add(sub)

        # Optional add-on items
        items_total = Decimal("0.00")
        for raw_item in data.get("items") or []:
            it_qty = max(1, int(raw_item.get("quantity") or 1))
            it_unit = Decimal(str(raw_item.get("unit_price") or 0)).quantize(Decimal("0.01"))
            it_total = (it_unit * Decimal(it_qty)).quantize(Decimal("0.01"))
            items_total += it_total
            session.add(
                SubscriptionItemModel(
                    item_id=f"sitem_{uuid.uuid4().hex[:12]}",
                    product_id=str(raw_item.get("product_id") or "").strip() or None,
                    subscription_id=sub_id,
                    code=str(raw_item.get("code") or "addon"),
                    name=str(raw_item.get("name") or "Option"),
                    quantity=it_qty,
                    unit_price=float(it_unit),
                    total_price=float(it_total),
                    metadata_json=_safe_json_dumps(raw_item.get("metadata"), "{}"),
                )
            )

        if items_total > 0 and not billing_waived:
            sub.total_amount = float((total_amount + items_total).quantize(Decimal("0.01")))

        cycle = SubscriptionBillingCycleModel(
            cycle_id=f"cyc_{uuid.uuid4().hex[:12]}",
            subscription_id=sub_id,
            period_start=now,
            period_end=period_end,
            amount=float(sub.total_amount),
            currency_code=sub.currency_code,
            invoice_id=data.get("invoice_id"),
            payment_id=data.get("payment_id"),
            status=cycle_status,
            paid_at=paid_at,
        )
        session.add(cycle)
        await session.flush()

        if emit_events:
            await self._publish_event("subscription.created", sub, plan, {"billing_cycle_id": cycle.cycle_id})
            if status in ("active", "trialing"):
                await self._publish_event(
                    "subscription.activated",
                    sub,
                    plan,
                    {
                        "billing_cycle_id": cycle.cycle_id,
                        "cycle_amount": float(cycle.amount),
                        "cycle_status": cycle.status,
                    },
                )

        return sub, plan, cycle

    async def activate_subscription(
        self,
        session,
        subscription_id: str,
        *,
        payment_id: Optional[str] = None,
        invoice_id: Optional[str] = None,
    ) -> tuple[SubscriptionModel, SubscriptionPlanModel]:
        sub = await self.get_subscription(session, subscription_id)
        if not sub:
            raise MelodiBusinessError("Abonnement introuvable.", code="melodi_subscription.not_found", http_status=404)
        plan = await self.plan_service.get_plan(session, plan_id=sub.plan_id)
        if not plan:
            raise MelodiBusinessError("Plan associé introuvable.", code="melodi_subscription.plan_not_found", http_status=404)

        now = _utcnow()
        sub.status = "active"
        sub.current_period_start = now
        sub.current_period_end = _compute_period_end(now, plan.billing_interval)
        sub.grace_until = (
            sub.current_period_end + timedelta(days=int(plan.grace_days or 14))
            if sub.current_period_end
            else None
        )
        sub.updated_at = now

        cycle = SubscriptionBillingCycleModel(
            cycle_id=f"cyc_{uuid.uuid4().hex[:12]}",
            subscription_id=sub.subscription_id,
            period_start=sub.current_period_start,
            period_end=sub.current_period_end,
            amount=float(sub.total_amount),
            currency_code=sub.currency_code,
            invoice_id=invoice_id,
            payment_id=payment_id,
            status="paid",
            paid_at=now,
        )
        session.add(cycle)
        await session.flush()

        await self._publish_event(
            "subscription.activated",
            sub,
            plan,
            {"billing_cycle_id": cycle.cycle_id, "cycle_amount": float(cycle.amount)},
        )
        return sub, plan

    async def renew_subscription(
        self,
        session,
        subscription_id: str,
        *,
        payment_id: Optional[str] = None,
        invoice_id: Optional[str] = None,
    ) -> tuple[SubscriptionModel, SubscriptionPlanModel, SubscriptionBillingCycleModel]:
        sub = await self.get_subscription(session, subscription_id)
        if not sub:
            raise MelodiBusinessError("Abonnement introuvable.", code="melodi_subscription.not_found", http_status=404)
        if sub.status == "cancelled":
            raise MelodiBusinessError("Impossible de renouveler un abonnement résilié.", code="melodi_subscription.cancelled")

        plan = await self.plan_service.get_plan(session, plan_id=sub.plan_id)
        if not plan:
            raise MelodiBusinessError("Plan associé introuvable.", code="melodi_subscription.plan_not_found", http_status=404)

        now = _utcnow()
        base_start = sub.current_period_end if (sub.current_period_end and sub.current_period_end > now) else now
        new_end = _compute_period_end(base_start, plan.billing_interval)

        sub.status = "active"
        sub.current_period_start = base_start
        sub.current_period_end = new_end
        sub.grace_until = (new_end + timedelta(days=int(plan.grace_days or 14))) if new_end else None
        sub.updated_at = now

        cycle = SubscriptionBillingCycleModel(
            cycle_id=f"cyc_{uuid.uuid4().hex[:12]}",
            subscription_id=sub.subscription_id,
            period_start=base_start,
            period_end=new_end,
            amount=float(sub.total_amount),
            currency_code=sub.currency_code,
            invoice_id=invoice_id,
            payment_id=payment_id,
            status="paid",
            paid_at=now,
        )
        session.add(cycle)
        await session.flush()

        await self._publish_event(
            "subscription.renewed",
            sub,
            plan,
            {"billing_cycle_id": cycle.cycle_id, "cycle_amount": float(cycle.amount)},
        )
        return sub, plan, cycle

    @staticmethod
    def compute_prorata(
        old_amount: Decimal,
        new_amount: Decimal,
        period_start: Optional[datetime],
        period_end: Optional[datetime],
        now: Optional[datetime] = None,
    ) -> Decimal:
        """Calcule le montant de prorata positif ou négatif sur la période restante."""
        if not period_start or not period_end or period_end <= period_start:
            return max(Decimal("0.00"), (new_amount - old_amount).quantize(Decimal("0.01")))
        ref_now = now or _utcnow()
        if ref_now >= period_end:
            return Decimal("0.00")
        total_seconds = (period_end - period_start).total_seconds()
        remaining_seconds = max(0.0, (period_end - ref_now).total_seconds())
        ratio = Decimal(str(remaining_seconds / total_seconds))
        diff = (new_amount - old_amount) * ratio
        return diff.quantize(Decimal("0.01"))

    async def change_plan(
        self,
        session,
        subscription_id: str,
        *,
        new_plan_id: Optional[str] = None,
        new_plan_code: Optional[str] = None,
        new_quantity: Optional[int] = None,
    ) -> tuple[SubscriptionModel, SubscriptionPlanModel, Decimal]:
        sub = await self.get_subscription(session, subscription_id)
        if not sub:
            raise MelodiBusinessError("Abonnement introuvable.", code="melodi_subscription.not_found", http_status=404)

        new_plan = await self.plan_service.get_plan(session, plan_id=new_plan_id, code=new_plan_code)
        if not new_plan or not new_plan.is_active:
            raise MelodiBusinessError("Nouveau plan introuvable ou inactif.", code="melodi_subscription.plan_not_found", http_status=404)

        old_plan_id = sub.plan_id
        old_amount = Decimal(str(sub.total_amount or 0))
        qty = max(1, int(new_quantity if new_quantity is not None else sub.quantity))
        new_amount = self.plan_service.compute_amount(new_plan, qty)

        prorata = self.compute_prorata(old_amount, new_amount, sub.current_period_start, sub.current_period_end)

        sub.plan_id = new_plan.plan_id
        sub.quantity = qty
        sub.unit_price = float(Decimal(str(new_plan.price or 0)).quantize(Decimal("0.01")))
        sub.total_amount = float(new_amount)
        sub.currency_code = new_plan.currency_code
        sub.updated_at = _utcnow()

        if prorata > 0:
            session.add(
                SubscriptionBillingCycleModel(
                    cycle_id=f"cyc_{uuid.uuid4().hex[:12]}",
                    subscription_id=sub.subscription_id,
                    period_start=_utcnow(),
                    period_end=sub.current_period_end,
                    amount=float(prorata),
                    currency_code=sub.currency_code,
                    status="paid",
                    paid_at=_utcnow(),
                )
            )
        await session.flush()

        await self._publish_event(
            "subscription.plan_changed",
            sub,
            new_plan,
            {"previous_plan_id": old_plan_id, "prorata_amount": float(prorata)},
        )
        return sub, new_plan, prorata

    async def mark_past_due(self, session, subscription_id: str) -> tuple[SubscriptionModel, SubscriptionPlanModel]:
        sub = await self.get_subscription(session, subscription_id)
        if not sub:
            raise MelodiBusinessError("Abonnement introuvable.", code="melodi_subscription.not_found", http_status=404)
        plan = await self.plan_service.get_plan(session, plan_id=sub.plan_id)
        sub.status = "past_due"
        now = _utcnow()
        if not sub.grace_until:
            sub.grace_until = now + timedelta(days=int(plan.grace_days if plan else 14))
        sub.updated_at = now
        await session.flush()
        if plan:
            await self._publish_event("subscription.past_due", sub, plan)
        return sub, plan

    async def cancel_subscription(
        self,
        session,
        subscription_id: str,
        *,
        immediate: bool = False,
        reason: Optional[str] = None,
    ) -> tuple[SubscriptionModel, Optional[SubscriptionPlanModel]]:
        sub = await self.get_subscription(session, subscription_id)
        if not sub:
            raise MelodiBusinessError("Abonnement introuvable.", code="melodi_subscription.not_found", http_status=404)
        plan = await self.plan_service.get_plan(session, plan_id=sub.plan_id)

        now = _utcnow()
        sub.auto_renew = False
        sub.cancellation_reason = reason
        if immediate:
            sub.status = "cancelled"
            sub.cancelled_at = now
            sub.cancel_at_period_end = False
        else:
            sub.cancel_at_period_end = True
        sub.updated_at = now
        await session.flush()

        if plan:
            await self._publish_event(
                "subscription.cancelled",
                sub,
                plan,
                {"immediate": immediate, "reason": reason},
            )
        return sub, plan

    async def refund_cycle(self, session, cycle_id: str) -> SubscriptionBillingCycleModel:
        res = await session.execute(
            select(SubscriptionBillingCycleModel).where(SubscriptionBillingCycleModel.cycle_id == cycle_id)
        )
        cycle = res.scalar_one_or_none()
        if not cycle:
            raise MelodiBusinessError("Cycle de facturation introuvable.", code="melodi_subscription.cycle_not_found", http_status=404)
        cycle.status = "refunded"
        await session.flush()

        sub = await self.get_subscription(session, cycle.subscription_id)
        plan = await self.plan_service.get_plan(session, plan_id=sub.plan_id) if sub else None
        if sub and plan:
            await self._publish_event(
                "subscription.cycle_refunded",
                sub,
                plan,
                {"billing_cycle_id": cycle.cycle_id, "refunded_amount": float(cycle.amount)},
            )
        return cycle

    async def delete_subscription(self, session, subscription_id: str) -> bool:
        """Suppression sécurisée avec Filter Hook `subscription.before_delete` (VirtualFK)."""
        sub = await self.get_subscription(session, subscription_id)
        if not sub:
            raise MelodiBusinessError("Abonnement introuvable.", code="melodi_subscription.not_found", http_status=404)

        filter_payload = {
            "entity": sub,
            "entity_id": subscription_id,
            "session": session,
            "allowed": True,
            "reason": None,
        }
        if self.module is not None and hasattr(self.module, "execute_filter"):
            filter_payload = await self.module.execute_filter("subscription.before_delete", filter_payload)

        if not filter_payload.get("allowed", True):
            raise MelodiBusinessError(
                filter_payload.get("reason") or "Suppression bloquée par un module dépendant.",
                code="melodi_subscription.delete_restricted",
                http_status=409,
            )

        await session.delete(sub)
        await session.flush()
        return True

    async def check_entitlement(
        self,
        session,
        *,
        subscriber_type: str,
        subscriber_id: str,
        feature: str,
        scope: Optional[str] = None,
    ) -> dict[str, Any]:
        rows = await self.list_subscriptions(
            session,
            subscriber_type=subscriber_type,
            subscriber_id=subscriber_id,
            scope=scope,
        )
        now = _utcnow()
        for sub, plan in rows:
            is_valid = sub.status in ("active", "trialing") or (
                sub.status == "past_due" and sub.grace_until is not None and sub.grace_until >= now
            )
            if not is_valid:
                continue
            entitlements = _safe_json_loads(plan.entitlements_json, {})
            if feature in entitlements:
                val = entitlements[feature]
                return {
                    "allowed": bool(val),
                    "value": val,
                    "subscription_id": sub.subscription_id,
                    "plan_code": plan.code,
                    "status": sub.status,
                }
        return {"allowed": False, "value": None, "subscription_id": None, "plan_code": None, "status": None}
