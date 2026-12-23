import asyncio
import json
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from core.error_tracking import MelodiBusinessError
from modules.melodi_subscription.models import (
    SubscriptionBillingCycleModel,
    SubscriptionModel,
    SubscriptionPlanModel,
)
from modules.melodi_subscription.services import SubscriptionPlanService, SubscriptionService


class TestMelodiSubscription(unittest.TestCase):
    def setUp(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.mock_app = MagicMock()
        self.mock_app.event_bus = MagicMock()
        self.mock_app.event_bus.publish = AsyncMock()
        self.mock_module = MagicMock()
        self.mock_module.execute_filter = AsyncMock(side_effect=lambda name, payload: payload)

    def tearDown(self):
        self.loop.close()

    def test_plan_compute_amount_fixed_per_unit_and_tiered(self):
        fixed_plan = SubscriptionPlanModel(
            plan_id="p1", code="starter", name="Starter", pricing_model="fixed", price=15000
        )
        self.assertEqual(SubscriptionPlanService.compute_amount(fixed_plan, 5), Decimal("15000.00"))

        per_unit_plan = SubscriptionPlanModel(
            plan_id="p2", code="per_seat", name="Per Seat", pricing_model="per_unit", price=2500
        )
        self.assertEqual(SubscriptionPlanService.compute_amount(per_unit_plan, 4), Decimal("10000.00"))

        tiered_plan = SubscriptionPlanModel(
            plan_id="p3",
            code="tiered",
            name="Tiered",
            pricing_model="tiered",
            price=10000,
            metadata_json=json.dumps({"tiers": [{"up_to": 10, "price": 10000}, {"up_to": 50, "price": 35000}]}),
        )
        self.assertEqual(SubscriptionPlanService.compute_amount(tiered_plan, 8), Decimal("10000.00"))
        self.assertEqual(SubscriptionPlanService.compute_amount(tiered_plan, 25), Decimal("35000.00"))

    def test_create_subscription_emits_created_and_activated_events(self):
        async def run():
            svc = SubscriptionService(self.mock_app, self.mock_module)
            plan = SubscriptionPlanModel(
                plan_id="plan_pro",
                code="pro_monthly",
                name="Pro Mensuel",
                scope="generic",
                pricing_model="fixed",
                price=25000,
                currency_code="XAF",
                billing_interval="monthly",
                trial_days=0,
                grace_days=14,
                entitlements_json=json.dumps({"max_users": 25, "whatsapp_sync": True}),
                is_active=True,
            )
            mock_session = MagicMock()
            mock_session.flush = AsyncMock()
            res_plan = MagicMock()
            res_plan.scalar_one_or_none.return_value = plan
            mock_session.execute = AsyncMock(return_value=res_plan)

            sub, returned_plan, cycle = await svc.create_subscription(
                mock_session,
                {
                    "plan_id": "plan_pro",
                    "subscriber_type": "instance",
                    "subscriber_id": "inst-123",
                    "quantity": 1,
                },
            )

            self.assertEqual(sub.status, "active")
            self.assertEqual(returned_plan.code, "pro_monthly")
            self.assertEqual(float(cycle.amount), 25000.0)
            self.assertEqual(self.mock_app.event_bus.publish.call_count, 2)
            event_names = [call.args[1] for call in self.mock_app.event_bus.publish.call_args_list]
            self.assertEqual(event_names, ["subscription.created", "subscription.activated"])

        self.loop.run_until_complete(run())

    def test_compute_prorata_mid_cycle(self):
        start = datetime(2026, 1, 1, tzinfo=timezone.utc)
        end = start + timedelta(days=30)
        mid = start + timedelta(days=15)
        prorata = SubscriptionService.compute_prorata(
            Decimal("10000.00"), Decimal("30000.00"), start, end, now=mid
        )
        self.assertEqual(prorata, Decimal("10000.00"))

    def test_delete_subscription_respects_before_delete_veto(self):
        async def run():
            self.mock_module.execute_filter = AsyncMock(
                return_value={"allowed": False, "reason": "Lié à une licence active."}
            )
            svc = SubscriptionService(self.mock_app, self.mock_module)
            sub = SubscriptionModel(
                subscription_id="sub_1",
                reference="SUB-001",
                plan_id="plan_1",
                subscriber_type="instance",
                subscriber_id="inst_1",
                status="active",
            )
            mock_session = MagicMock()
            res_sub = MagicMock()
            res_sub.scalar_one_or_none.return_value = sub
            mock_session.execute = AsyncMock(return_value=res_sub)
            mock_session.delete = AsyncMock()

            with self.assertRaises(MelodiBusinessError) as ctx:
                await svc.delete_subscription(mock_session, "sub_1")
            self.assertEqual(ctx.exception.code, "melodi_subscription.delete_restricted")
            mock_session.delete.assert_not_called()

        self.loop.run_until_complete(run())

    def test_module_has_zero_coupling_with_melodi_hub(self):
        """Vérifie strictement que melodi_subscription ne référence jamais melodi_hub."""
        import pathlib

        root = pathlib.Path(__file__).resolve().parent.parent
        for py_file in root.rglob("*.py"):
            if "tests" in py_file.parts:
                continue
            content = py_file.read_text(encoding="utf-8")
            self.assertNotIn("melodi_hub", content, f"Couplage interdit trouvé dans {py_file}")

    def test_create_plan_hydrates_from_existing_catalog_product(self):
        async def run():
            mock_mod = MagicMock()

            async def fake_integration(mod_name, fn):
                if mod_name == "melodi_product":
                    await fn()

            mock_mod.integration_with_module = AsyncMock(side_effect=fake_integration)
            mock_mod.execute_action = AsyncMock(
                return_value={
                    "id": "prd_sub_001",
                    "sku": "PRO_YEARLY",
                    "name": "Plan Pro Annuel",
                    "description": "Catalogue description",
                    "unit_price": 120000.0,
                    "currency_code": "XAF",
                    "is_active": True,
                }
            )
            svc = SubscriptionPlanService(self.mock_app, mock_mod)
            mock_session = MagicMock()
            mock_session.flush = AsyncMock()
            res_none = MagicMock()
            res_none.scalar_one_or_none.return_value = None
            mock_session.execute = AsyncMock(return_value=res_none)

            plan = await svc.create_plan(
                mock_session,
                {"product_id": "prd_sub_001", "billing_interval": "yearly"},
            )
            self.assertEqual(plan.product_id, "prd_sub_001")
            self.assertEqual(plan.code, "pro_yearly")
            self.assertEqual(plan.name, "Plan Pro Annuel")
            self.assertEqual(float(plan.price), 120000.0)
            mock_mod.execute_action.assert_awaited_once_with(
                "melodi_product", "products.get", {"product_id": "prd_sub_001"}
            )

        self.loop.run_until_complete(run())

    def test_create_plan_auto_syncs_new_product_to_melodi_product(self):
        async def run():
            mock_mod = MagicMock()

            async def fake_integration(mod_name, fn):
                if mod_name == "melodi_product":
                    await fn()

            mock_mod.integration_with_module = AsyncMock(side_effect=fake_integration)
            mock_mod.execute_action = AsyncMock(return_value={"id": "prd_auto_999"})
            svc = SubscriptionPlanService(self.mock_app, mock_mod)
            mock_session = MagicMock()
            mock_session.flush = AsyncMock()
            res_none = MagicMock()
            res_none.scalar_one_or_none.return_value = None
            mock_session.execute = AsyncMock(return_value=res_none)

            plan = await svc.create_plan(
                mock_session,
                {"code": "starter_m", "name": "Starter Mensuel", "price": 10000, "currency_code": "XAF"},
            )
            self.assertEqual(plan.product_id, "prd_auto_999")
            call_args = mock_mod.execute_action.call_args.args
            self.assertEqual(call_args[0], "melodi_product")
            self.assertEqual(call_args[1], "products.save")
            self.assertEqual(call_args[2]["product_type"], "subscription")
            self.assertEqual(call_args[2]["source_module"], "melodi_subscription")

        self.loop.run_until_complete(run())

    def test_sync_from_product_updates_linked_plan(self):
        async def run():
            svc = SubscriptionPlanService(self.mock_app, self.mock_module)
            plan = SubscriptionPlanModel(
                plan_id="plan_1",
                product_id="prd_123",
                code="pro",
                name="Ancien Nom",
                price=15000,
                currency_code="XAF",
                is_active=True,
            )
            mock_session = MagicMock()
            mock_session.flush = AsyncMock()
            res_list = MagicMock()
            res_list.scalars.return_value.all.return_value = [plan]
            mock_session.execute = AsyncMock(return_value=res_list)

            count = await svc.sync_from_product(
                mock_session,
                {"id": "prd_123", "name": "Nouveau Nom", "unit_price": 20000, "currency_code": "EUR", "is_active": False},
            )
            self.assertEqual(count, 1)
            self.assertEqual(plan.name, "Nouveau Nom")
            self.assertEqual(float(plan.price), 20000.0)
            self.assertEqual(plan.currency_code, "EUR")
            self.assertFalse(plan.is_active)

        self.loop.run_until_complete(run())

    def test_create_subscription_billing_waived_free_launch(self):
        async def run():
            svc = SubscriptionService(self.mock_app, self.mock_module)
            plan = SubscriptionPlanModel(
                plan_id="plan_paid",
                product_id="prd_paid",
                code="pro_m",
                name="Pro",
                scope="generic",
                pricing_model="fixed",
                price=30000,
                currency_code="XAF",
                billing_interval="monthly",
                trial_days=14,
                grace_days=14,
                entitlements_json="{}",
                is_active=True,
            )
            mock_session = MagicMock()
            mock_session.flush = AsyncMock()
            res_plan = MagicMock()
            res_plan.scalar_one_or_none.return_value = plan
            mock_session.execute = AsyncMock(return_value=res_plan)

            sub, _, cycle = await svc.create_subscription(
                mock_session,
                {
                    "plan_id": "plan_paid",
                    "subscriber_type": "instance",
                    "subscriber_id": "inst-free-1",
                    "billing_waived": True,
                },
            )
            self.assertEqual(sub.status, "active")
            self.assertEqual(float(sub.total_amount), 0.0)
            self.assertEqual(float(cycle.amount), 0.0)
            self.assertFalse(sub.auto_renew)
            meta = json.loads(sub.metadata_json)
            self.assertTrue(meta["billing_waived"])
            self.assertEqual(meta["catalog_amount"], 30000.0)

        self.loop.run_until_complete(run())


if __name__ == "__main__":
    unittest.main()
