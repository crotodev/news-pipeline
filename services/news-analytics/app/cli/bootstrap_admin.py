"""Local first-administrator provisioning; only this CLI prints the one-time secret."""
import argparse
import asyncio
import secrets
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.concurrency import run_in_threadpool

from app.auth.audit import record_audit
from app.auth.local import hash_password
from app.config import Settings
from app.db import create_engine
from app.models.access import users


class BootstrapUnavailable(Exception):
    pass


async def bootstrap_admin(session, email: str) -> str:
    email = email.strip().lower()
    if not 3 <= len(email) <= 320 or "@" not in email:
        raise ValueError("A valid administrator email is required")
    # All bootstrap processes serialize in the database, including an empty users table.
    await session.execute(text("SELECT pg_advisory_xact_lock(703209005)"))
    if (await session.execute(select(users.c.id).limit(1))).first():
        raise BootstrapUnavailable("Administrator bootstrap is unavailable")
    secret = secrets.token_urlsafe(32)
    user_id = uuid4().hex
    await session.execute(users.insert().values(id=user_id, subject="local:" + user_id, email=email,
        password_hash=await run_in_threadpool(hash_password, secret), role="admin", disabled=False, bootstrap_pending=True))
    await record_audit(session, actor_id=user_id, action="auth.bootstrap", target="user:" + user_id,
                       request_id="cli:" + uuid4().hex, after={"role": "admin", "bootstrap_pending": True})
    await session.commit()
    return secret


async def _run(email):
    settings = Settings()
    if settings.auth_mode != "local":
        raise BootstrapUnavailable("Local bootstrap requires local authentication")
    engine = create_engine(settings)
    try:
        async with async_sessionmaker(engine)() as session:
            secret = await bootstrap_admin(session, email)
        print(secret)
    finally:
        await engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="Generate the one-time initial admin login secret")
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    try:
        asyncio.run(_run(args.email))
    except (BootstrapUnavailable, ValueError):
        parser.exit(1, "Bootstrap unavailable or invalid configuration.\n")


if __name__ == "__main__":
    main()
