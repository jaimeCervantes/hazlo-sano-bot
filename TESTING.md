# Local Testing Guide for WhatsApp Bot

This guide explains how to run local tests and set up your environment for real-world testing with WhatsApp.

## Running Automated Tests

We use `pytest` for unit tests and `pytest-bdd` for behavior-driven development tests.

### 1. Run All Tests

Execute the following command in the `backend/` directory:

```bash
pytest
```

### 2. Run Only Unit Tests

```bash
pytest tests/test_webhook_verify.py
```

### 3. Run Only BDD Tests

```bash
pytest tests/step_defs/test_message_handling.py
```

## Local Development with ngrok

To receive real WhatsApp messages on your local machine, you need to expose your local server to the internet.

### Prerequisites

1.  **ngrok**: Download and install from [ngrok.com](https://ngrok.com/).
2.  **WhatsApp Cloud API**: You should have a Meta App set up.

### Setup Steps

1.  **Start your Backend Server**

    ```bash
    uvicorn main:app --reload
    ```

    Your server will run on `http://localhost:8000`.

2.  **Start ngrok**
    Open a new terminal and run:

    ```bash
    ngrok http 8000
    ```

    Copy the forwarding URL (e.g., `https://abc1-23-45-67-89.ngrok-free.app`).

3.  **Configure Meta Developer Portal**
    - Go to your App Dashboard -> WhatsApp -> Configuration.
    - Click **Edit** near Webhook.
    - **Callback URL**: Paste your ngrok URL + `/webhook` (e.g., `https://abc1-23-45-67-89.ngrok-free.app/webhook`).
    - **Verify Token**: Enter the token from your `.env` file (`WHATSAPP_VERIFY_TOKEN`).
    - Click **Verify and Save**.

4.  **Test It Out**
    - Send a message to the test phone number provided by Meta.
    - Check your local server logs to see the incoming webhook payload.

## Postman Testing

You can also use Postman to simulate webhook events by sending POST requests to `http://localhost:8000/webhook` with the payload structure described in the Meta documentation.
