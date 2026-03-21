from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic_settings import SettingsConfigDict

from app.api import dependencies
from app.core.config import Settings
from app.main import app
from tests.mocks import (
    InMemoryMessageRepository,
    InMemoryUserRepository,
    MockEmbeddingService,
    MockIntentResolver,
    MockWhatsAppService,
)


class TestSettings(Settings):
    """Test settings with known values, no .env file needed."""

    model_config = SettingsConfigDict(env_file=None)

    PROJECT_NAME: str = "Test Bot"
    API_V1_STR: str = "/api/v1"
    WHATSAPP_VERIFY_TOKEN: str = "test_token"
    WHATSAPP_API_TOKEN: str = "test_api_token"
    WHATSAPP_PHONE_NUMBER_ID: str = "123456"
    GEMINI_API_KEY: str = "test_gemini_key"
    DATABASE_URL: str = "sqlite+aiosqlite:///:memory:"
    FACEBOOK_VERIFY_TOKEN: str = "my_secret_token"
    FACEBOOK_APP_SECRET: str = ""
    FACEBOOK_PAGE_ACCESS_TOKEN: str = "test_fb_token"
    FACEBOOK_PAGE_ID: str = "12345678"

    def __init__(self, **values):
        super().__init__(**values)
        # Force these values even if they exist in environment
        self.WHATSAPP_VERIFY_TOKEN = "test_token"
        self.WHATSAPP_API_TOKEN = "test_api_token"
        self.WHATSAPP_PHONE_NUMBER_ID = "123456"
        self.GEMINI_API_KEY = "test_gemini_key"
        self.DATABASE_URL = "sqlite+aiosqlite:///:memory:"
        self.FACEBOOK_VERIFY_TOKEN = "my_secret_token"
        self.FACEBOOK_APP_SECRET = ""
        self.FACEBOOK_PAGE_ACCESS_TOKEN = "test_fb_token"
        self.FACEBOOK_PAGE_ID = "12345678"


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
def mock_embedding_service():
    return MockEmbeddingService()


@pytest.fixture
def client(
    test_settings,
    mock_user_repo,
    mock_message_repo,
    mock_whatsapp_service,
    mock_intent_resolver,
    mock_embedding_service,
):
    from app.api.endpoints.facebook import get_settings as facebook_get_settings
    from app.api.endpoints.whatsapp import get_settings as whatsapp_get_settings
    from app.use_cases.messages import MessageUseCases

    app.dependency_overrides[whatsapp_get_settings] = lambda: test_settings
    app.dependency_overrides[facebook_get_settings] = lambda: test_settings
    app.dependency_overrides[dependencies.get_user_repository] = lambda: mock_user_repo
    app.dependency_overrides[dependencies.get_message_repository] = lambda: mock_message_repo
    app.dependency_overrides[dependencies.get_whatsapp_messaging_service] = lambda: mock_whatsapp_service
    app.dependency_overrides[dependencies.get_facebook_messaging_service] = lambda: mock_whatsapp_service
    app.dependency_overrides[dependencies.get_telegram_messaging_service] = lambda: mock_whatsapp_service
    
    app.dependency_overrides[dependencies.get_whatsapp_intent_resolver] = lambda: mock_intent_resolver
    app.dependency_overrides[dependencies.get_telegram_intent_resolver] = lambda: mock_intent_resolver
    app.dependency_overrides[dependencies.get_facebook_intent_resolver] = lambda: mock_intent_resolver
    app.dependency_overrides[dependencies.get_embedding_service] = lambda: mock_embedding_service
    app.dependency_overrides[dependencies.get_recommendation_repository] = lambda: MagicMock()

    # Mock product and order repos if needed, but for now we need use_cases
    # Since use_cases in the endpoint is a dependency, we MUST override it too
    mock_use_cases = MessageUseCases(
        message_repo=mock_message_repo,
        user_repo=mock_user_repo,
        messaging_service=mock_whatsapp_service,
        intent_resolver=mock_intent_resolver,
        product_repo=MagicMock(),
        order_repo=MagicMock(),
        embedding_service=mock_embedding_service,
        recommendation_repo=MagicMock(),
    )
    app.dependency_overrides[dependencies.get_whatsapp_message_use_cases] = lambda: mock_use_cases
    app.dependency_overrides[dependencies.get_facebook_message_use_cases] = lambda: mock_use_cases
    app.dependency_overrides[dependencies.get_telegram_message_use_cases] = lambda: mock_use_cases

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
