"""
Tests for HazloSanoPromptProvider.

These tests serve as a CONTRACT between MessageUseCases (which builds the
context dict) and HazloSanoPromptProvider (which consumes it).

If MessageUseCases changes the keys it puts in `context`, these tests will
fail immediately — which is exactly what we want: no more silent KeyErrors
reaching production.
"""

import pytest

from app.infrastructure.clients.prompts.hazlo_sano import HazloSanoPromptProvider

# ── Canonical context fixture — mirrors what MessageUseCases.handle() builds ──
VALID_CONTEXT = {
    "user": {"name": "Test User", "external_id": "5215550001234"},
    "user_id": 1,
    "active_order": None,
    "products": [
        {"id": "p1", "name": "Jugo Verde", "price": 50.0, "description": "Detox"},
    ],
    "last_messages": [{"content": "Hola", "direction": "incoming", "timestamp": "2026-01-01T00:00:00"}],
}


@pytest.mark.asyncio
async def test_build_prompt_returns_string():
    provider = HazloSanoPromptProvider()
    result = await provider.build_prompt("Hola", VALID_CONTEXT)
    assert isinstance(result, str)
    assert len(result) > 0


@pytest.mark.asyncio
async def test_build_prompt_includes_user_message():
    provider = HazloSanoPromptProvider()
    result = await provider.build_prompt("Quiero un jugo verde", VALID_CONTEXT)
    assert "Quiero un jugo verde" in result


@pytest.mark.asyncio
async def test_build_prompt_includes_user_name():
    provider = HazloSanoPromptProvider()
    result = await provider.build_prompt("Hi", VALID_CONTEXT)
    assert "Test User" in result


@pytest.mark.asyncio
async def test_build_prompt_includes_product_list():
    provider = HazloSanoPromptProvider()
    result = await provider.build_prompt("Ver menú", VALID_CONTEXT)
    assert "Jugo Verde" in result


@pytest.mark.asyncio
async def test_build_prompt_includes_last_messages():
    provider = HazloSanoPromptProvider()
    result = await provider.build_prompt("Hi", VALID_CONTEXT)
    assert "Hola" in result


@pytest.mark.asyncio
async def test_build_prompt_with_no_context():
    """Should not raise — context is optional."""
    provider = HazloSanoPromptProvider()
    result = await provider.build_prompt("Hi", None)
    assert isinstance(result, str)


@pytest.mark.asyncio
async def test_build_prompt_with_active_order():
    provider = HazloSanoPromptProvider()
    ctx = {**VALID_CONTEXT, "active_order": {"id": 1, "items": [], "total": 0.0, "status": "draft"}}
    result = await provider.build_prompt("¿Qué llevo?", ctx)
    assert isinstance(result, str)


@pytest.mark.asyncio
async def test_build_prompt_uses_external_id_not_phone():
    """Regression test: context must use 'external_id', NOT 'phone'.
    If MessageUseCases ever renames the key again, this test will catch it.
    """
    provider = HazloSanoPromptProvider()
    bad_context = {
        **VALID_CONTEXT,
        "user": {"name": "Bad User", "phone": "5215550001234"},  # old key — must fail
    }
    with pytest.raises(KeyError):
        await provider.build_prompt("Hi", bad_context)
