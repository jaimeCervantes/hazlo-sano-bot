Feature: Facebook Messenger Webhook

  Context:
  - Problem: Facebook Messenger users currently cannot interact with the HazloSano bot, limiting our audience compared to WhatsApp.
  - Savings: Saves manual handling of Messenger inquiries and saves potential users the frustration of not finding our bot on their preferred platform.
  - Why: Connects to the broader goal of making our health-promoting bot easily accessible across all major messaging channels.

  As a Facebook Meta Platform
  I want to send validation requests and incoming user messages to the webhook
  So that HazloSano bot can process them and verify webhook authenticity

  Scenario: Respond to valid webhook subscription verification
    Given the facebook webhook validation endpoint
    When Facebook sends a GET request with valid verify_token "my_secret_token" and challenge "1158201444"
    Then the response status code should be 200
    And the response body should contain the integer challenge "1158201444"

  Scenario: Reject invalid webhook subscription verification
    Given the facebook webhook validation endpoint
    When Facebook sends a GET request with invalid verify_token "wrong_token" and challenge "1158201444"
    Then the response status code should be 403

  Scenario: Receive incoming message from Facebook user
    Given the facebook webhook endpoint for receiving messages
    When Facebook sends a valid POST webhook payload with a text message "Hello bot"
    Then the response status code should be 200
    And the response should contain "EVENT_RECEIVED"
