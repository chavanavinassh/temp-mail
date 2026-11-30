"""
Billing and subscription router.
Exposes public plan catalog, Stripe Checkout, Customer Portal, and Webhook listener.
"""
from __future__ import annotations

import uuid

import stripe
import structlog
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.security import get_current_user, get_optional_current_user
from billing.features import (
    DEFAULT_WILDCARD_CAPS,
    FEATURE_CATALOG,
    LIMIT_CATALOG,
    default_features_for_plan,
    default_limits_for_plan,
    plan_wildcard_alias_cap,
    resolve_plan_features,
    resolve_plan_limits,
)
from billing.stripe_client import PLAN_PRICING, get_stripe_client
from database import get_db
from models import AuditLog, Plan, Subscription, User
from pydantic import BaseModel
from schemas import (
    CheckoutSessionRequest,
    CheckoutSessionResponse,
    PlanResponse,
    PortalSessionResponse,
    SubscriptionResponse,
)

logger = structlog.get_logger(__name__)
router = APIRouter()
stripe_client = get_stripe_client()


async def _ensure_seeded_plans(db: AsyncSession) -> list[Plan]:
    """Ensure catalog plans exist in database."""
    res = await db.execute(select(Plan).order_by(Plan.max_inboxes.asc()))
    plans = res.scalars().all()
    if len(plans) >= 4:
        return list(plans)

    existing_names = {p.name for p in plans}
    canonical_plans = ["free", "personal", "plus", "pro"]
    for name in canonical_plans:
        data = PLAN_PRICING[name]
        if name not in existing_names:
            new_plan = Plan(
                id=uuid.uuid4(),
                name=name,
                display_name=data["display_name"],
                max_inboxes=data["max_inboxes"],
                retention_seconds=data["retention_seconds"],
                max_message_size_bytes=data["max_message_size_bytes"],
                max_storage_bytes=data.get("max_storage_bytes", 1_073_741_824),
                max_custom_domains=data.get("max_custom_domains", 0),
                max_team_seats=data.get("max_team_seats", 1),
                api_access=data["api_access"],
                api_rate_limit_per_min=data.get("api_rate_limit_per_min", 60),
                webhook_access=data["webhook_access"],
                custom_domain_access=data["custom_domain_access"],
                price_usd_monthly=data.get("price_usd_monthly", 0.0),
                price_inr_monthly=data["price_inr_monthly"],
                otp_extraction_tier=data.get("otp_extraction_tier", "basic"),
                auth_signals_tier=data.get("auth_signals_tier", "basic"),
                audit_logs_retention_days=data.get("audit_logs_retention_days", 0),
                secure_sharing_configurable=data.get("secure_sharing_configurable", False),
                priority_support=data.get("priority_support", False),
                max_wildcard_aliases=DEFAULT_WILDCARD_CAPS.get(name, 0),
                features=default_features_for_plan(name),
                feature_limits=default_limits_for_plan(name),
                is_active=True,
            )
            db.add(new_plan)
    await db.commit()

    res = await db.execute(select(Plan).order_by(Plan.max_inboxes.asc()))
    return list(res.scalars().all())


# ---------------------------------------------------------------------------
# GET /api/v1/billing/plans
# ---------------------------------------------------------------------------


@router.get(
    "/billing/plans",
    response_model=list[PlanResponse],
    summary="List available subscription plans",
)
async def list_plans(db: AsyncSession = Depends(get_db)):
    """Returns all available subscription plans and their receive-only quotas."""
    plans = await _ensure_seeded_plans(db)
    responses = []
    for p in plans:
        usd_price = getattr(p, "price_usd_monthly", None)
        if usd_price is None:
            usd_price = PLAN_PRICING.get(p.name, {}).get("price_usd_monthly", 0.0)
        inr_price = p.price_inr_monthly if p.price_inr_monthly is not None else PLAN_PRICING.get(p.name, {}).get("price_inr_monthly", 0)
        responses.append(
            PlanResponse(
                id=p.id,
                name=p.name,
                display_name=p.display_name,
                max_inboxes=p.max_inboxes,
                retention_seconds=p.retention_seconds,
                max_message_size_bytes=p.max_message_size_bytes,
                max_storage_bytes=getattr(p, "max_storage_bytes", 1_073_741_824),
                max_custom_domains=getattr(p, "max_custom_domains", 0),
                max_team_seats=getattr(p, "max_team_seats", 1),
                api_access=p.api_access,
                api_rate_limit_per_min=getattr(p, "api_rate_limit_per_min", 60),
                webhook_access=p.webhook_access,
                custom_domain_access=p.custom_domain_access,
                otp_extraction_tier=getattr(p, "otp_extraction_tier", "basic"),
                auth_signals_tier=getattr(p, "auth_signals_tier", "basic"),
                audit_logs_retention_days=getattr(p, "audit_logs_retention_days", 0),
                secure_sharing_configurable=getattr(p, "secure_sharing_configurable", False),
                priority_support=getattr(p, "priority_support", False),
                max_wildcard_aliases=plan_wildcard_alias_cap(p),
                features=resolve_plan_features(p),
                feature_limits=resolve_plan_limits(p),
                price_usd_monthly=float(usd_price),
                price_inr_monthly=int(inr_price),
                is_active=p.is_active,
            )
        )
    return responses


