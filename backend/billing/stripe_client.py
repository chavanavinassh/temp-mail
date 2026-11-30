"""
Stripe Billing Client.
Handles Stripe Checkout Sessions, Billing Customer Portal, and Webhook dispatching.
Enforces strict receive-only plan limits; payment plans never enable outbound mail.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import stripe
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from models import AuditLog, Plan, Subscription, User

logger = structlog.get_logger(__name__)
settings = get_settings()

# Strict cumulative plan hierarchy: each tier inherits all features of lower tiers
# Free ⊂ Personal ⊂ Plus Family ⊂ Pro Developer
PLAN_HIERARCHY: tuple[str, ...] = ("free", "personal", "plus", "pro")
_PLAN_RANK: dict[str, int] = {name: idx for idx, name in enumerate(PLAN_HIERARCHY)}


def plan_satisfies(current_plan: str | None, required_plan: str) -> bool:
    """Return True if `current_plan` meets or exceeds `required_plan` in cumulative inheritance."""
    curr = _PLAN_RANK.get((current_plan or "free").lower(), 0)
    req = _PLAN_RANK.get(required_plan.lower(), 0)
    return curr >= req

# Default 70/30 Consumer-Family & Developer-Business Plan Catalog:
# Free (Guest), Personal (Solo Consumer), Plus Family (Household), Pro (Developer & Business)
PLAN_PRICING: dict[str, dict[str, Any]] = {
    "free": {
        "display_name": "Free Plan",
        "price_usd_monthly": 0.0,
        "price_eur_monthly": 0.0,
        "price_gbp_monthly": 0.0,
        "price_inr_monthly": 0,
        "max_inboxes": 1,
        "retention_seconds": 600,  # 10 minutes (+10m up to 1h)
        "max_message_size_bytes": 10 * 1024 * 1024,  # 10 MB
        "max_storage_bytes": 50 * 1024 * 1024,  # 50 MB
        "api_access": False,
        "api_rate_limit_per_min": 0,
        "webhook_access": False,
        "custom_domain_access": False,
        "max_custom_domains": 0,
        "max_team_seats": 1,
        "otp_extraction_tier": "basic",
        "auth_signals_tier": "basic",
        "audit_logs_retention_days": 0,
        "secure_sharing_configurable": False,
        "priority_support": False,
    },
    "personal": {
        "display_name": "Personal Plan",
        "price_usd_monthly": 2.99,
        "price_eur_monthly": 2.79,
        "price_gbp_monthly": 2.39,
        "price_inr_monthly": 149,
        "max_inboxes": 10,
        "retention_seconds": 30 * 86400,  # 30 days
        "max_message_size_bytes": 25 * 1024 * 1024,  # 25 MB
        "max_storage_bytes": 2 * 1024 * 1024 * 1024,  # 2 GB
        "api_access": False,
        "api_rate_limit_per_min": 0,
        "webhook_access": False,
        "custom_domain_access": False,
        "max_custom_domains": 0,
        "max_team_seats": 1,
        "otp_extraction_tier": "basic",
        "auth_signals_tier": "basic",
        "audit_logs_retention_days": 0,
        "secure_sharing_configurable": False,
        "priority_support": False,
    },
    "plus": {
        "display_name": "Plus Family Plan",
        "price_usd_monthly": 5.99,
        "price_eur_monthly": 5.59,
        "price_gbp_monthly": 4.79,
        "price_inr_monthly": 399,
        "max_inboxes": 25,
        "retention_seconds": 90 * 86400,  # 90 days
        "max_message_size_bytes": 50 * 1024 * 1024,  # 50 MB
        "max_storage_bytes": 10 * 1024 * 1024 * 1024,  # 10 GB
        "api_access": False,
        "api_rate_limit_per_min": 0,
        "webhook_access": False,
        "custom_domain_access": True,
        "max_custom_domains": 2,
        "max_team_seats": 5,
        "otp_extraction_tier": "advanced",
        "auth_signals_tier": "advanced",
        "audit_logs_retention_days": 0,
        "secure_sharing_configurable": False,  # 7-day fixed share link
        "priority_support": False,
    },
    "pro": {
        "display_name": "Pro Developer Plan",
        "price_usd_monthly": 14.99,
        "price_eur_monthly": 13.99,
        "price_gbp_monthly": 11.99,
        "price_inr_monthly": 999,
        "max_inboxes": 100,
        "retention_seconds": 90 * 86400,  # 90 days (custom on quote)
        "max_message_size_bytes": 100 * 1024 * 1024,  # 100 MB
        "max_storage_bytes": 50 * 1024 * 1024 * 1024,  # 50 GB
        "api_access": True,
        "api_rate_limit_per_min": 300,
        "webhook_access": True,
        "custom_domain_access": True,
        "max_custom_domains": -1,  # Unlimited
        "max_team_seats": -1,  # Unlimited
        "otp_extraction_tier": "advanced",
        "auth_signals_tier": "advanced",
        "audit_logs_retention_days": 90,
        "secure_sharing_configurable": True,  # 1-90 days configurable
        "priority_support": True,
    },
}



class StripeBillingClient:
    def __init__(self) -> None:
        if settings.stripe_secret_key:
            stripe.api_key = settings.stripe_secret_key

    async def get_or_create_customer(self, user: User, db: AsyncSession) -> str:
        """Retrieve existing Stripe Customer ID or create a new one."""
        if user.stripe_customer_id:
            return user.stripe_customer_id

        if not settings.stripe_secret_key:
            # Mock customer ID for dev / testing when Stripe keys are unset
            mock_id = f"cus_mock_{user.id.hex[:12]}"
            user.stripe_customer_id = mock_id
            await db.commit()
            return mock_id

        customer = stripe.Customer.create(
            email=user.email,
            metadata={"user_id": str(user.id), "region": user.region},
        )
        user.stripe_customer_id = customer.id
        await db.commit()
        logger.info("stripe_customer_created", user_id=str(user.id), customer_id=customer.id)
        return customer.id

    async def create_checkout_session(
        self,
        user: User,
        plan: Plan,
        db: AsyncSession,
        interval: str = "month",
        success_url: str | None = None,
        cancel_url: str | None = None,
    ) -> tuple[str, str]:
        """
        Create a Stripe Checkout Session in subscription mode.
        Returns (checkout_url, session_id).
        """
        customer_id = await self.get_or_create_customer(user, db)
        success_target = success_url or settings.billing_success_url
        cancel_target = cancel_url or settings.billing_cancel_url

        if not settings.stripe_secret_key:
            # Fallback mock checkout for test environments
            mock_session_id = f"cs_test_mock_{uuid.uuid4().hex[:12]}"
            mock_checkout_url = f"{success_target}?session_id={mock_session_id}&plan={plan.name}&interval={interval}"
            return mock_checkout_url, mock_session_id

        # Determine price configuration (prefer canonical personal|plus|pro price IDs, fallback to legacy env)
        is_year = interval == "year"
        legacy_alias = {"personal": "basic", "plus": "premium", "pro": "business"}.get(plan.name, "")
        suffix = "_annual" if is_year else ""
        price_id = (
            getattr(settings, f"stripe_price_id_{plan.name}{suffix}", "")
            or (getattr(settings, f"stripe_price_id_{legacy_alias}{suffix}", "") if legacy_alias else "")
        )
        if price_id:
            line_items = [{"price": price_id, "quantity": 1}]
        else:
            # Dynamic recurring line item using configured DB plan price & regional currency
            tier_info = PLAN_PRICING.get(plan.name, {})
            use_inr = (user.region or "").lower().startswith("in") and (
                getattr(plan, "price_inr_monthly", None) is not None or tier_info.get("price_inr_monthly") is not None
            )
            if use_inr:
                db_inr = getattr(plan, "price_inr_monthly", None)
                monthly_inr = int(db_inr) if db_inr is not None else int(tier_info.get("price_inr_monthly", 149))
                unit_amount = int(monthly_inr * 10 * 100) if is_year else int(monthly_inr * 100)
                currency_code = "inr"
            else:
                db_usd = getattr(plan, "price_usd_monthly", None)
                monthly_val = float(db_usd) if db_usd is not None else float(tier_info.get("price_usd_monthly", 4.99))
                # ~20% discount on annual billing (10x monthly price = 2 months free)
                unit_amount = int(monthly_val * 10 * 100) if is_year else int(monthly_val * 100)
                currency_code = "usd"
            line_items = [
                {
                    "price_data": {
                        "currency": currency_code,
                        "unit_amount": unit_amount,
                        "recurring": {"interval": "year" if is_year else "month"},
                        "product_data": {
                            "name": f"TempMail {plan.display_name} ({'Annual' if is_year else 'Monthly'})",
                            "description": (
                                f"Strictly receive-only disposable email "
                                f"({plan.max_inboxes} inboxes, {plan.retention_seconds // 86400}d retention)"
                            ),
                        },
                    },
                    "quantity": 1,
                }
            ]

        session = stripe.checkout.Session.create(
            customer=customer_id,
            mode="subscription",
            payment_method_types=["card"],
            line_items=line_items,
            client_reference_id=str(user.id),
            metadata={
                "user_id": str(user.id),
                "plan_id": str(plan.id),
                "plan_name": plan.name,
            },
            success_url=f"{success_target}&session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=cancel_target,
        )

        logger.info(
            "stripe_checkout_session_created",
            user_id=str(user.id),
            plan=plan.name,
            session_id=session.id,
        )
        return session.url or "", session.id

    def create_portal_session(self, user: User, return_url: str | None = None) -> str:
        """
        Create a Stripe Customer Portal Session for managing active subscriptions.
        Returns the portal redirect URL.
        """
        if not user.stripe_customer_id:
            raise ValueError("No billing customer associated with this account. Please subscribe first.")

        return_target = return_url or settings.billing_success_url

        if not settings.stripe_secret_key:
            return f"{return_target}?portal=mock_active"

        session = stripe.billing_portal.Session.create(
            customer=user.stripe_customer_id,
            return_url=return_target,
        )
        return session.url

    def construct_webhook_event(self, payload: bytes, sig_header: str) -> dict:
        """Verify webhook cryptographic signature and return event dict."""
        if not settings.stripe_webhook_secret:
            # In test mode without secret, attempt json parse
            import json
            return json.loads(payload.decode("utf-8"))

        event = stripe.Webhook.construct_event(
            payload=payload,
            sig_header=sig_header,
            secret=settings.stripe_webhook_secret,
        )
        return event

    async def handle_checkout_completed(self, session_data: dict, db: AsyncSession) -> None:
        """Process checkout.session.completed event and upgrade user plan."""
        client_ref = session_data.get("client_reference_id")
        metadata = session_data.get("metadata", {})
        user_id_str = client_ref or metadata.get("user_id")
        plan_name = metadata.get("plan_name")
        subscription_id = session_data.get("subscription")
        customer_id = session_data.get("customer")

        if not user_id_str or not plan_name:
            logger.warning("checkout_completed_missing_identifiers", data=session_data)
            return

        try:
            user_uuid = uuid.UUID(user_id_str)
        except ValueError:
            logger.error("invalid_user_uuid_in_checkout", user_id=user_id_str)
            return

        # Fetch user
        user_res = await db.execute(select(User).where(User.id == user_uuid))
        user = user_res.scalar_one_or_none()
        if not user:
            logger.error("user_not_found_for_checkout", user_id=user_id_str)
            return

        # Fetch target plan
        plan_res = await db.execute(select(Plan).where(Plan.name == plan_name))
        plan = plan_res.scalars().first()
        if not plan:
            logger.error("plan_not_found_for_checkout", plan_name=plan_name)
            return

        # Update user
        user.plan_id = plan.id
        if customer_id and not user.stripe_customer_id:
            user.stripe_customer_id = str(customer_id)

        # Update or create subscription
        sub_res = await db.execute(
            select(Subscription).where(Subscription.user_id == user.id)
        )
        subscription = sub_res.scalar_one_or_none()

        now = datetime.now(UTC)
        if not subscription:
            subscription = Subscription(
                id=uuid.uuid4(),
                user_id=user.id,
                plan_id=plan.id,
                status="active",
                payment_provider="stripe",
                provider_subscription_id=str(subscription_id) if subscription_id else None,
                current_period_start=now,
                created_at=now,
            )
            db.add(subscription)
        else:
            subscription.plan_id = plan.id
            subscription.status = "active"
            subscription.payment_provider = "stripe"
            subscription.provider_subscription_id = str(subscription_id) if subscription_id else subscription.provider_subscription_id
            subscription.current_period_start = now

        # Security & Audit trail
        audit = AuditLog(
            actor_user_id=user.id,
            action="subscription_activated",
            resource_type="subscription",
            resource_id=str(subscription.id),
            event_metadata={
                "plan_name": plan.name,
                "provider": "stripe",
                "subscription_id": str(subscription_id),
            },
        )
        db.add(audit)
        await db.commit()
        logger.info("user_upgraded_via_stripe", user_id=str(user.id), plan=plan.name)

    async def handle_subscription_updated(self, sub_data: dict, db: AsyncSession) -> None:
        """Process customer.subscription.updated event."""
        sub_id = sub_data.get("id")
        status = sub_data.get("status", "active")
        current_period_end_ts = sub_data.get("current_period_end")

        if not sub_id:
            return

        res = await db.execute(
            select(Subscription).where(Subscription.provider_subscription_id == str(sub_id))
        )
        subscription = res.scalar_one_or_none()
        if not subscription:
            return

        subscription.status = status
        if current_period_end_ts:
            subscription.current_period_end = datetime.fromtimestamp(current_period_end_ts, tz=UTC)

        await db.commit()
        logger.info("subscription_updated", subscription_id=sub_id, status=status)

    async def handle_subscription_deleted(self, sub_data: dict, db: AsyncSession) -> None:
        """Process customer.subscription.deleted event (cancellation / lapse)."""
        sub_id = sub_data.get("id")
        if not sub_id:
            return

        res = await db.execute(
            select(Subscription).where(Subscription.provider_subscription_id == str(sub_id))
        )
        subscription = res.scalar_one_or_none()
        if not subscription:
            return

        subscription.status = "cancelled"

        # Downgrade user to default Free plan
        user_res = await db.execute(select(User).where(User.id == subscription.user_id))
        user = user_res.scalar_one_or_none()
        if user:
            free_res = await db.execute(select(Plan).where(Plan.name == "free"))
            free_plan = free_res.scalar_one_or_none()
            if free_plan:
                user.plan_id = free_plan.id

            audit = AuditLog(
                actor_user_id=user.id,
                action="subscription_cancelled_downgraded",
                resource_type="subscription",
                resource_id=str(subscription.id),
                event_metadata={"provider": "stripe", "subscription_id": str(sub_id)},
            )
            db.add(audit)

        await db.commit()
        logger.info("subscription_cancelled_and_downgraded", subscription_id=sub_id)


_stripe_client: StripeBillingClient | None = None


def get_stripe_client() -> StripeBillingClient:
    global _stripe_client
    if _stripe_client is None:
        _stripe_client = StripeBillingClient()
    return _stripe_client
