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


if __name__ == "__main__":
    unittest.main()
