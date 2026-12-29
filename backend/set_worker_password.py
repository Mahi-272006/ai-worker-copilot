from getpass import getpass

from app.db.session import SessionLocal
from app.models import Worker
from app.core.security import hash_password

employee_id = input("Employee ID: ").strip()
password = getpass("Enter new password: ")
confirm_password = getpass("Confirm password: ")

if not password:
    raise ValueError("Password cannot be empty.")

if password != confirm_password:
    raise ValueError("Passwords do not match.")

with SessionLocal.begin() as db:
    worker = db.query(Worker).filter(
        Worker.employee_id == employee_id
    ).first()

    if not worker:
        raise ValueError("Worker not found.")

    worker.hashed_password = hash_password(password)

print("Password successfully set.")