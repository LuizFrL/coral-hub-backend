from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.models.subscription import Subscription
from app.models.user import User
from app.schemas.subscription import (
    CheckoutResponse,
    CreateCheckoutRequest,
    SubscriptionResponse,
)

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])


@router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout(
    data: CreateCheckoutRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Create a Stripe checkout session for subscription."""
    import stripe

    from app.config import settings

    stripe.api_key = settings.stripe_secret_key

    if not stripe.api_key:
        raise HTTPException(status_code=503, detail="Payments not configured")

    price_id = (
        settings.stripe_pro_price_id
        if data.plan_tier == "pro"
        else settings.stripe_elite_price_id
    )

    try:
        checkout_session = stripe.checkout.Session.create(
            mode="subscription",
            payment_method_types=["card", "boleto", "pix"],
            line_items=[{"price": price_id, "quantity": 1}],
            customer_email=user.email,
            metadata={"user_id": str(user.id), "plan_tier": data.plan_tier},
            success_url=f"{settings.cors_origins[0]}/subscription/success",
            cancel_url=f"{settings.cors_origins[0]}/subscription/cancel",
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    return CheckoutResponse(checkout_url=checkout_session.url)


@router.get("/current", response_model=SubscriptionResponse | None)
async def get_current_subscription(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(Subscription)
        .where(Subscription.user_id == user.id, Subscription.status == "active")
        .order_by(Subscription.created_at.desc())
    )
    return result.scalar_one_or_none()


@router.post("/webhook")
async def stripe_webhook(request: Request, db: Annotated[AsyncSession, Depends(get_db)]):
    """Handle Stripe webhook events."""
    import stripe

    from app.config import settings

    stripe.api_key = settings.stripe_secret_key
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature")

    try:
        event = stripe.Webhook.construct_event(payload, sig_header, settings.stripe_webhook_secret)
    except (ValueError, stripe.error.SignatureVerificationError):
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        user_id = session["metadata"]["user_id"]
        plan_tier = session["metadata"]["plan_tier"]

        # Create subscription record
        subscription = Subscription(
            user_id=user_id,
            plan_tier=plan_tier,
            billing_source="stripe",
            external_subscription_id=session.get("subscription"),
            status="active",
            billing_period="monthly",
        )
        db.add(subscription)

        # Update user tier
        result = await db.execute(select(User).where(User.id == user_id))
        user = result.scalar_one_or_none()
        if user:
            user.subscription_tier = plan_tier

    elif event["type"] == "customer.subscription.deleted":
        sub_data = event["data"]["object"]
        result = await db.execute(
            select(Subscription).where(
                Subscription.external_subscription_id == sub_data["id"]
            )
        )
        subscription = result.scalar_one_or_none()
        if subscription:
            subscription.status = "canceled"
            # Reset user tier
            user_result = await db.execute(
                select(User).where(User.id == subscription.user_id)
            )
            user = user_result.scalar_one_or_none()
            if user:
                user.subscription_tier = "free"

    return {"status": "ok"}
