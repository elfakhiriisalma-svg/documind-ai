"""Initialize the first admin interactively; never create a default password."""

import getpass

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from backend.app.api.routes.auth import EmailInput
from backend.app.db.session import get_engine
from backend.app.models.document import Document
from backend.app.models.identity import User
from backend.app.services.identity import PASSWORDS, audit


def main():
    with Session(get_engine()) as db:
        if db.bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(803441920260007)"))
        if db.scalar(select(func.count()).select_from(User).where(User.role == "admin")):
            raise SystemExit("An administrator already exists. Use the invitation/reset workflow.")
        email = EmailInput(email=input("Administrator email: ")).email
        name = input("Display name: ").strip()
        password = getpass.getpass("Password (12-128 characters): ")
        confirmation = getpass.getpass("Confirm password: ")
        if (
            not name
            or len(name) > 100
            or password != confirmation
            or not 12 <= len(password) <= 128
        ):
            raise SystemExit(
                "Name/password invalid or confirmation differs. No account was created."
            )
        admin = User(
            email=email,
            name=name,
            password_hash=PASSWORDS.hash(password),
            role="admin",
            active=True,
        )
        db.add(admin)
        db.flush()
        result = db.execute(
            update(Document).where(Document.owner_id.is_(None)).values(owner_id=admin.id)
        )
        audit(db, admin.id, "first_admin_initialized")
        db.commit()
        print(
            f"Administrator created. {result.rowcount} legacy documents assigned; "
            "original processing/reviews retained."
        )


if __name__ == "__main__":
    main()
