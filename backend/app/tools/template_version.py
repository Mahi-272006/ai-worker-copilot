from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories.templates import TemplateRepository


def get_template_version(
    db: Session,
    template_id: UUID,
) -> dict | None:

    repository = TemplateRepository(db)
    template = repository.get_by_id(template_id)

    if template is None:
        return None

    return {
        "template_id": template.id,
        "family_id": template.family_id,
        "version": template.version,
        "title": template.title,
        "description": template.description,
    }