"""Command line for the server: ``python -m app.cli create-admin`` (Phase 10B2b) and
``python -m app.cli seed-suppliers``.

There is no default account. The first administrator is made on purpose with this command, on the
server, and can be made again to get back in if every administrator password is lost.
"""

import argparse
import getpass
import sys
from collections.abc import Sequence

from app.core.errors import AppError
from app.db.session import get_session_factory
from app.services import auth_service, supplier_seed


def create_admin(username: str | None, display_name: str | None) -> int:
    name = username or input("Username: ")
    shown = display_name or input("Display name: ")
    password = getpass.getpass("Password (12 to 128 characters): ")
    if password != getpass.getpass("Repeat the password: "):
        print("The two passwords are not the same; nothing was created.", file=sys.stderr)
        return 1
    with get_session_factory()() as session:
        try:
            user = auth_service.create_user(
                session, username=name, display_name=shown, password=password, role="admin"
            )
            session.commit()
        except AppError as exc:
            session.rollback()
            print(f"Not created: {exc.message}", file=sys.stderr)
            return 1
        print(f"Administrator '{user.username}' created. Sign in and create the other accounts.")
    return 0


def seed_suppliers() -> int:
    with get_session_factory()() as session:
        created, skipped = supplier_seed.seed_suppliers(session)
        session.commit()
    for name in created:
        print(f"Added supplier: {name}")
    for name in skipped:
        print(f"Already there, left as it is: {name}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="create an administrator account")
    admin.add_argument("--username")
    admin.add_argument("--display-name")
    commands.add_parser("seed-suppliers", help="add Ziweto Enterprise and Uwiza Feeding")
    args = parser.parse_args(argv)
    if args.command == "seed-suppliers":
        return seed_suppliers()
    return create_admin(args.username, args.display_name)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
