from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import func, select

from core.error_tracking import MelodiBusinessError
from modules.melodi_subscription.models.models import SubscriptionModel, SubscriptionPlanModel

VALID_PRICING_MODELS = {"fixed", "per_unit", "tiered"}
VALID_BILLING_INTERVALS = {"monthly", "quarterly", "yearly", "one_time"}


def _safe_json_loads(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _safe_json_dumps(value: Any, default: str = "{}") -> str:
    if value is None:
        return default
    if isinstance(value, str):
        try:
            json.loads(value)
            return value
        except Exception:
            return default
    return json.dumps(value, ensure_ascii=False)


class SubscriptionPlanService:
    """Service de gestion des plans d'abonnement génériques."""

    def __init__(self, app, module=None):
        self.app = app
        self.module = module

    async def _fetch_catalog_product(self, product_id: str) -> Optional[dict[str, Any]]:
        if not self.module or not product_id:
            return None
        resolved: Optional[dict[str, Any]] = None

        async def _load():
            nonlocal resolved
            res = await self.module.execute_action("melodi_product", "products.get", {"product_id": product_id})
            if isinstance(res, dict) and res.get("id"):
                resolved = res

        try:
            await self.module.integration_with_module("melodi_product", _load)
        except Exception as exc:
            error_tracker = getattr(self.app, "error_tracker", None)
            if error_tracker:
                await error_tracker.capture_exception(
                    exc,
                    code="melodi_subscription.product_fetch_failed",
                    context={"product_id": product_id},
                )
        return resolved

    async def _sync_plan_to_catalog(self, plan: SubscriptionPlanModel) -> Optional[str]:
        if not self.module:
            return plan.product_id
        saved_id: Optional[str] = plan.product_id

        async def _save():
            nonlocal saved_id
            payload: dict[str, Any] = {
                "sku": plan.code.upper(),
                "name": plan.name,
                "description": plan.description or "",
                "product_type": "subscription",
                "unit_price": float(plan.price or 0),
                "currency_code": plan.currency_code or "XAF",
                "is_sellable": True,
                "is_purchasable": False,
                "track_inventory": False,
                "is_active": bool(plan.is_active),
                "source_module": "melodi_subscription",
                "source_entity_type": "subscription_plan",
                "source_entity_id": plan.plan_id,
                "source_reference": plan.code,
                "source_url": "/admin/melodi_subscription/#/plans",
                "metadata": {
                    "plan_id": plan.plan_id,
                    "billing_interval": plan.billing_interval,
                    "pricing_model": plan.pricing_model,
                    "scope": plan.scope,
                },
            }
            if plan.product_id:
                payload["id"] = plan.product_id
            res = await self.module.execute_action("melodi_product", "products.save", payload)
            if isinstance(res, dict) and res.get("id"):
                saved_id = str(res["id"])

        try:
            await self.module.integration_with_module("melodi_product", _save)
        except Exception as exc:
            error_tracker = getattr(self.app, "error_tracker", None)
            if error_tracker:
                await error_tracker.capture_exception(
                    exc,
                    code="melodi_subscription.product_sync_failed",
                    context={"plan_id": plan.plan_id, "product_id": plan.product_id},
                )
        return saved_id

    @staticmethod
    def to_dict(plan: SubscriptionPlanModel) -> dict[str, Any]:
        return {
            "plan_id": plan.plan_id,
            "product_id": plan.product_id,
            "code": plan.code,
            "name": plan.name,
            "description": plan.description or "",
            "scope": plan.scope,
            "external_ref": plan.external_ref,
            "pricing_model": plan.pricing_model,
            "price": float(plan.price or 0),
            "currency_code": plan.currency_code,
            "billing_interval": plan.billing_interval,
            "trial_days": int(plan.trial_days or 0),
            "grace_days": int(plan.grace_days or 14),
            "entitlements": _safe_json_loads(plan.entitlements_json, {}),
            "metadata": _safe_json_loads(plan.metadata_json, {}),
            "is_active": bool(plan.is_active),
            "created_at": plan.created_at.isoformat() if plan.created_at else None,
            "updated_at": plan.updated_at.isoformat() if plan.updated_at else None,
        }

    @staticmethod
    def compute_amount(plan: SubscriptionPlanModel, quantity: int = 1) -> Decimal:
        qty = max(1, int(quantity or 1))
        base_price = Decimal(str(plan.price or 0))
        if plan.pricing_model == "per_unit":
            return (base_price * Decimal(qty)).quantize(Decimal("0.01"))
        if plan.pricing_model == "tiered":
            meta = _safe_json_loads(plan.metadata_json, {})
            tiers = meta.get("tiers") or []
            for tier in sorted(tiers, key=lambda t: int(t.get("up_to") or 10**9)):
                up_to = tier.get("up_to")
                if up_to is None or qty <= int(up_to):
                    return Decimal(str(tier.get("price", base_price))).quantize(Decimal("0.01"))
        return base_price.quantize(Decimal("0.01"))

    async def list_plans(
        self,
        session,
        *,
        scope: Optional[str] = None,
        external_ref: Optional[str] = None,
        active_only: bool = False,
        search: Optional[str] = None,
    ) -> list[SubscriptionPlanModel]:
        stmt = select(SubscriptionPlanModel)
        if scope:
            stmt = stmt.where(SubscriptionPlanModel.scope == scope)
        if external_ref:
            stmt = stmt.where(SubscriptionPlanModel.external_ref == external_ref)
        if active_only:
            stmt = stmt.where(SubscriptionPlanModel.is_active.is_(True))
        if search:
            like = f"%{search.strip()}%"
            stmt = stmt.where(
                SubscriptionPlanModel.name.ilike(like)
                | SubscriptionPlanModel.code.ilike(like)
            )
        stmt = stmt.order_by(SubscriptionPlanModel.created_at.desc())
        res = await session.execute(stmt)
        return list(res.scalars().all())

    async def get_plan(self, session, plan_id: Optional[str] = None, code: Optional[str] = None) -> Optional[SubscriptionPlanModel]:
        if plan_id:
            stmt = select(SubscriptionPlanModel).where(SubscriptionPlanModel.plan_id == plan_id)
            res = await session.execute(stmt)
            return res.scalar_one_or_none()
        if code:
            stmt = select(SubscriptionPlanModel).where(SubscriptionPlanModel.code == code.strip().lower())
            res = await session.execute(stmt)
            return res.scalar_one_or_none()
        return None

    async def create_plan(self, session, data: dict[str, Any]) -> SubscriptionPlanModel:
        product_id = str(data.get("product_id") or "").strip() or None
        catalog_product: Optional[dict[str, Any]] = None
        if product_id:
            catalog_product = await self._fetch_catalog_product(product_id)

        raw_code = data.get("code") or (catalog_product.get("sku") if catalog_product else "")
        raw_name = data.get("name") or (catalog_product.get("name") if catalog_product else "")
        code = str(raw_code or "").strip().lower().replace(" ", "_")
        name = str(raw_name or "").strip()
        if not code or not name:
            raise MelodiBusinessError(
                "Le code et le nom du plan sont obligatoires.",
                code="melodi_subscription.invalid_plan",
            )

        pricing_model = str(data.get("pricing_model") or "fixed").strip().lower()
        if pricing_model not in VALID_PRICING_MODELS:
            raise MelodiBusinessError(
                f"Modèle tarifaire invalide : {pricing_model}",
                code="melodi_subscription.invalid_pricing_model",
            )

        billing_interval = str(data.get("billing_interval") or "monthly").strip().lower()
        if billing_interval not in VALID_BILLING_INTERVALS:
            raise MelodiBusinessError(
                f"Cycle de facturation invalide : {billing_interval}",
                code="melodi_subscription.invalid_billing_interval",
            )

        raw_price = data.get("price")
        if raw_price is None and catalog_product is not None:
            raw_price = catalog_product.get("unit_price", 0)
        price = Decimal(str(raw_price if raw_price is not None else 0))
        if price < 0:
            raise MelodiBusinessError(
                "Le prix d'un plan ne peut pas être négatif.",
                code="melodi_subscription.negative_price",
            )

        existing = await self.get_plan(session, code=code)
        if existing:
            raise MelodiBusinessError(
                f"Un plan avec le code '{code}' existe déjà.",
                code="melodi_subscription.duplicate_plan_code",
            )

        description = data.get("description")
        if description is None and catalog_product is not None:
            description = catalog_product.get("description")
        currency_code = data.get("currency_code") or (
            catalog_product.get("currency_code") if catalog_product else "XAF"
        )
        is_active = data.get("is_active")
        if is_active is None:
            is_active = catalog_product.get("is_active", True) if catalog_product else True

        plan = SubscriptionPlanModel(
            plan_id=data.get("plan_id") or f"plan_{uuid.uuid4().hex[:12]}",
            product_id=product_id,
            code=code,
            name=name,
            description=description,
            scope=str(data.get("scope") or "generic").strip().lower(),
            external_ref=data.get("external_ref"),
            pricing_model=pricing_model,
            price=float(price),
            currency_code=str(currency_code or "XAF").strip().upper(),
            billing_interval=billing_interval,
            trial_days=max(0, int(data.get("trial_days") or 0)),
            grace_days=max(0, int(data.get("grace_days") if data.get("grace_days") is not None else 14)),
            entitlements_json=_safe_json_dumps(data.get("entitlements") or data.get("entitlements_json"), "{}"),
            metadata_json=_safe_json_dumps(data.get("metadata") or data.get("metadata_json"), "{}"),
            is_active=bool(is_active),
        )
        session.add(plan)
        await session.flush()

        sync_to_catalog = bool(data.get("sync_to_catalog", True))
        if not plan.product_id and sync_to_catalog:
            synced_pid = await self._sync_plan_to_catalog(plan)
            if synced_pid:
                plan.product_id = synced_pid
                await session.flush()

        return plan

    async def update_plan(
        self,
        session,
        plan_id: str,
        data: dict[str, Any],
        *,
        sync_to_catalog: Optional[bool] = None,
    ) -> SubscriptionPlanModel:
        plan = await self.get_plan(session, plan_id=plan_id)
        if not plan:
            raise MelodiBusinessError(
                f"Plan introuvable : {plan_id}",
                code="melodi_subscription.plan_not_found",
                http_status=404,
            )

        if "product_id" in data:
            new_pid = str(data.get("product_id") or "").strip() or None
            plan.product_id = new_pid
            if new_pid:
                catalog_product = await self._fetch_catalog_product(new_pid)
                if catalog_product:
                    if not data.get("name"):
                        plan.name = str(catalog_product.get("name") or plan.name).strip()
                    if "price" not in data and catalog_product.get("unit_price") is not None:
                        plan.price = float(Decimal(str(catalog_product["unit_price"])))
                    if not data.get("currency_code") and catalog_product.get("currency_code"):
                        plan.currency_code = str(catalog_product["currency_code"]).strip().upper()

        if "name" in data and data["name"]:
            plan.name = str(data["name"]).strip()
        if "description" in data:
            plan.description = data["description"]
        if "scope" in data and data["scope"]:
            plan.scope = str(data["scope"]).strip().lower()
        if "external_ref" in data:
            plan.external_ref = data["external_ref"]
        if "pricing_model" in data and data["pricing_model"]:
            pm = str(data["pricing_model"]).strip().lower()
            if pm not in VALID_PRICING_MODELS:
                raise MelodiBusinessError(f"Modèle tarifaire invalide : {pm}", code="melodi_subscription.invalid_pricing_model")
            plan.pricing_model = pm
        if "billing_interval" in data and data["billing_interval"]:
            bi = str(data["billing_interval"]).strip().lower()
            if bi not in VALID_BILLING_INTERVALS:
                raise MelodiBusinessError(f"Cycle invalide : {bi}", code="melodi_subscription.invalid_billing_interval")
            plan.billing_interval = bi
        if "price" in data and data["price"] is not None:
            price = Decimal(str(data["price"]))
            if price < 0:
                raise MelodiBusinessError("Prix négatif interdit.", code="melodi_subscription.negative_price")
            plan.price = float(price)
        if "currency_code" in data and data["currency_code"]:
            plan.currency_code = str(data["currency_code"]).strip().upper()
        if "trial_days" in data and data["trial_days"] is not None:
            plan.trial_days = max(0, int(data["trial_days"]))
        if "grace_days" in data and data["grace_days"] is not None:
            plan.grace_days = max(0, int(data["grace_days"]))
        if "entitlements" in data or "entitlements_json" in data:
            plan.entitlements_json = _safe_json_dumps(data.get("entitlements") or data.get("entitlements_json"), "{}")
        if "metadata" in data or "metadata_json" in data:
            plan.metadata_json = _safe_json_dumps(data.get("metadata") or data.get("metadata_json"), "{}")
        if "is_active" in data and data["is_active"] is not None:
            plan.is_active = bool(data["is_active"])

        plan.updated_at = datetime.now(timezone.utc)
        await session.flush()

        should_sync = bool(data.get("sync_to_catalog", True)) if sync_to_catalog is None else sync_to_catalog
        if should_sync and plan.product_id:
            await self._sync_plan_to_catalog(plan)

        return plan

    async def sync_from_product(self, session, product_payload: dict[str, Any]) -> int:
        """Synchronise les plans liés lorsqu'un produit est modifié dans melodi_product."""
        product_id = str((product_payload or {}).get("id") or "").strip()
        if not product_id:
            return 0
        stmt = select(SubscriptionPlanModel).where(SubscriptionPlanModel.product_id == product_id)
        res = await session.execute(stmt)
        plans = list(res.scalars().all())
        if not plans:
            return 0
        now = datetime.now(timezone.utc)
        for plan in plans:
            if product_payload.get("name"):
                plan.name = str(product_payload["name"]).strip()
            if "description" in product_payload:
                plan.description = product_payload.get("description")
            if product_payload.get("unit_price") is not None:
                try:
                    price = Decimal(str(product_payload["unit_price"]))
                    if price >= 0:
                        plan.price = float(price)
                except Exception:
                    pass
            if product_payload.get("currency_code"):
                plan.currency_code = str(product_payload["currency_code"]).strip().upper()
            if "is_active" in product_payload and product_payload["is_active"] is not None:
                plan.is_active = bool(product_payload["is_active"])
            plan.updated_at = now
        await session.flush()
        return len(plans)

    async def delete_plan(self, session, plan_id: str) -> bool:
        plan = await self.get_plan(session, plan_id=plan_id)
        if not plan:
            raise MelodiBusinessError("Plan introuvable.", code="melodi_subscription.plan_not_found", http_status=404)

        count_res = await session.execute(
            select(func.count(SubscriptionModel.subscription_id)).where(SubscriptionModel.plan_id == plan_id)
        )
        if (count_res.scalar() or 0) > 0:
            raise MelodiBusinessError(
                "Impossible de supprimer un plan rattaché à des abonnements existants. Désactivez-le à la place.",
                code="melodi_subscription.plan_in_use",
                http_status=409,
            )

        await session.delete(plan)
        await session.flush()
        return True
