import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models.prompt import Prompt
from app.domain.ports.repositories import PromptRepository
from app.infrastructure.db.models.prompt import PromptModel

class PostgresPromptRepository(PromptRepository):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_name(self, name: str) -> Prompt | None:
        result = await self.session.execute(select(PromptModel).where(PromptModel.name == name))
        db_prompt = result.scalar_one_or_none()
        if not db_prompt:
            return None
        return Prompt(
            id=db_prompt.id,
            name=db_prompt.name,
            system_instruction=db_prompt.system_instruction,
        )

    async def create(self, prompt: Prompt) -> Prompt:
        db_prompt = PromptModel(
            name=prompt.name,
            system_instruction=prompt.system_instruction,
        )
        self.session.add(db_prompt)
        await self.session.commit()
        await self.session.refresh(db_prompt)
        prompt.id = db_prompt.id
        return prompt
