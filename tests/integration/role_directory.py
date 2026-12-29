"""Run with TEST_RUN=isolated against a test PostgreSQL server. No persistent tables."""
import asyncio
import os
from pathlib import Path
import runpy
import secrets

assert os.environ.get("TEST_RUN") == "isolated"
os.environ.update(SERVICE="identity", ORIGIN="http://localhost", JWT_SECRET=secrets.token_hex())
from common.core import Entry, Session, text, uid, now

root = Path(__file__).resolve().parents[2]
identity = runpy.run_path(str(root / "services/identity-service/app/main.py"))
student = runpy.run_path(str(root / "services/student-service/app/main.py"))


async def main():
    async with Session.begin() as db:
        await db.execute(text("""CREATE TEMP TABLE entries (
            id uuid PRIMARY KEY, kind text, key text, seq bigint, owner_id uuid,
            parent uuid, created timestamptz DEFAULT now(), data jsonb
        ) ON COMMIT DROP"""))

        async def lookup(service, path):
            assert (service, path) == ("identity", "internal/nonstudents")
            return await identity["nonstudents"](d=db)

        student["student_scope"].__globals__["call"] = lookup
        accounts = []
        for i, name in enumerate(["Alpha", "Beta"]):
            user = Entry(id=uid(), kind="user", data=dict(role="STUDENT", active=True))
            accounts.append(user)
            db.add(user)
            db.add(Entry(id=uid(), kind="student", owner_id=user.id, seq=i, created=now(),
                         data=dict(name=name, department=name, registration=name,
                                   programme="Test", year=1, active=True)))
        await db.flush()
        directory = student["directory"]
        before = await directory(d=db)
        assert before["total"] == 2
        for role in ("TRAINER", "ADMIN"):
            accounts[0].change(role=role)
            await db.flush()
            page = await directory(active=True, limit=1, d=db)
            assert page["total"] == 1 and page["items"][0]["name"] == "Beta"
            assert (await directory(q="Alpha", d=db))["total"] == 0
            assert (await student["directory_filters"](d=db))["department"] == ["Beta"]
            assert await student["search"](d=db) == page["items"]
        accounts[0].change(role="STUDENT")
        await db.flush()
        assert await directory(d=db) == before
        print("Role filtering, pagination, search and profile restoration passed")


asyncio.run(main())
