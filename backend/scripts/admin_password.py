"""Make an ADMIN_USERS entry for the food-table admin page (DECISIONS D7.11).

    python -m scripts.admin_password dietitian
    (or in Docker: docker compose run --rm api python -m scripts.admin_password dietitian)

It asks for the password twice (12+ characters) and prints `name:hash`. Put it in .env as
ADMIN_USERS=name:hash (several people: separate entries with commas) and restart the API.
"""

import getpass
import re
import sys

from app.admin.auth import MIN_PASSWORD, hash_password


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not re.fullmatch(r"[A-Za-z0-9._-]{2,40}", argv[0]):
        print("Usage: python -m scripts.admin_password NAME (letters, digits, . _ -)")
        return 2
    password = getpass.getpass(f"Password for {argv[0]} ({MIN_PASSWORD}+ characters): ")
    if password != getpass.getpass("Same password again: "):
        print("The passwords differ; nothing was made.")
        return 1
    try:
        hashed = hash_password(password)
    except ValueError as exc:
        print(exc)
        return 1
    print(f"\nADMIN_USERS={argv[0]}:{hashed}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
