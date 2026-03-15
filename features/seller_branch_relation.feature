Feature: Seller, Branch and Product Relations
  
  Context:
  - Problem: Sellers currently cannot associate products or services with themselves or physical branches, preventing self-service management and geographical queries.
  - Savings: Reduces operational load by enabling a self-service model and allowing location-based recommendations.
  - Why: This is the foundation for building a seller dashboard, allowing vendors to manage their healthy products and branches autonomously.

  As a Seller
  I want to create my profile, add physical branches, and associate products
  So that users can find my offerings based on my location

  Scenario: Creating a seller with a branch and associating a product
    Given the database is initialized
    When I create a seller named "Healthy Store" with category "food" and phone "1234567890"
    And I add a branch named "Main St Store" to "Healthy Store" located at latitude 19.4326 and longitude -99.1332
    And I add a product named "Organic Apples" to the seller "Healthy Store"
    Then the seller "Healthy Store" should exist in the database
    And the branch "Main St Store" should be linked to the seller "Healthy Store" with the correct coordinates
    And the product "Organic Apples" should be linked to the seller "Healthy Store"
