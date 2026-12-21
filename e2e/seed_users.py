"""Creates the three sign-ins the browser tests use (invented accounts, test database only).

Run from the backend folder, with DATABASE_URL pointing at an empty, migrated database:
    cd backend && python ../e2e/seed_users.py
"""

import os
import sys

sys.path.insert(0, os.getcwd())  # a script's own folder is on the path, not the folder it is run from

from app.db.session import get_session_factory  # noqa: E402
from app.services import auth_service  # noqa: E402

PASSWORD = "e2e-correct-horse-1"  # must match e2e/support.ts

with get_session_factory()() as session:
    for username, role in [("e2e.admin", "admin"), ("e2e.nutritionist", "nutritionist"), ("e2e.viewer", "viewer")]:
        auth_service.create_user(
            session, username=username, display_name=username.split(".")[1].title(), password=PASSWORD, role=role
        )
    session.commit()
print("e2e users created")
