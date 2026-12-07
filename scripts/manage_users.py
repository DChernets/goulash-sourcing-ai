"""CLI utility to manage Goulash Sourcing AI users and admin accounts."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.auth import (  # noqa: E402
    generate_password,
    hash_password,
    normalize_username,
    validate_password,
)
from backend.config import Settings  # noqa: E402
from backend.storage.db import Database  # noqa: E402


async def _run(args: argparse.Namespace) -> int:
    cfg = Settings()
    db = Database(cfg.resolved_db_path(), stale_after_days=cfg.stale_after_days)
    await db.init_db()

    if args.command == "list":
        users = await db.list_users()
        for u in users:
            role = "ADMIN" if u["is_admin"] else ("DEMO" if u["is_demo"] else "USER")
            status = "active" if u["is_active"] else "disabled"
            print(
                f"{u['id']} | {u['username']} | {u['display_name']} | "
                f"{role} | {status} | searches={u['searches_count']}"
            )
        return 0

    if args.command == "ensure-admin":
        uname = normalize_username(args.username)
        pwd = validate_password(args.password) if args.password else generate_password()
        user = await db.ensure_admin_user(uname, args.display_name, hash_password(pwd))
        print(f"Admin ready: username={user['username']} id={user['id']}")
        if not args.password:
            print(f"Generated password: {pwd}")
        return 0

    if args.command == "reset-password":
        uname = normalize_username(args.username)
        target = await db.get_user_by_username(uname)
        if not target:
            print(f"ERROR: user {uname} not found", file=sys.stderr)
            return 1
        pwd = validate_password(args.password) if args.password else generate_password()
        await db.set_user_password(target["id"], hash_password(pwd))
        print(f"Password updated for {uname}")
        if not args.password:
            print(f"Generated password: {pwd}")
        return 0

    if args.command == "delete-user":
        uname = normalize_username(args.username)
        target = await db.get_user_by_username(uname)
        if not target:
            print(f"ERROR: user {uname} not found", file=sys.stderr)
            return 1
        await db.delete_user(target["id"])
        print(f"Deleted user {uname} and owned searches")
        return 0

    return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage Goulash user accounts.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List all users and search counts.")

    p_admin = sub.add_parser("ensure-admin", help="Create or update an admin user.")
    p_admin.add_argument("--username", default="admin")
    p_admin.add_argument("--display-name", default="Администратор")
    p_admin.add_argument("--password", default="")

    p_reset = sub.add_parser("reset-password", help="Reset a user password.")
    p_reset.add_argument("--username", required=True)
    p_reset.add_argument("--password", default="")

    p_del = sub.add_parser("delete-user", help="Delete a user and owned searches.")
    p_del.add_argument("--username", required=True)

    args = parser.parse_args()
    raise SystemExit(asyncio.run(_run(args)))


if __name__ == "__main__":
    main()
