from __future__ import annotations

import json
from typing import Any

from core.error_tracking import MelodiBusinessError
from core.routing import Request, Response
from core.routing.decorator import require_permission
from modules.melodi_subscription.services import SubscriptionPlanService, SubscriptionService


async def _parse_body(request: Request) -> dict[str, Any]:
    if isinstance(getattr(request, "json", None), dict):
        return request.json
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _json_response(response: Response, payload: dict[str, Any], status_code: int = 200):
    return response.render_json(payload, status_code=status_code)


class SubscriptionAPIController:
    """Contrôleur REST API-First pour melodi_subscription."""

    @staticmethod
    @require_permission("melodi_subscription.subscription:read")
    async def stats(request: Request, response: Response):
        service = SubscriptionService(request.app, request.module)
        async with request.app.db.get_session(read_only=True) as session:
            data = await service.get_stats(session)
        return _json_response(response, {"success": True, "data": data})

    @staticmethod
    @require_permission("melodi_subscription.subscription:read")
    async def list_catalog_products(request: Request, response: Response):
        """Retourne les produits de type abonnement depuis melodi_product s'il est installé."""
        available = False
        items: list[dict[str, Any]] = []
        search = request.query.get("search")

        async def _load():
            nonlocal available, items
            available = True
            res = await request.module.execute_action(
                "melodi_product",
                "products.list",
                {"product_type": "subscription", "active_only": True, "search": search, "limit": 200},
            )
            if isinstance(res, dict) and isinstance(res.get("items"), list):
                items = res["items"]

        try:
            await request.module.integration_with_module("melodi_product", _load)
        except Exception:
            available = False
            items = []

        return _json_response(
            response,
            {"success": True, "data": {"available": available, "items": items}, "meta": {"total": len(items)}},
        )

    @staticmethod
    @require_permission("melodi_subscription.subscription:read")
    async def list_plans(request: Request, response: Response):
        service = SubscriptionPlanService(request.app, request.module)
        scope = request.query.get("scope")
        external_ref = request.query.get("external_ref")
        active_only = str(request.query.get("active_only", "")).lower() in ("1", "true", "yes")
        search = request.query.get("search")
        async with request.app.db.get_session(read_only=True) as session:
            plans = await service.list_plans(
                session,
                scope=scope,
                external_ref=external_ref,
                active_only=active_only,
                search=search,
            )
            data = [service.to_dict(p) for p in plans]
        return _json_response(response, {"success": True, "data": data, "meta": {"total": len(data)}})

    @staticmethod
    @require_permission("melodi_subscription.subscription:write")
    async def create_plan(request: Request, response: Response):
        body = await _parse_body(request)
        service = SubscriptionPlanService(request.app, request.module)
        try:
            async with request.app.db.get_session() as session:
                plan = await service.create_plan(session, body)
                await session.commit()
                data = service.to_dict(plan)
            return _json_response(response, {"success": True, "data": data}, status_code=201)
        except MelodiBusinessError as exc:
            return _json_response(
                response,
                {"success": False, "error": {"code": exc.code, "message": str(exc)}},
                status_code=getattr(exc, "http_status", 400) or 400,
            )

    @staticmethod
    @require_permission("melodi_subscription.subscription:write")
    async def update_plan(request: Request, response: Response, plan_id: str = ""):
        body = await _parse_body(request)
        target_id = plan_id or request.query.get("id") or body.get("plan_id") or ""
        service = SubscriptionPlanService(request.app, request.module)
        try:
            async with request.app.db.get_session() as session:
                plan = await service.update_plan(session, target_id, body)
                await session.commit()
                data = service.to_dict(plan)
            return _json_response(response, {"success": True, "data": data})
        except MelodiBusinessError as exc:
            return _json_response(
                response,
                {"success": False, "error": {"code": exc.code, "message": str(exc)}},
                status_code=getattr(exc, "http_status", 400) or 400,
            )

    @staticmethod
    @require_permission("melodi_subscription.subscription:write")
    async def delete_plan(request: Request, response: Response, plan_id: str = ""):
        target_id = plan_id or request.query.get("id") or ""
        service = SubscriptionPlanService(request.app, request.module)
        try:
            async with request.app.db.get_session() as session:
                await service.delete_plan(session, target_id)
                await session.commit()
            return _json_response(response, {"success": True, "data": {"deleted": True, "plan_id": target_id}})
        except MelodiBusinessError as exc:
            return _json_response(
                response,
                {"success": False, "error": {"code": exc.code, "message": str(exc)}},
                status_code=getattr(exc, "http_status", 400) or 400,
            )

    @staticmethod
    @require_permission("melodi_subscription.subscription:read")
    async def list_subscriptions(request: Request, response: Response):
        service = SubscriptionService(request.app, request.module)
        async with request.app.db.get_session(read_only=True) as session:
            rows = await service.list_subscriptions(
                session,
                subscriber_type=request.query.get("subscriber_type"),
                subscriber_id=request.query.get("subscriber_id"),
                status=request.query.get("status"),
                scope=request.query.get("scope"),
                search=request.query.get("search"),
            )
            data = [service.to_dict(sub, plan) for sub, plan in rows]
        return _json_response(response, {"success": True, "data": data, "meta": {"total": len(data)}})

    @staticmethod
    @require_permission("melodi_subscription.subscription:write")
    async def create_subscription(request: Request, response: Response):
        body = await _parse_body(request)
        service = SubscriptionService(request.app, request.module)
        try:
            async with request.app.db.get_session() as session:
                sub, plan, cycle = await service.create_subscription(session, body)
                await session.commit()
                data = service.to_dict(sub, plan)
                data["latest_cycle"] = service.cycle_to_dict(cycle)
            return _json_response(response, {"success": True, "data": data}, status_code=201)
        except MelodiBusinessError as exc:
            return _json_response(
                response,
                {"success": False, "error": {"code": exc.code, "message": str(exc)}},
                status_code=getattr(exc, "http_status", 400) or 400,
            )

    @staticmethod
    @require_permission("melodi_subscription.subscription:write")
    async def renew_subscription(request: Request, response: Response):
        body = await _parse_body(request)
        sub_id = body.get("subscription_id") or request.query.get("id") or ""
        service = SubscriptionService(request.app, request.module)
        try:
            async with request.app.db.get_session() as session:
                sub, plan, cycle = await service.renew_subscription(
                    session,
                    sub_id,
                    payment_id=body.get("payment_id"),
                    invoice_id=body.get("invoice_id"),
                )
                await session.commit()
                data = service.to_dict(sub, plan)
                data["latest_cycle"] = service.cycle_to_dict(cycle)
            return _json_response(response, {"success": True, "data": data})
        except MelodiBusinessError as exc:
            return _json_response(
                response,
                {"success": False, "error": {"code": exc.code, "message": str(exc)}},
                status_code=getattr(exc, "http_status", 400) or 400,
            )

    @staticmethod
    @require_permission("melodi_subscription.subscription:write")
    async def change_plan(request: Request, response: Response):
        body = await _parse_body(request)
        sub_id = body.get("subscription_id") or request.query.get("id") or ""
        service = SubscriptionService(request.app, request.module)
        try:
            async with request.app.db.get_session() as session:
                sub, plan, prorata = await service.change_plan(
                    session,
                    sub_id,
                    new_plan_id=body.get("new_plan_id"),
                    new_plan_code=body.get("new_plan_code"),
                    new_quantity=body.get("new_quantity"),
                )
                await session.commit()
                data = service.to_dict(sub, plan)
                data["prorata_amount"] = float(prorata)
            return _json_response(response, {"success": True, "data": data})
        except MelodiBusinessError as exc:
            return _json_response(
                response,
                {"success": False, "error": {"code": exc.code, "message": str(exc)}},
                status_code=getattr(exc, "http_status", 400) or 400,
            )

    @staticmethod
    @require_permission("melodi_subscription.subscription:write")
    async def cancel_subscription(request: Request, response: Response):
        body = await _parse_body(request)
        sub_id = body.get("subscription_id") or request.query.get("id") or ""
        service = SubscriptionService(request.app, request.module)
        try:
            async with request.app.db.get_session() as session:
                sub, plan = await service.cancel_subscription(
                    session,
                    sub_id,
                    immediate=bool(body.get("immediate", False)),
                    reason=body.get("reason"),
                )
                await session.commit()
                data = service.to_dict(sub, plan)
            return _json_response(response, {"success": True, "data": data})
        except MelodiBusinessError as exc:
            return _json_response(
                response,
                {"success": False, "error": {"code": exc.code, "message": str(exc)}},
                status_code=getattr(exc, "http_status", 400) or 400,
            )

    @staticmethod
    @require_permission("melodi_subscription.subscription:write")
    async def delete_subscription(request: Request, response: Response, subscription_id: str = ""):
        sub_id = subscription_id or request.query.get("id") or ""
        service = SubscriptionService(request.app, request.module)
        try:
            async with request.app.db.get_session() as session:
                await service.delete_subscription(session, sub_id)
                await session.commit()
            return _json_response(response, {"success": True, "data": {"deleted": True, "subscription_id": sub_id}})
        except MelodiBusinessError as exc:
            return _json_response(
                response,
                {"success": False, "error": {"code": exc.code, "message": str(exc)}},
                status_code=getattr(exc, "http_status", 400) or 400,
            )

    @staticmethod
    @require_permission("melodi_subscription.subscription:read")
    async def list_cycles(request: Request, response: Response):
        service = SubscriptionService(request.app, request.module)
        sub_id = request.query.get("subscription_id")
        async with request.app.db.get_session(read_only=True) as session:
            cycles = await service.list_cycles(session, subscription_id=sub_id)
            data = [service.cycle_to_dict(c) for c in cycles]
        return _json_response(response, {"success": True, "data": data, "meta": {"total": len(data)}})
