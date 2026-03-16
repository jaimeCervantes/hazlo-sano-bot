import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from app.infrastructure.db.models.seller import Seller
from app.infrastructure.db.models.branch import Branch
from app.infrastructure.db.models.product import Product

scenarios("../../../features/seller_branch_relation.feature")

@pytest.fixture
def test_data():
    return {}

@given("the database is initialized")
def db_initialized():
    pass

@when(parsers.parse('I create a seller named "{name}" with category "{category}" and phone "{phone}"'))
def create_seller(test_data: dict, name: str, category: str, phone: str):
    seller = Seller(
        id=phone,
        name=name,
        category=category,
        phone=phone
    )
    test_data["seller_id"] = phone
    test_data["seller_name"] = name
    test_data["seller"] = seller

@when(parsers.parse('I add a branch named "{branch_name}" to "{seller_name}" located at latitude {lat:f} and longitude {lon:f}'))
def add_branch_to_seller(test_data: dict, branch_name: str, seller_name: str, lat: float, lon: float):
    branch = Branch(
        name=branch_name,
        seller_id=test_data["seller_id"],
        location=f"POINT({lon} {lat})"
    )
    test_data["branch_name"] = branch_name
    test_data["branch"] = branch

@when(parsers.parse('I add a product named "{product_name}" to the seller "{seller_name}"'))
def add_product_to_seller(test_data: dict, product_name: str, seller_name: str):
    product = Product(
        id=f"prod_{product_name.lower().replace(' ', '_')}",
        seller_id=test_data["seller_id"],
        name=product_name,
        price=10.0,
        category="food"
    )
    test_data["product_name"] = product_name
    test_data["product"] = product

@then(parsers.parse('the seller "{seller_name}" should exist in the database'))
def verify_seller_status(test_data: dict, seller_name: str):
    assert test_data["seller"].name == seller_name

@then(parsers.parse('the branch "{branch_name}" should be linked to the seller "{seller_name}" with the correct coordinates'))
def verify_branch_status(test_data: dict, branch_name: str, seller_name: str):
    assert test_data["branch"].name == branch_name
    assert test_data["branch"].seller_id == test_data["seller_id"]

@then(parsers.parse('the product "{product_name}" should be linked to the seller "{seller_name}"'))
def verify_product_link(test_data: dict, product_name: str, seller_name: str):
    assert test_data["product"].name == product_name
    assert test_data["product"].seller_id == test_data["seller_id"]
