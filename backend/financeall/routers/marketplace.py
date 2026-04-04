"""
Marketplace endpoints for order placement and DvP settlement.

POST   /v1/orders                — Place a buy or sell order
DELETE /v1/orders/{id}           — Cancel an open order
GET    /v1/orders                — Get my orders
POST   /v1/orders/match          — Match two orders (operator, DvP settlement)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.auth.jwt import TokenPayload, get_current_user
from financeall.auth.roles import Role, require_kyc_active, require_roles
from financeall.config import get_settings
from financeall.db import get_db
from financeall.logging_config import get_logger
from financeall.models.investor import Investor, KYCStatus
from financeall.models.order import AssetType, Order, OrderSide, OrderStatus
from financeall.models.transaction import Transaction, TransactionAssetType
from financeall.services.blockchain import BlockchainService, get_blockchain_service

logger = get_logger(__name__)
settings = get_settings()
router = APIRouter(prefix="/v1/orders", tags=["Marketplace"])


# ── Marketplace ABI ────────────────────────────────────────────────────────────

MARKETPLACE_ABI = [
    {
        "inputs": [
            {"internalType": "address", "name": "assetContract", "type": "address"},
            {"internalType": "uint256", "name": "quantity", "type": "uint256"},
            {"internalType": "uint256", "name": "priceXOF", "type": "uint256"},
            {"internalType": "bool", "name": "isBuy", "type": "bool"},
        ],
        "name": "placeOrder",
        "outputs": [{"internalType": "bytes32", "name": "orderId", "type": "bytes32"}],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [{"internalType": "bytes32", "name": "orderId", "type": "bytes32"}],
        "name": "cancelOrder",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [
            {"internalType": "bytes32", "name": "buyOrderId", "type": "bytes32"},
            {"internalType": "bytes32", "name": "sellOrderId", "type": "bytes32"},
        ],
        "name": "matchOrders",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
]


# ── Schemas ────────────────────────────────────────────────────────────────────

class OrderCreate(BaseModel):
    asset_type: AssetType
    asset_contract: str = Field(..., pattern=r"^0x[0-9a-fA-F]{40}$")
    side: OrderSide
    quantity: int = Field(..., ge=1)
    price_xof: int = Field(..., ge=1)
    expires_at: Optional[datetime] = None


class MatchOrdersRequest(BaseModel):
    buy_order_id: uuid.UUID
    sell_order_id: uuid.UUID


def _ok(data: Any, message: str = "OK") -> dict:
    return {"status": "success", "message": message, "data": data}


def _order_to_dict(order: Order) -> dict:
    return {
        "id": str(order.id),
        "investor_id": str(order.investor_id),
        "asset_type": order.asset_type,
        "asset_contract": order.asset_contract,
        "side": order.side,
        "quantity": order.quantity,
        "price_xof": order.price_xof,
        "total_value_xof": order.quantity * order.price_xof,
        "quantity_filled": order.quantity_filled,
        "quantity_remaining": order.quantity_remaining,
        "status": order.status,
        "tx_hash": order.tx_hash,
        "matched_order_id": str(order.matched_order_id) if order.matched_order_id else None,
        "expires_at": order.expires_at.isoformat() if order.expires_at else None,
        "created_at": order.created_at.isoformat(),
        "updated_at": order.updated_at.isoformat(),
        "_provenance": {
            "settlement": "DvP on Hyperledger Besu",
            "currency": "XOF",
        },
    }


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.post("", status_code=status.HTTP_201_CREATED)
async def place_order(
    body: OrderCreate,
    token: TokenPayload = Depends(require_kyc_active),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Place a buy or sell order on the marketplace.

    Requires ACTIVE KYC. For BUY orders, validates that the investor has sufficient
    settlement token balance. For SELL orders, validates token holdings.
    The order is recorded on-chain via the Marketplace contract.
    """
    investor_result = await db.execute(
        select(Investor).where(Investor.id == uuid.UUID(token.sub))
    )
    investor = investor_result.scalar_one_or_none()
    if not investor:
        raise HTTPException(status_code=404, detail={"status": "error", "message": "Investor not found", "data": None})

    if investor.is_aml_flagged:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"status": "error", "message": "Account is suspended due to AML review. Contact support.", "data": None},
        )

    # Balance validation
    if investor.wallet_address:
        if body.side == OrderSide.BUY:
            required = body.quantity * body.price_xof
            try:
                balance = await blockchain.get_settlement_balance(investor.wallet_address)
                if balance < required:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail={
                            "status": "error",
                            "message": f"Insufficient settlement balance. Required: {required:,} XOF, Available: {balance:,} XOF",
                            "data": {"required_xof": required, "available_xof": balance},
                        },
                    )
            except HTTPException:
                raise
            except Exception as exc:
                logger.warning("balance_check_failed", error=str(exc))

        elif body.side == OrderSide.SELL:
            try:
                holding = await blockchain.get_asset_balance(body.asset_contract, investor.wallet_address)
                if holding < body.quantity:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail={
                            "status": "error",
                            "message": f"Insufficient asset holding. Required: {body.quantity}, Available: {holding}",
                            "data": {"required": body.quantity, "available": holding},
                        },
                    )
            except HTTPException:
                raise
            except Exception as exc:
                logger.warning("holding_check_failed", error=str(exc))

    order = Order(
        investor_id=investor.id,
        asset_type=body.asset_type,
        asset_contract=body.asset_contract,
        side=body.side,
        quantity=body.quantity,
        quantity_remaining=body.quantity,
        quantity_filled=0,
        price_xof=body.price_xof,
        status=OrderStatus.OPEN,
        expires_at=body.expires_at,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(order)
    await db.flush()
    await db.refresh(order)

    # Submit to on-chain marketplace
    null_addr = "0x" + "0" * 40
    if settings.MARKETPLACE_ADDRESS != null_addr and investor.wallet_address:
        try:
            receipt = await blockchain.send_transaction(
                settings.MARKETPLACE_ADDRESS,
                MARKETPLACE_ABI,
                "placeOrder",
                body.asset_contract,
                body.quantity,
                body.price_xof,
                body.side == OrderSide.BUY,
            )
            order.tx_hash = receipt["transactionHash"].hex()
            order.updated_at = datetime.now(timezone.utc)
            await db.flush()
        except Exception as exc:
            logger.error("order_onchain_failed", order_id=str(order.id), error=str(exc))

    logger.info(
        "order_placed",
        order_id=str(order.id),
        investor=token.sub,
        side=body.side,
        asset_type=body.asset_type,
        quantity=body.quantity,
        price=body.price_xof,
    )

    return _ok(_order_to_dict(order), "Order placed successfully.")


@router.get("")
async def get_my_orders(
    order_status: Optional[OrderStatus] = Query(None, alias="status"),
    asset_type: Optional[AssetType] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get the authenticated investor's order history."""
    investor_id = uuid.UUID(token.sub)

    # Non-investors see all orders (operators, etc.)
    if token.role == Role.INVESTOR:
        base_filter = Order.investor_id == investor_id
    else:
        base_filter = True  # type: ignore[assignment]

    query = select(Order).where(base_filter)

    if order_status:
        query = query.where(Order.status == order_status)
    if asset_type:
        query = query.where(Order.asset_type == asset_type)

    query = query.order_by(Order.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    orders = result.scalars().all()

    return _ok(
        {
            "items": [_order_to_dict(o) for o in orders],
            "page": page,
            "page_size": page_size,
        },
        f"Retrieved {len(orders)} orders.",
    )


@router.delete("/{order_id}")
async def cancel_order(
    order_id: uuid.UUID,
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Cancel an open order.

    Investors can only cancel their own orders.
    Operators can cancel any order (circuit breaker).
    """
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"status": "error", "message": f"Order {order_id} not found.", "data": None},
        )

    # Authorization check
    if token.role == Role.INVESTOR and str(order.investor_id) != token.sub:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"status": "error", "message": "You can only cancel your own orders.", "data": None},
        )

    if order.status not in (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "status": "error",
                "message": f"Cannot cancel order with status '{order.status}'.",
                "data": None,
            },
        )

    order.status = OrderStatus.CANCELLED
    order.updated_at = datetime.now(timezone.utc)
    await db.flush()

    logger.info("order_cancelled", order_id=str(order_id), by=token.sub)

    return _ok(_order_to_dict(order), "Order cancelled.")


@router.post("/match")
async def match_orders(
    body: MatchOrdersRequest,
    token: TokenPayload = Depends(require_roles(Role.OPERATOR)),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Match a buy order against a sell order and execute DvP settlement.

    Operator-only. Validates:
    - Both orders are OPEN
    - Same asset contract
    - Buy price >= sell price (price crossed)
    - Quantities can be partially filled

    Triggers atomic settlement on the Marketplace contract.
    """
    buy_result = await db.execute(select(Order).where(Order.id == body.buy_order_id))
    buy_order = buy_result.scalar_one_or_none()
    sell_result = await db.execute(select(Order).where(Order.id == body.sell_order_id))
    sell_order = sell_result.scalar_one_or_none()

    if not buy_order:
        raise HTTPException(status_code=404, detail={"status": "error", "message": f"Buy order {body.buy_order_id} not found.", "data": None})
    if not sell_order:
        raise HTTPException(status_code=404, detail={"status": "error", "message": f"Sell order {body.sell_order_id} not found.", "data": None})

    # Validations
    if buy_order.side != OrderSide.BUY:
        raise HTTPException(status_code=400, detail={"status": "error", "message": "First order must be a BUY order.", "data": None})
    if sell_order.side != OrderSide.SELL:
        raise HTTPException(status_code=400, detail={"status": "error", "message": "Second order must be a SELL order.", "data": None})

    if buy_order.asset_contract.lower() != sell_order.asset_contract.lower():
        raise HTTPException(status_code=400, detail={"status": "error", "message": "Orders must be for the same asset contract.", "data": None})

    if buy_order.status not in (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED):
        raise HTTPException(status_code=400, detail={"status": "error", "message": f"Buy order status is '{buy_order.status}', must be OPEN or PARTIALLY_FILLED.", "data": None})

    if sell_order.status not in (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED):
        raise HTTPException(status_code=400, detail={"status": "error", "message": f"Sell order status is '{sell_order.status}', must be OPEN or PARTIALLY_FILLED.", "data": None})

    if buy_order.price_xof < sell_order.price_xof:
        raise HTTPException(
            status_code=400,
            detail={
                "status": "error",
                "message": f"Price not crossed: buy {buy_order.price_xof} XOF < sell {sell_order.price_xof} XOF.",
                "data": None,
            },
        )

    # Determine fill quantity (minimum of remaining quantities)
    fill_qty = min(buy_order.quantity_remaining, sell_order.quantity_remaining)
    settlement_price = sell_order.price_xof  # use sell price for settlement
    settlement_xof = fill_qty * settlement_price

    # Execute on-chain DvP
    tx_hash = None
    null_addr = "0x" + "0" * 40
    if settings.MARKETPLACE_ADDRESS != null_addr:
        try:
            receipt = await blockchain.send_transaction(
                settings.MARKETPLACE_ADDRESS,
                MARKETPLACE_ABI,
                "matchOrders",
                body.buy_order_id.bytes,
                body.sell_order_id.bytes,
            )
            tx_hash = receipt["transactionHash"].hex()
        except Exception as exc:
            logger.error("order_match_onchain_failed", error=str(exc))
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"status": "error", "message": f"On-chain DvP settlement failed: {exc}", "data": None},
            )

    # Update order fill quantities
    now = datetime.now(timezone.utc)
    for order, qty_filled in [(buy_order, fill_qty), (sell_order, fill_qty)]:
        order.quantity_filled += qty_filled
        order.quantity_remaining -= qty_filled
        order.matched_order_id = sell_order.id if order is buy_order else buy_order.id
        if tx_hash:
            order.tx_hash = tx_hash
        if order.quantity_remaining == 0:
            order.status = OrderStatus.FILLED
        else:
            order.status = OrderStatus.PARTIALLY_FILLED
        order.updated_at = now

    await db.flush()

    # Record transaction in audit log
    for investor_id, from_addr, to_addr in [
        (sell_order.investor_id, "seller_wallet", "buyer_wallet"),
    ]:
        tx = Transaction(
            tx_hash=tx_hash or f"offchain-{uuid.uuid4()}",
            asset_type=TransactionAssetType[buy_order.asset_type],
            asset_contract=buy_order.asset_contract,
            from_addr="seller",
            to_addr="buyer",
            amount=fill_qty,
            investor_id=buy_order.investor_id,
            order_id=buy_order.id,
            timestamp=now,
            created_at=now,
        )
        db.add(tx)

    await db.flush()

    logger.info(
        "orders_matched",
        buy_order=str(buy_order.id),
        sell_order=str(sell_order.id),
        fill_qty=fill_qty,
        settlement_xof=settlement_xof,
        tx_hash=tx_hash,
        operator=token.sub,
    )

    return _ok(
        {
            "buy_order": _order_to_dict(buy_order),
            "sell_order": _order_to_dict(sell_order),
            "fill_quantity": fill_qty,
            "settlement_price_xof": settlement_price,
            "settlement_total_xof": settlement_xof,
            "tx_hash": tx_hash,
        },
        f"Orders matched. {fill_qty} tokens settled at {settlement_price:,} XOF each.",
    )
