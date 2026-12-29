from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TaskTemplate


class TemplateRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, template_id: UUID):
        return self.db.scalar(
            select(TaskTemplate).where(
                TaskTemplate.id == template_id
            )
        )

    def get_family_version(self, family_id: UUID, version: int):
        return self.db.scalar(
            select(TaskTemplate).where(
                TaskTemplate.family_id == family_id,
                TaskTemplate.version == version,
            )
        )