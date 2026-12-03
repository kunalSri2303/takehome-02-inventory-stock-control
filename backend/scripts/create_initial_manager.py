"""Create the first manager account after database migrations are applied."""

from getpass import getpass
import sys

from sqlalchemy.exc import IntegrityError

from app.auth.security import get_password_hash
from app.core.database import SessionLocal
from app.models.user import User, UserRole


def main() -> int:
    email = input("Manager email: ").strip().lower()
    full_name = input("Manager full name: ").strip()
    password = getpass("Initial password (12+ characters): ")
    confirmation = getpass("Confirm initial password: ")

    if not email or not full_name:
        print("Email and full name are required.", file=sys.stderr)
        return 2
    if password != confirmation or len(password) < 12:
        print("Passwords must match and contain at least 12 characters.", file=sys.stderr)
        return 2
    if len(password.encode("utf-8")) > 72:
        print("Password must be at most 72 UTF-8 bytes.", file=sys.stderr)
        return 2

    db = SessionLocal()
    try:
        if db.query(User).filter(User.role == UserRole.MANAGER).first():
            print("A manager already exists; bootstrap is disabled.", file=sys.stderr)
            return 1
        if db.query(User).filter(User.email == email).first():
            print("That email address is already in use.", file=sys.stderr)
            return 1
        db.add(
            User(
                email=email,
                hashed_password=get_password_hash(password),
                full_name=full_name,
                role=UserRole.MANAGER,
                is_active=True,
            )
        )
        db.commit()
        print(f"Initial manager created: {email}")
        return 0
    except IntegrityError:
        db.rollback()
        print("Unable to create manager; verify the email is unique.", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
