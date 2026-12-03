import uuid

from app.domain.models.product import Product
from app.use_cases.messages.search import ProductSearcher


class TextCatalog:
    def __init__(self, products: list[Product]):
        self.products = products

    async def search_by_text(self, query: str, limit: int = 20) -> list[Product]:
        q = query.lower()
        return [p for p in self.products if q in p.name.lower() or q in (p.description or "").lower()][:limit]


def _product(name: str, description: str) -> Product:
    return Product(id=uuid.uuid4(), name=name, price=10.0, description=description, category="Alimentación")


async def test_a_word_in_the_title_outranks_the_same_words_in_the_description() -> None:
    honey = _product("Miel multiflora", "Úntala en pan; la abeja madre cuida la masa de la colmena.")
    bread = _product("Pan de masa madre", "Fermentación lenta.")
    searcher = ProductSearcher(
        product_repo=TextCatalog([honey, bread]), embedding_service=None, recommendation_repo=None
    )

    found = await searcher._search_by_keywords("vi tu publicación sobre pan de masa madre", limit=1, exclude_ids=[])

    assert [p.name for p in found] == ["Pan de masa madre"]


async def test_already_shown_products_are_excluded() -> None:
    bread = _product("Pan de masa madre", "")
    searcher = ProductSearcher(product_repo=TextCatalog([bread]), embedding_service=None, recommendation_repo=None)

    assert await searcher._search_by_keywords("pan", limit=3, exclude_ids=[bread.id]) == []
