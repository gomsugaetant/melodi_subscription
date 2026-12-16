from core import get_prefix_table
from core.db.base_module_tables import BaseModuleTables

MODULE_NAME = "melodi_subscription"
PREFIX_TABLE = get_prefix_table(MODULE_NAME)


class SubscriptionTables(BaseModuleTables):
    PLANS = f"{PREFIX_TABLE}plans"
    SUBSCRIPTIONS = f"{PREFIX_TABLE}subscriptions"
    SUBSCRIPTION_ITEMS = f"{PREFIX_TABLE}subscription_items"
    BILLING_CYCLES = f"{PREFIX_TABLE}billing_cycles"
