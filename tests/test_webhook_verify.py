def test_webhook_verify_success(client):
    """Test successful webhook verification."""
    response = client.get(
        "/api/v1/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "test_token",
            "hub.challenge": "12345",
        },
    )
    assert response.status_code == 200
    assert response.text == "12345"


def test_webhook_verify_failure_token(client):
    """Test webhook verification failure with wrong token."""
    response = client.get(
        "/api/v1/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong_token",
            "hub.challenge": "12345",
        },
    )
    assert response.status_code == 403


def test_webhook_verify_failure_mode(client):
    """Test webhook verification failure with wrong mode."""
    response = client.get(
        "/api/v1/whatsapp/webhook",
        params={
            "hub.mode": "wrong_mode",
            "hub.verify_token": "test_token",
            "hub.challenge": "12345",
        },
    )
    assert response.status_code == 403
