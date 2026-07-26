"""Unit tests for OrderUseCases.handle_order_intent()

Covers all branches of the order-handling logic:
- No product name in entities
- Product not found in catalogue
- New order creation (no active order)
- Appending to existing order
- Incrementing quantity of an item already in the order
- Total calculation
"""

import uuid
from datetime import datetime
from unittest.mock import AsyncMock

import pytest

from app.domain.models import intent as intent_models
from app.domain.models import order as order_models
from app.domain.models import product as product_models
from app.domain.models import user as user_models
from app.use_cases.orders import OrderUseCases

# ── Fixtures ──────────────────────────────────────────────────────────────────

TEST_USER_ID = str(uuid.uuid4())
TEST_ORDER_ID = uuid.uuid4()
TEST_PRODUCT_ID_1 = uuid.uuid4()
TEST_PRODUCT_ID_2 = uuid.uuid4()


def make_user():
    return user_models.User(id=TEST_USER_ID, external_id="5215550001", name="Test", created_at=datetime.now())


def make_products():
    return [
        product_models.Product(id=TEST_PRODUCT_ID_1, name="Jugo Verde", price=50.0),
        product_models.Product(id=TEST_PRODUCT_ID_2, name="Bowl Detox", price=80.0),
    ]


def make_empty_order(user_id=None):
    return order_models.Order(
        id=TEST_ORDER_ID,
        user_id=user_id or TEST_USER_ID,
        items=[],
        total=0.0,
        status=order_models.OrderStatus.DRAFT,
        created_at=datetime.now(),
    )


def make_intent(product_name=None, quantity=1):
    return intent_models.IntentResult(
        intent="Order food",
        confidence=0.9,
        entities={"product_name": product_name, "quantity": quantity},
        response_text="",
    )


# ── Tests ─────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_no_product_name_in_entities_returns_clarification():
    repo = AsyncMock()
    uc = OrderUseCases(repo)
    intent = make_intent(product_name=None)
    result = await uc.handle_order_intent(make_user(), intent, make_products(), None)
    assert "nombre exacto" in result
    repo.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_product_not_found_in_catalogue():
    repo = AsyncMock()
    uc = OrderUseCases(repo)
    intent = make_intent(product_name="Taco Invisible")
    result = await uc.handle_order_intent(make_user(), intent, make_products(), None)
    assert "Taco Invisible" in result
    assert "Jugo Verde" in result  # shows available products
    repo.create.assert_not_awaited()


@pytest.mark.asyncio
async def test_creates_new_order_when_no_active_order():
    repo = AsyncMock()
    repo.create.return_value = make_empty_order()
    uc = OrderUseCases(repo)
    intent = make_intent(product_name="Jugo Verde", quantity=1)
    result = await uc.handle_order_intent(make_user(), intent, make_products(), active_order=None)
    repo.create.assert_awaited_once()
    repo.update.assert_awaited_once()
    assert "Jugo Verde" in result
    assert "$50.0" in result


@pytest.mark.asyncio
async def test_appends_to_existing_order():
    repo = AsyncMock()
    existing_order = make_empty_order()
    uc = OrderUseCases(repo)
    intent = make_intent(product_name="Bowl Detox", quantity=2)
    await uc.handle_order_intent(make_user(), intent, make_products(), active_order=existing_order)
    repo.create.assert_not_awaited()  # no new order created
    repo.update.assert_awaited_once()
    assert len(existing_order.items) == 1
    assert existing_order.items[0]["quantity"] == 2
    assert existing_order.total == 160.0


@pytest.mark.asyncio
async def test_increments_quantity_for_existing_item():
    repo = AsyncMock()
    existing_order = make_empty_order()
    existing_order.items = [{"product_id": TEST_PRODUCT_ID_1, "name": "Jugo Verde", "price": 50.0, "quantity": 1}]
    existing_order.total = 50.0
    uc = OrderUseCases(repo)
    intent = make_intent(product_name="Jugo Verde", quantity=3)
    await uc.handle_order_intent(make_user(), intent, make_products(), active_order=existing_order)
    assert existing_order.items[0]["quantity"] == 4  # 1 existing + 3 new
    assert existing_order.total == 200.0  # 4 × $50


@pytest.mark.asyncio
async def test_total_calculated_for_multiple_different_items():
    repo = AsyncMock()
    existing_order = make_empty_order()
    existing_order.items = [{"product_id": TEST_PRODUCT_ID_1, "name": "Jugo Verde", "price": 50.0, "quantity": 2}]
    uc = OrderUseCases(repo)
    intent = make_intent(product_name="Bowl Detox", quantity=1)
    await uc.handle_order_intent(make_user(), intent, make_products(), active_order=existing_order)
    # 2×50 + 1×80 = 180
    assert existing_order.total == 180.0
    assert len(existing_order.items) == 2


@pytest.mark.asyncio
async def test_product_name_fuzzy_match_from_entities_string():
    """Fallback: if product_name key is missing but product name appears in entities dict string."""
    repo = AsyncMock()
    repo.create.return_value = make_empty_order()
    uc = OrderUseCases(repo)
    intent = intent_models.IntentResult(
        intent="Order food",
        confidence=0.9,
        entities={"item": "Jugo Verde", "quantity": 1},  # no "product_name" key
        response_text="",
    )
    result = await uc.handle_order_intent(make_user(), intent, make_products(), active_order=None)
    assert "Jugo Verde" in result
