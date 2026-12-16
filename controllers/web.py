from __future__ import annotations

from base.components import admin_layout
from core.page_builder import Component, Page
from core.routing import Request, Response
from core.routing.decorator import require_permission


class SubscriptionWebController:
    """Contrôleur Web SPA pour MELODI Abonnements (/admin/melodi_subscription/). Zéro requête DB."""

    @staticmethod
    @require_permission("melodi_subscription.subscription:read")
    async def index(request: Request, response: Response):
        content = Component(module_name="melodi_subscription", name="subscription_shell")
        content.add_template("spa/subscription_shell.html")
        page = Page("MELODI Abonnements", admin_layout(content))
        return await response.render_page(page)
