import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from fastapi import FastAPI
from fastapi.testclient import TestClient

from main import app as _app

scenarios("../../../../features/facebook_webhook.feature")

@pytest.fixture
def app():
    return _app

@pytest.fixture
def api_client(client: TestClient) -> TestClient:
    return client

@given("the facebook webhook validation endpoint")
def facebook_validation_endpoint():
    pass

@given("the facebook webhook endpoint for receiving messages")
def facebook_webhook_endpoint():
    pass

@when(parsers.parse('Facebook sends a GET request with valid verify_token "{token}" and challenge "{challenge}"'))
def request_valid_facebook_webhook(api_client: TestClient, token: str, challenge: str, request):
    # The token passed in the feature file should match what's in TestSettings for a "valid" test
    response = api_client.get(f"/api/v1/facebook/webhook?hub.mode=subscribe&hub.verify_token={token}&hub.challenge={challenge}")
    request.node.response = response

@when(parsers.parse('Facebook sends a GET request with invalid verify_token "{token}" and challenge "{challenge}"'))
def request_invalid_facebook_webhook(api_client: TestClient, token: str, challenge: str, request):
    # The token passed in the feature file should NOT match what's in TestSettings for an "invalid" test
    response = api_client.get(f"/api/v1/facebook/webhook?hub.mode=subscribe&hub.verify_token={token}&hub.challenge={challenge}")
    request.node.response = response

@when(parsers.parse('Facebook sends a valid POST webhook payload with a text message "{text}"'))
def request_post_facebook_webhook(api_client: TestClient, text: str, request):
    payload = {
        "object": "page",
        "entry": [
            {
                "id": "PAGE_ID",
                "time": 1458692752478,
                "messaging": [
                    {
                        "sender": {"id": "USER_ID"},
                        "recipient": {"id": "PAGE_ID"},
                        "timestamp": 1458692752478,
                        "message": {
                            "mid": "mid.1457764197618:41d102a3e1ae206a38",
                            "text": text
                        }
                    }
                ]
            }
        ]
    }
    response = api_client.post("/api/v1/facebook/webhook", json=payload)
    request.node.response = response

@then(parsers.parse("the response status code should be {status_code:d}"))
def response_status_code(request, status_code: int):
    assert request.node.response.status_code == status_code

@then(parsers.parse('the response body should contain the integer challenge "{challenge}"'))
def response_body_challenge(request, challenge: str):
    assert str(request.node.response.text) == challenge

@then(parsers.parse('the response should contain "{expected_text}"'))
def response_body_contains(request, expected_text: str):
    assert expected_text in request.node.response.text
