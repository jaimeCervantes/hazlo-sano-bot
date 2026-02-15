import pytest
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings

from main import app
from app.api import dependencies
from app.core.config import Settings
from tests.mocks import (
    InMemoryUserRepository,
    InMemoryMessageRepository,
    MockWhatsAppService,
    MockIntentResolver,
)


class TestSettings(Settings):
    """Test settings with known values, no .env file needed."""

    model_config = {"env_file": None}

    PROJECT_NAME: str = "Test Bot"
    API_V1_STR: str = "/api/v1"
    WHATSAPP_VERIFY_TOKEN: str = "test_token"
    WHATSAPP_API_TOKEN: str = "test_api_token"
    WHATSAPP_PHONE_NUMBER_ID: str = "123456"
    GEMINI_API_KEY: str = "test_gemini_key"
    DATABASE_URL: str = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
def test_settings():
    return TestSettings()


@pytest.fixture
def mock_user_repo():
    return InMemoryUserRepository()


@pytest.fixture
def mock_message_repo():
    return InMemoryMessageRepository()


@pytest.fixture
def mock_whatsapp_service():
    return MockWhatsAppService()


@pytest.fixture
def mock_intent_resolver():
    return MockIntentResolver()


@pytest.fixture
def client(test_settings, mock_user_repo, mock_message_repo, mock_whatsapp_service, mock_intent_resolver):
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[dependencies.get_user_repository] = lambda: mock_user_repo
    app.dependency_overrides[dependencies.get_message_repository] = lambda: mock_message_repo
    app.dependency_overrides[dependencies.get_whatsapp_service] = lambda: mock_whatsapp_service
    app.dependency_overrides[dependencies.get_intent_resolver] = lambda: mock_intent_resolver

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
