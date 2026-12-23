from __future__ import annotations

from typing import Any

from core.module import ApplicationModule, Permission
from modules.melodi_subscription.controllers import SubscriptionAPIController, SubscriptionWebController
from modules.melodi_subscription.services import SubscriptionPlanService, SubscriptionService


class SubscriptionModule(ApplicationModule):
    """Module de base autonome de gestion des plans et abonnements récurrents.

    Ne dépend d'aucun module métier consommateur.
    """

    def __init__(self) -> None:
        super().__init__(name="melodi_subscription", router_name="melodi_subscription")

    def _get_permissions(self) -> list[Permission]:
        return [
            Permission(self, "subscription:read", description="Consulter les plans, abonnements et cycles"),
            Permission(self, "subscription:write", description="Créer, renouveler, modifier et résilier des abonnements"),
        ]

    async def run_dev_migrations(self) -> None:
        from modules.melodi_subscription.models import (
            SubscriptionBillingCycleModel,
            SubscriptionItemModel,
            SubscriptionModel,
            SubscriptionPlanModel,
        )

        await self.app.db.create_all(
            [
                SubscriptionPlanModel,
                SubscriptionModel,
                SubscriptionItemModel,
                SubscriptionBillingCycleModel,
            ]
        )
        # Migration idempotente des colonnes VirtualFK product_id sur les bases existantes
        from sqlalchemy import text
        from modules.melodi_subscription.config import SubscriptionTables

        async with self.app.db.get_session() as session:
            for col_sql in (
                f"ALTER TABLE {SubscriptionTables.PLANS} ADD COLUMN IF NOT EXISTS product_id VARCHAR(64)",
                f"ALTER TABLE {SubscriptionTables.SUBSCRIPTION_ITEMS} ADD COLUMN IF NOT EXISTS product_id VARCHAR(64)",
            ):
                try:
                    await session.execute(text(col_sql))
                except Exception:
                    pass
            await session.commit()

    def _register_actions(self) -> None:
        self.add_action("subscription.plan.create", self.action_plan_create)
        self.add_action("subscription.plan.update", self.action_plan_update)
        self.add_action("subscription.plan.get", self.action_plan_get)
        self.add_action("subscription.plan.list", self.action_plan_list)
        self.add_action("subscription.create", self.action_create)
        self.add_action("subscription.get", self.action_get)
        self.add_action("subscription.list", self.action_list)
        self.add_action("subscription.activate", self.action_activate)
        self.add_action("subscription.renew", self.action_renew)
        self.add_action("subscription.change_plan", self.action_change_plan)
        self.add_action("subscription.cancel", self.action_cancel)
        self.add_action("subscription.refund_cycle", self.action_refund_cycle)
        self.add_action("subscription.check_entitlement", self.action_check_entitlement)

    def _register_routes(self) -> None:
        for router in (self.api_router, self.api_admin_router):
            router.add_route("/stats", SubscriptionAPIController.stats, methods=["GET"])
            router.add_route("/catalog-products", SubscriptionAPIController.list_catalog_products, methods=["GET"])
            router.add_route("/plans", SubscriptionAPIController.list_plans, methods=["GET"])
            router.add_route("/plans", SubscriptionAPIController.create_plan, methods=["POST"])
            router.add_route("/plans/<plan_id>", SubscriptionAPIController.update_plan, methods=["PUT", "POST"])
            router.add_route("/plans/<plan_id>", SubscriptionAPIController.delete_plan, methods=["DELETE"])

            router.add_route("/subscriptions", SubscriptionAPIController.list_subscriptions, methods=["GET"])
            router.add_route("/subscriptions", SubscriptionAPIController.create_subscription, methods=["POST"])
            # Routes d'actions fixes (§8.1)
            router.add_route("/subscriptions/renew", SubscriptionAPIController.renew_subscription, methods=["POST"])
            router.add_route("/subscriptions/change-plan", SubscriptionAPIController.change_plan, methods=["POST"])
            router.add_route("/subscriptions/cancel", SubscriptionAPIController.cancel_subscription, methods=["POST"])
            router.add_route("/subscriptions/<subscription_id>", SubscriptionAPIController.delete_subscription, methods=["DELETE"])

            router.add_route("/cycles", SubscriptionAPIController.list_cycles, methods=["GET"])

        self.admin_router.add_route("", SubscriptionWebController.index, methods=["GET"])
        self.admin_router.add_route("/", SubscriptionWebController.index, methods=["GET"])

    def _register_navigation(self) -> None:
        perm_read = "melodi_subscription.subscription:read"
        self.register_navigation(
            id="melodi_subscription_root",
            label="Abonnements",
            icon="name=autorenew&fill=white",
            url="/admin/melodi_subscription/#/subscriptions",
            priority=45,
            required_permission=perm_read,
            children=[
                {
                    "id": "melodi_subscription_list",
                    "label": "Abonnements",
                    "icon": "name=subscriptions&fill=white",
                    "url": "/admin/melodi_subscription/#/subscriptions",
                    "required_permission": perm_read,
                },
                {
                    "id": "melodi_subscription_plans",
                    "label": "Plans & Offres",
                    "icon": "name=layers&fill=white",
                    "url": "/admin/melodi_subscription/#/plans",
                    "required_permission": perm_read,
                },
                {
                    "id": "melodi_subscription_cycles",
                    "label": "Cycles & Facturation",
                    "icon": "name=receipt_long&fill=white",
                    "url": "/admin/melodi_subscription/#/cycles",
                    "required_permission": perm_read,
                },
            ],
        )

    async def _integrate_with_product(self) -> None:
        from modules.melodi_subscription.config import SubscriptionTables

        await self.register_virtual_fk(
            target_module="melodi_product",
            hook_name="product.before_delete",
            source_table=SubscriptionTables.PLANS,
            source_column="product_id",
            target_table="ml_melodi_product_products",
            target_column="id",
            on_delete="RESTRICT",
            description="Empêche la suppression d'un produit catalogue lié à un plan d'abonnement.",
        )
        await self.register_virtual_fk(
            target_module="melodi_product",
            hook_name="product.before_delete",
            source_table=SubscriptionTables.SUBSCRIPTION_ITEMS,
            source_column="product_id",
            target_table="ml_melodi_product_products",
            target_column="id",
            on_delete="RESTRICT",
            description="Empêche la suppression d'un produit catalogue lié à un add-on d'abonnement.",
        )
        self.add_event_listener("melodi_product", "product.updated", self._on_product_updated)

    async def _on_product_updated(self, payload: dict[str, Any]) -> None:
        if not isinstance(payload, dict) or not payload.get("id"):
            return
        service = SubscriptionPlanService(self.app, self)
        async with self.app.db.get_session() as session:
            updated_count = await service.sync_from_product(session, payload)
            if updated_count > 0:
                await session.commit()

    async def _integrate_with_payment(self) -> None:
        self.add_event_listener("melodi_payment", "payment.completed", self._on_payment_completed)
        self.add_event_listener("melodi_payment", "payment.refunded", self._on_payment_refunded)

    async def _on_payment_completed(self, payload: dict[str, Any]) -> None:
        sub_id = (payload or {}).get("metadata", {}).get("subscription_id") or (payload or {}).get("subscription_id")
        if not sub_id:
            return
        service = SubscriptionService(self.app, self)
        async with self.app.db.get_session() as session:
            sub = await service.get_subscription(session, sub_id)
            if not sub:
                return
            if sub.status in ("trialing", "past_due"):
                await service.activate_subscription(session, sub_id, payment_id=payload.get("payment_id"))
            elif sub.status == "active":
                await service.renew_subscription(session, sub_id, payment_id=payload.get("payment_id"))
            await session.commit()

    async def _on_payment_refunded(self, payload: dict[str, Any]) -> None:
        cycle_id = (payload or {}).get("metadata", {}).get("billing_cycle_id") or (payload or {}).get("billing_cycle_id")
        if not cycle_id:
            return
        service = SubscriptionService(self.app, self)
        async with self.app.db.get_session() as session:
            await service.refund_cycle(session, cycle_id)
            await session.commit()

    async def load(self) -> None:
        self.permissions = self._get_permissions()
        await self.run_dev_migrations()
        self._register_actions()
        self._register_routes()
        self._register_navigation()
        await self.integration_with_module("melodi_product", self._integrate_with_product)
        await self.integration_with_module("melodi_payment", self._integrate_with_payment)

    # --- Inter-module Actions ---

    async def action_plan_create(self, payload: dict[str, Any]) -> dict[str, Any]:
        service = SubscriptionPlanService(self.app, self)
        async with self.app.db.get_session() as session:
            plan = await service.create_plan(session, payload or {})
            await session.commit()
            return service.to_dict(plan)

    async def action_plan_update(self, payload: dict[str, Any]) -> dict[str, Any]:
        service = SubscriptionPlanService(self.app, self)
        plan_id = str((payload or {}).get("plan_id") or "")
        async with self.app.db.get_session() as session:
            plan = await service.update_plan(session, plan_id, payload or {})
            await session.commit()
            return service.to_dict(plan)

    async def action_plan_get(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        service = SubscriptionPlanService(self.app, self)
        async with self.app.db.get_session(read_only=True) as session:
            plan = await service.get_plan(
                session,
                plan_id=(payload or {}).get("plan_id"),
                code=(payload or {}).get("code"),
            )
            return service.to_dict(plan) if plan else None

    async def action_plan_list(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        service = SubscriptionPlanService(self.app, self)
        data = payload or {}
        async with self.app.db.get_session(read_only=True) as session:
            plans = await service.list_plans(
                session,
                scope=data.get("scope"),
                external_ref=data.get("external_ref"),
                active_only=bool(data.get("active_only", False)),
                search=data.get("search"),
            )
            return [service.to_dict(p) for p in plans]

    async def action_create(self, payload: dict[str, Any]) -> dict[str, Any]:
        service = SubscriptionService(self.app, self)
        async with self.app.db.get_session() as session:
            sub, plan, cycle = await service.create_subscription(session, payload or {})
            await session.commit()
            res = service.to_dict(sub, plan)
            res["latest_cycle"] = service.cycle_to_dict(cycle)
            return res

    async def action_get(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        service = SubscriptionService(self.app, self)
        sub_id = str((payload or {}).get("subscription_id") or "")
        async with self.app.db.get_session(read_only=True) as session:
            sub = await service.get_subscription(session, sub_id)
            if not sub:
                return None
            plan = await service.plan_service.get_plan(session, plan_id=sub.plan_id)
            return service.to_dict(sub, plan)

    async def action_list(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        service = SubscriptionService(self.app, self)
        data = payload or {}
        async with self.app.db.get_session(read_only=True) as session:
            rows = await service.list_subscriptions(
                session,
                subscriber_type=data.get("subscriber_type"),
                subscriber_id=data.get("subscriber_id"),
                status=data.get("status"),
                scope=data.get("scope"),
                search=data.get("search"),
            )
            return [service.to_dict(sub, plan) for sub, plan in rows]

    async def action_activate(self, payload: dict[str, Any]) -> dict[str, Any]:
        service = SubscriptionService(self.app, self)
        data = payload or {}
        async with self.app.db.get_session() as session:
            sub, plan = await service.activate_subscription(
                session,
                str(data.get("subscription_id") or ""),
                payment_id=data.get("payment_id"),
                invoice_id=data.get("invoice_id"),
            )
            await session.commit()
            return service.to_dict(sub, plan)

    async def action_renew(self, payload: dict[str, Any]) -> dict[str, Any]:
        service = SubscriptionService(self.app, self)
        data = payload or {}
        async with self.app.db.get_session() as session:
            sub, plan, cycle = await service.renew_subscription(
                session,
                str(data.get("subscription_id") or ""),
                payment_id=data.get("payment_id"),
                invoice_id=data.get("invoice_id"),
            )
            await session.commit()
            res = service.to_dict(sub, plan)
            res["latest_cycle"] = service.cycle_to_dict(cycle)
            return res

    async def action_change_plan(self, payload: dict[str, Any]) -> dict[str, Any]:
        service = SubscriptionService(self.app, self)
        data = payload or {}
        async with self.app.db.get_session() as session:
            sub, plan, prorata = await service.change_plan(
                session,
                str(data.get("subscription_id") or ""),
                new_plan_id=data.get("new_plan_id"),
                new_plan_code=data.get("new_plan_code"),
                new_quantity=data.get("new_quantity"),
            )
            await session.commit()
            res = service.to_dict(sub, plan)
            res["prorata_amount"] = float(prorata)
            return res

    async def action_cancel(self, payload: dict[str, Any]) -> dict[str, Any]:
        service = SubscriptionService(self.app, self)
        data = payload or {}
        async with self.app.db.get_session() as session:
            sub, plan = await service.cancel_subscription(
                session,
                str(data.get("subscription_id") or ""),
                immediate=bool(data.get("immediate", False)),
                reason=data.get("reason"),
            )
            await session.commit()
            return service.to_dict(sub, plan)

    async def action_refund_cycle(self, payload: dict[str, Any]) -> dict[str, Any]:
        service = SubscriptionService(self.app, self)
        async with self.app.db.get_session() as session:
            cycle = await service.refund_cycle(session, str((payload or {}).get("cycle_id") or ""))
            await session.commit()
            return service.cycle_to_dict(cycle)

    async def action_check_entitlement(self, payload: dict[str, Any]) -> dict[str, Any]:
        service = SubscriptionService(self.app, self)
        data = payload or {}
        async with self.app.db.get_session(read_only=True) as session:
            return await service.check_entitlement(
                session,
                subscriber_type=str(data.get("subscriber_type") or "organization"),
                subscriber_id=str(data.get("subscriber_id") or ""),
                feature=str(data.get("feature") or ""),
                scope=data.get("scope"),
            )


module = SubscriptionModule()