@router.get(
    "/billing/features-catalog",
    summary="List ordered capability catalog metadata for dynamic feature matrix",
)
async def list_public_features_catalog() -> list[dict]:
    """Return every platform capability with category, label, description, and default tier membership."""
    return FEATURE_CATALOG


@router.get(
    "/billing/limits-catalog",
    summary="List ordered per-feature numeric limit catalog metadata",
)
async def list_public_limits_catalog() -> list[dict]:
    """Return every configurable plan limit/count definition."""
    return LIMIT_CATALOG


class CustomQuoteRequest(BaseModel):
    name: str
    email: str
    company: str | None = None
    organization: str | None = None
    inbox_volume: str | None = None
    expected_inboxes: str | None = None
    custom_domains_count: int | None = None
    team_seats: int | None = None
    retention_days: int | None = None
    retention_preference: str | None = None
    notes: str | None = None
    use_case_notes: str | None = None


class CustomQuoteResponse(BaseModel):
    message: str
    inquiry_id: str
    status: str = "received"
    success: bool = True


@router.post(
    "/billing/custom-quote",
    response_model=CustomQuoteResponse,
    summary="Submit on-demand custom inquiry for Pro plan",
)
async def request_custom_quote(
    body: CustomQuoteRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User | None = Depends(get_optional_current_user),
):
    """Submits custom enterprise/fleet volume requirements for the Pro plan."""
    inquiry_id = f"quote_{uuid.uuid4().hex[:10]}"
    actor_id = current_user.id if current_user else None

    company_val = body.company or body.organization
    volume_val = body.inbox_volume or body.expected_inboxes or "custom"
    notes_val = body.notes or body.use_case_notes

    audit_entry = AuditLog(
        id=uuid.uuid4(),
        actor_user_id=actor_id,
        action="billing.custom_quote_requested",
        resource_type="plan_quote",
        resource_id=inquiry_id,
        ip_address=request.client.host if request.client else None,
        event_metadata={
            "name": body.name,
            "email": body.email,
            "company": company_val,
            "inbox_volume": volume_val,
            "custom_domains_count": body.custom_domains_count,
            "team_seats": body.team_seats,
            "retention": body.retention_preference or (f"{body.retention_days}d" if body.retention_days else None),
            "notes": notes_val,
        },
    )
    db.add(audit_entry)
    await db.commit()

    logger.info("custom_quote_requested", inquiry_id=inquiry_id, email=body.email, volume=volume_val)
    return CustomQuoteResponse(
        message="Thank you! Your custom Pro plan inquiry has been received. Our team will contact you within 1 business hour.",
        inquiry_id=inquiry_id,
        status="received",
        success=True,
    )


# ---------------------------------------------------------------------------
# POST /api/v1/billing/checkout
# ---------------------------------------------------------------------------


@router.post(
    "/billing/checkout",
    response_model=CheckoutSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Stripe Checkout Session",
)
async def create_checkout_session(
    body: CheckoutSessionRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Initializes a Stripe Checkout session to upgrade the user's plan."""
    req_name = body.plan_name.lower().strip()
    if req_name == "free":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot create a paid checkout session for the Free plan.",
        )

    await _ensure_seeded_plans(db)
    res = await db.execute(select(Plan).where(Plan.name == req_name, Plan.is_active.is_(True)))
    plan = res.scalars().first()
    if not plan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Plan '{body.plan_name}' does not exist.",
        )

    try:
        url, session_id = await stripe_client.create_checkout_session(
            user=current_user,
            plan=plan,
            db=db,
            interval=body.interval,
            success_url=body.success_url,
            cancel_url=body.cancel_url,
        )
    except Exception as exc:
        logger.error("checkout_creation_error", user_id=str(current_user.id), error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initialize checkout session with payment provider.",
        ) from exc

    return CheckoutSessionResponse(checkout_url=url, session_id=session_id)


# ---------------------------------------------------------------------------
# POST /api/v1/billing/portal
# ---------------------------------------------------------------------------


@router.post(
    "/billing/portal",
    response_model=PortalSessionResponse,
    summary="Create Stripe Customer Billing Portal Session",
)
async def create_portal_session(
    current_user: User = Depends(get_current_user),
):
    """Directs the user to the Stripe Billing Portal to manage payment methods or cancel."""
    try:
        portal_url = stripe_client.create_portal_session(user=current_user)
    except ValueError as val_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(val_err),
        ) from val_err
    except Exception as exc:
        logger.error("portal_creation_error", user_id=str(current_user.id), error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to open customer billing portal.",
        ) from exc

    return PortalSessionResponse(portal_url=portal_url)



# ---------------------------------------------------------------------------
# GET /api/v1/billing/subscription
# ---------------------------------------------------------------------------


