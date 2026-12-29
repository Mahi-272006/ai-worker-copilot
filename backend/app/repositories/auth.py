
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Worker


class AuthRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_worker_by_employee_id(self, employee_id: str):
        return self.db.scalar(
            select(Worker).where(
                Worker.employee_id == employee_id
            )
        )
