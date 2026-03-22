Feature: Load System Prompts Dynamically

  Context:
  - Problem: Hardcoded prompts require code modification and a deployment when text changes.
  - Savings: Operational load and deployment risks.
  - Why: Improves agility to tweak AI responses without downtime.

  As an AI Orchestrator
  I want to load the system prompt from the database
  So that I can use up-to-date instructions without a deployment

  Scenario: Loading an existing prompt by name
    Given a prompt exists in the database with name "telegram" and instruction "Test Telegram Prompt"
    When the telegram intent resolver is called with the message "Hello"
    Then the system instruction "Test Telegram Prompt" should be used by the prompt provider
