Feature: Message Handling
    As a user
    I want to send messages to the business account
    So that I can get a response

    Scenario: User sends a greeting
        Given the bot is running
        When a user sends "Hola"
        Then the bot should process the message successfully
        And the response status should be "success"

    Scenario: User sends an unknown command
        Given the bot is running
        When a user sends "Unknown command"
        Then the bot should process the message successfully
        And the response status should be "success"
