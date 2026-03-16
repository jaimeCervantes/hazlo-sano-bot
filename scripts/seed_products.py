"""Script to seed initial products into the database from a CSV file or defaults.

Usage:
    python -m scripts.seed_products                     # Uses the default list
    python -m scripts.seed_products --csv my_menu.csv   # Reads from a CSV file
"""

import asyncio
import logging
import csv
import argparse
import os
import uuid
from typing import List
from app.core.config import get_settings
from app.infrastructure.database import AsyncSessionLocal
from app.infrastructure.db.repositories.product import PostgresProductRepository
from app.infrastructure.clients.embeddings import GeminiEmbeddingService
from app.use_cases.products import ProductUseCases
from app.domain.models.product import Product

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DEFAULT_SELLER_ID = uuid.UUID("05bea858-88d0-4ff3-a531-3d82a7ad6fcc")

INITIAL_PRODUCTS = [
    Product(
        id=uuid.uuid5(uuid.NAMESPACE_DNS, "Pechuga a la naranja"),
        seller_id=DEFAULT_SELLER_ID,
        name="Pechuga de pollo a la naranja en bistec",
        price=105.00,
        description="""Proteína de pollo magra para recuperación muscular y Grasas Buenas
+ Pan de masa madre con crema de cacahuate y fruta
+ Super Bowl de 18 ingredientes (Proteína vegetal, ligero y súper nutritivo. 18 ingredientes para tu microbiota, tu segundo cerebro.

INGREDIENTES:
Nuez, almendras, arándanos, fresa, espinacas, lechuga, aguacate, zanahoria, pepino, jícama, jitomate, cebolla, manzana, uva, queso, ajonjolí negro, arroz integral, frijoles hervidos o refritos.
Y el aderezo de tu preferencia).

Aderezos artesanales/caseros:
- Dorado
- Vinagreta balsámica,
- Ranch
        """,
        category="Alimentación",
        sub_category="Comidas",
        image_url="https://storage.googleapis.com/products_and_services/images/00-2-pechuga-a-la-naranja.jpeg",
        tags=["vegetales", "frutos secos", "fruta", "fresa", "uva", "arroz", "frijol"]
    ),
    Product(
        id=uuid.uuid5(uuid.NAMESPACE_DNS, "Pechuga asada"),
        seller_id=DEFAULT_SELLER_ID,
        name="Pechuga de pollo asada en bistec",
        price=105.00,
        description="""Proteína de pollo magra para recuperación muscular y Grasas Buenas
+ Pan de masa madre con crema de cacahuate y fruta
+ Super Bowl de 18 ingredientes (Proteína vegetal, ligero y súper nutritivo. 18 ingredientes para tu microbiota, tu segundo cerebro.

INGREDIENTES:
Nuez, almendras, arándanos, fresa, espinacas, lechuga, aguacate, zanahoria, pepino, jícama, jitomate, cebolla, manzana, uva, queso, ajonjolí negro, arroz integral, frijoles hervidos o refritos.
Y el aderezo de tu preferencia).

Aderezos artesanales/caseros:
- Dorado
- Vinagreta balsámica,
- Ranch
        """,
        category="Alimentación",
        sub_category="Comidas",
        image_url="https://storage.googleapis.com/products_and_services/images/pechuga-asada.png",
        product_url="https://wa.me/p/25399356093059170/5212781126948",
        tags=["proteína", "Proteína magra", "vegetales", "frutos secos", "fruta", "fresa", "uva", "arroz", "frijol"]
    ),
]

def parse_csv(file_path: str) -> List[Product]:
    products = []
    if not os.path.exists(file_path):
        logger.error(f"CSV file not found: {file_path}")
        return products

    with open(file_path, mode='r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Parse tags (comma separated)
            tags_raw = row.get('tags', '')
            tags = [t.strip() for t in tags_raw.split(',')] if tags_raw else []

            try:
                price = float(row.get('price', 0.0))
            except ValueError:
                logger.warning(f"Invalid price for product {row.get('name', 'unknown')}, defaulting to 0.0")
                price = 0.0

            # Required fields guard
            if not row.get('name'):
                logger.warning(f"Skipping row missing 'name': {row}")
                continue

            # Generate a deterministic UUID from the row name for idempotent seeding
            product_id = uuid.uuid5(uuid.NAMESPACE_DNS, row['name'])

            # Handle seller_id
            seller_id_raw = row.get('seller_id')
            try:
                seller_id = uuid.UUID(seller_id_raw) if seller_id_raw else DEFAULT_SELLER_ID
            except ValueError:
                logger.warning(f"Invalid seller_id {seller_id_raw} for product {row['name']}, using default")
                seller_id = DEFAULT_SELLER_ID

            product = Product(
                id=product_id,
                seller_id=seller_id,
                name=row.get('name'),
                price=price,
                description=row.get('description') or None,
                category=row.get('category') or "general",
                sub_category=row.get('sub_category') or None,
                image_url=row.get('image_url') or None,
                product_url=row.get('product_url') or None,
                tags=tags
            )
            products.append(product)
            
    return products

async def seed_db(csv_file: str = None):
    settings = get_settings()
    
    # Initialize services
    embedding_service = GeminiEmbeddingService(api_key=settings.GEMINI_API_KEY)

    logger.info("Starting product seed process...")
    
    products_to_seed = INITIAL_PRODUCTS
    if csv_file:
        logger.info(f"Loading products from {csv_file}...")
        products_to_seed = parse_csv(csv_file)
        if not products_to_seed:
            logger.error("No valid products found in CSV. Exiting.")
            return

    async with AsyncSessionLocal() as session:
        product_repo = PostgresProductRepository(session)
        product_use_cases = ProductUseCases(product_repo, embedding_service)

        for product_data in products_to_seed:
            try:
                # Check if product already exists
                existing = await product_use_cases.get_product(product_data.id)
                if not existing:
                    logger.info(f"Creating product: {product_data.name}")
                    await product_use_cases.create_product(product_data)
                    logger.info(f"✅ Created: {product_data.name}")
                else:
                    logger.info(f"Updating existing product: {product_data.name}")
                    await product_use_cases.update_product(product_data)
                    logger.info(f"✅ Updated: {product_data.name}")
            except Exception as e:
                logger.error(f"❌ Failed to process product {product_data.name}: {e}")
                await session.rollback()
                continue
        
        await session.commit()
    logger.info("Seed process finished.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed the database with products.")
    parser.add_argument("--csv", type=str, help="Path to a CSV file containing the products.", default=None)
    args = parser.parse_args()

    asyncio.run(seed_db(args.csv))
