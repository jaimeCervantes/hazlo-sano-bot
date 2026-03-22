import pytest
from unittest.mock import AsyncMock, MagicMock
from pytest_bdd import given, parsers, scenarios, then, when

from app.domain.models.intent import IntentResult
from app.domain.models.prompt import Prompt
from app.infrastructure.clients.gemini import GeminiIntentResolver

scenarios("../../../features/dynamic_prompts.feature")

@pytest.fixture
def mock_prompt_repo():
    repo = AsyncMock()
    return repo

@pytest.fixture
def mock_prompt_provider():
    provider = MagicMock()
    return provider

@pytest.fixture
def test_context():
    return {}

@given(parsers.parse('a prompt exists in the database with name "{name}" and instruction "{instruction}"'))
def prompt_exists(mock_prompt_repo, test_context, name, instruction):
    prompt = Prompt(id=1, name=name, system_instruction=instruction)
    mock_prompt_repo.get_by_name.return_value = prompt
    test_context["prompt"] = prompt

@when(parsers.parse('the telegram intent resolver is called with the message "{message}"'))
def resolve_intent(mock_prompt_repo, mock_prompt_provider, test_context, message):
    # This is a unit-level BDD test isolating the components
    from app.infrastructure.clients.prompts.telegram import TelegramPromptProvider
    import asyncio
    
    # We will instantiate the provider with the mocked repo
    provider = TelegramPromptProvider(prompt_repo=mock_prompt_repo)
    
    built_prompt = asyncio.run(provider.build_prompt(message))
    test_context["built_prompt"] = built_prompt

@then(parsers.parse('the system instruction "{instruction}" should be used by the prompt provider'))
def verify_instruction_used(test_context, instruction):
    built_prompt = test_context.get("built_prompt", "")
    assert instruction in built_prompt
