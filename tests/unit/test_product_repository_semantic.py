import uuid
import pytest
from unittest.mock import MagicMock, AsyncMock
from app.infrastructure.db.repositories.product import PostgresProductRepository
from app.infrastructure.db.models.product import Product
from app.domain.models.product import Product as DomainProduct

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
        metadata_info={}
    )
    mock_result.scalars.return_value.all.return_value = [db_product]
    mock_session.execute.return_value = mock_result
    
    repo = PostgresProductRepository(mock_session)
    query_embedding = [0.1] * 768
    
    # Act
    results = await repo.search_semantic(query_embedding, limit=5)
    
    # Assert
    assert len(results) == 1
    assert results[0].name == "Test Product"
    # Verify the SQL construction used cosine_distance
    args, kwargs = mock_session.execute.call_args
    query = args[0]
    # In SQLAlchemy 2.0, we check the query structure
    assert "<=>" in str(query)
