from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../features/message_handling.feature")


@given("the bot is running")
def bot_running(client):
    pass


@when(parsers.parse('a user sends "{message_content}"'))
def send_message(client, message_content):
    payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "123456789",
                "changes": [
                    {
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "1234567890",
                                "phone_number_id": "1234567890",
                            },
                            "contacts": [
                                {
                                    "profile": {"name": "Test User"},
                                    "wa_id": "5215555555555",
                                }
                            ],
                            "messages": [
                                {
                                    "from": "5215555555555",
                                    "id": "wamid.HBgM...",
                                    "timestamp": "1620000000",
                                    "text": {"body": message_content},
                                    "type": "text",
                                }
                            ],
                        },
                        "field": "messages",
                    }
                ],
            }
        ],
    }
    response = client.post("/api/v1/whatsapp/webhook", json=payload)
    # Store response for subsequent steps
    client.last_response = response


@then("the bot should process the message successfully")
def check_process_success(client, mock_whatsapp_service):
    assert client.last_response.status_code == 200
    assert client.last_response.json()["status"] == "success"


@then(parsers.parse('the response status should be "{status}"'))
def check_response_status(client, status):
    assert client.last_response.json()["status"] == status