@router.get(
    "/billing/subscription",
    response_model=SubscriptionResponse,
    summary="Get current user subscription details",
)
async def get_subscription(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Returns active subscription and tier metadata for the authenticated user."""
    # Ensure plans seeded
    await _ensure_seeded_plans(db)

    # Fetch user's plan
    plan = current_user.plan
    if not plan:
        res = await db.execute(select(Plan).where(Plan.name == "free"))
        plan = res.scalar_one()

    # Fetch active subscription record
    sub_res = await db.execute(
        select(Subscription).where(Subscription.user_id == current_user.id)
    )
    sub = sub_res.scalar_one_or_none()

    usd_price = getattr(plan, "price_usd_monthly", None)
    if usd_price is None:
        usd_price = PLAN_PRICING.get(plan.name, {}).get("price_usd_monthly", 0.0)
    inr_price = (
        plan.price_inr_monthly
        if plan.price_inr_monthly is not None
        else PLAN_PRICING.get(plan.name, {}).get("price_inr_monthly", 0)
    )
    plan_resp = PlanResponse(
        id=plan.id,
        name=plan.name,
        display_name=plan.display_name,
        max_inboxes=plan.max_inboxes,
        retention_seconds=plan.retention_seconds,
        max_message_size_bytes=plan.max_message_size_bytes,
        max_storage_bytes=getattr(plan, "max_storage_bytes", 1_073_741_824),
        max_custom_domains=getattr(plan, "max_custom_domains", 0),
        max_team_seats=getattr(plan, "max_team_seats", 1),
        api_access=plan.api_access,
        api_rate_limit_per_min=getattr(plan, "api_rate_limit_per_min", 60),
        webhook_access=plan.webhook_access,
        custom_domain_access=plan.custom_domain_access,
        otp_extraction_tier=getattr(plan, "otp_extraction_tier", "basic"),
        auth_signals_tier=getattr(plan, "auth_signals_tier", "basic"),
        audit_logs_retention_days=getattr(plan, "audit_logs_retention_days", 0),
        secure_sharing_configurable=getattr(plan, "secure_sharing_configurable", False),
        priority_support=getattr(plan, "priority_support", False),
        price_usd_monthly=float(usd_price),
        price_inr_monthly=int(inr_price),
        is_active=plan.is_active,
    )

    return SubscriptionResponse(
        plan=plan_resp,
        status=sub.status if sub else "active",
        payment_provider=sub.payment_provider if sub else None,
        provider_subscription_id=sub.provider_subscription_id if sub else None,
        current_period_start=sub.current_period_start if sub else None,
        current_period_end=sub.current_period_end if sub else None,
    )


# ---------------------------------------------------------------------------
# POST /api/v1/billing/webhook
# ---------------------------------------------------------------------------


@router.post(
    "/billing/webhook",
    status_code=status.HTTP_200_OK,
    summary="Stripe Webhook Listener",
)
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(None, alias="Stripe-Signature"),
    db: AsyncSession = Depends(get_db),
):
    """Processes incoming events from Stripe with cryptographic verification."""
    await _ensure_seeded_plans(db)
    payload = await request.body()
    try:
        event = stripe_client.construct_webhook_event(
            payload=payload,
            sig_header=stripe_signature or "",
        )
    except stripe.SignatureVerificationError as exc:
        logger.warning("stripe_webhook_invalid_signature", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid signature header",
        ) from exc
    except Exception as exc:
        logger.error("stripe_webhook_parse_error", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook payload error",
        ) from exc


    event_type = event.get("type", "")
    event_data = event.get("data", {}).get("object", {})

    logger.info("stripe_webhook_received", event_type=event_type)

    if event_type == "checkout.session.completed":
        await stripe_client.handle_checkout_completed(event_data, db)
    elif event_type == "customer.subscription.updated":
        await stripe_client.handle_subscription_updated(event_data, db)
    elif event_type == "customer.subscription.deleted":
        await stripe_client.handle_subscription_deleted(event_data, db)

    return {"status": "success", "event": event_type}


# ---------------------------------------------------------------------------
# GET /api/v1/billing/geo-currency
# ---------------------------------------------------------------------------


@router.get(
    "/billing/geo-currency",
    summary="Detect currency dynamically based on client region/locale",
)
async def get_geo_currency(request: Request) -> dict:
    """Detect regional currency (USD, EUR, GBP, INR) based on headers."""
    country = (
        request.headers.get("cf-ipcountry")
        or request.headers.get("x-country-code")
        or ""
    ).upper()
    accept_lang = request.headers.get("accept-language", "").lower()

    if country == "IN" or "en-in" in accept_lang or "hi" in accept_lang:
        currency = "INR"
    elif country == "GB" or "en-gb" in accept_lang:
        currency = "GBP"
    elif country in ("DE", "FR", "ES", "IT", "NL", "IE", "PT", "AT", "BE", "FI", "GR"):
        currency = "EUR"
    elif any(lang in accept_lang for lang in ("de", "fr", "es", "it", "nl")):
        currency = "EUR"
    else:
        currency = "USD"

    return {
        "detected_currency": currency,
        "country": country or None,
    }

