import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.infrastructure.db.models.product import Product
from app.infrastructure.db.repositories.product import PostgresProductRepository


@pytest.mark.asyncio
async def test_search_semantic_calls_database_with_correct_ordering():
    # Mock session
    mock_session = AsyncMock()
    mock_result = MagicMock()

    test_product_id = uuid.uuid4()

    # Create a mock DB product
    db_product = Product(
        id=test_product_id,
        name="Test Product",
        price=10.0,
        is_available=True,
        category="general",
        tags=[],
        metadata_info={},
    )
    mock_result.scalars.return_value.all.return_value = [db_product]
    mock_session.execute.return_value = mock_result

    repo = PostgresProductRepository(mock_session)
    query_embedding = [0.1] * 768

    # Act
    results = await repo.search_semantic(query_embedding, pool_size=20, final_limit=5)

    # Assert
    assert len(results) == 1
    assert results[0].name == "Test Product"

    # Verify the SQL construction used CTE (WITH) and random()
    from sqlalchemy.dialects import postgresql

    args, _ = mock_session.execute.call_args
    query = str(args[0].compile(dialect=postgresql.dialect())).lower()

    assert "with candidate_pool as" in query
    assert "random()" in query
    assert "limit" in query


@pytest.mark.asyncio
async def test_search_semantic_with_exclude_ids():
    # Mock session
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_session.execute.return_value = mock_result

    repo = PostgresProductRepository(mock_session)
    query_embedding = [0.1] * 768
    exclude_ids = [uuid.uuid4(), uuid.uuid4()]

    # Act
    await repo.search_semantic(query_embedding, exclude_ids=exclude_ids)

    # Assert
    from sqlalchemy.dialects import postgresql

    args, _ = mock_session.execute.call_args
    query = str(args[0].compile(dialect=postgresql.dialect())).lower()

    # Verify that the query contains the NOT IN filter
    assert "not in" in query
    # Check that it's excluding the IDs (though they are parameters, so we check for them)
    assert "products.id" in query
