import os, runpy, pytest, secrets

os.environ["JWT_SECRET"] = secrets.token_hex(32)
from pathlib import Path
from pydantic import ValidationError

os.environ.update(
    SERVICE="slot", PASSWORD="unused", ORIGIN="http://localhost", INTERNAL="test-only"
)
root = Path(__file__).resolve().parents[1]


def service(name):
    from common import core
    from fastapi import FastAPI

    core.app = FastAPI()
    return runpy.run_path(str(root / "services" / f"{name}-service/app/main.py"))


def test_openapi():
    paths = set()
    for name in "identity student slot allocation attendance complaint report notification".split():
        paths.update(service(name)["app"].openapi()["paths"])
    for path in [
        "/gyms",
        "/allocations",
        "/attendance",
        "/users",
        "/policy",
        "/reports",
        "/notifications",
        "/complaints",
        "/students",
    ]:
        assert path in paths


def test_schedule():
    mod = service("slot")
    validate = mod["validate"]
    gym = dict(opens="06:00", closes="21:00", days=[0, 1])
    validate(gym, dict(start="06:00", end="07:00", days=[1]))
    for start, end, days in [
        ("05:59", "07:00", [0]),
        ("07:00", "06:00", [1]),
        ("20:00", "21:01", [1]),
        ("06:00", "07:00", [2]),
    ]:
        with pytest.raises(mod["HTTPException"]):
            validate(gym, dict(start=start, end=end, days=days))


def test_policy():
    policy = service("attendance")["Policy"]
    assert policy().ABSENT == -10 and policy().EXCUSED == 0
    for x in [dict(days=0), dict(minimum=-1), dict(EXCUSED=-2)]:
        with pytest.raises(ValidationError):
            policy(**x)


def test_domain():
    os.environ["DOMAIN"] = "srmap.edu.in"
    identity = service("identity")
    assert identity["email_of"](" TEST@SRMAP.EDU.IN ") == "test@srmap.edu.in"
    for email in ["test@srmap.edu.in.example.org", "@srmap.edu.in", "x@y@srmap.edu.in"]:
        with pytest.raises(identity["HTTPException"]):
            identity["email_of"](email)


import asyncio
from types import SimpleNamespace

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest


def test_account_deletion(monkeypatch):
    identity = service("identity")
    remove = identity["delete_account"]
    me = dict(id=str(uuid4()), email="admin@example.invalid")
    target = uuid4()
    account = SimpleNamespace(id=str(target), key="user@example.invalid",
        data=dict(email="user@example.invalid", active=True, role="TRAINER"))
    account.change = account.data.update
    db = AsyncMock()
    session = object()
    for name, value in dict(get=account, lock=None, rows=[session]).items():
        monkeypatch.setitem(remove.__globals__, name, AsyncMock(return_value=value))

    async def exercise():
        with pytest.raises(identity["HTTPException"]):
            await remove(me["id"], me, db)
        for results in ([True], [False, True]):
            monkeypatch.setitem(remove.__globals__, "call", AsyncMock(side_effect=results))
            with pytest.raises(identity["HTTPException"]) as exc:
                await remove(target, me, db)
            assert exc.value.status_code == 409 and account.data["active"]
        db.delete.assert_not_called()
        monkeypatch.setitem(remove.__globals__, "call", AsyncMock(return_value=False))
        await remove(target, me, db)
        db.delete.assert_awaited_once_with(session)
        assert account.data["deleted"] and not account.data["active"]
        assert account.data["email"] == account.key
        monkeypatch.setitem(identity["users"].__globals__, "rows", AsyncMock(return_value=[account]))
        assert await identity["users"](d=db) == []
        monkeypatch.setenv("DOMAIN", "example.invalid")
        save = identity["save"]
        monkeypatch.setitem(save.__globals__, "find", AsyncMock(return_value=account))
        await save(identity["Account"](email=account.key, role="TRAINER"), me, db)
        assert account.data["active"] and not account.data["deleted"]

    asyncio.run(exercise())


def test_signup_requires_ap_number():
    details = service("student")["SignupDetails"]
    fields = dict(name="Example", department="CSE", programme="B.Tech", year=1, semester=1)
    assert details(registration="AP23110001234", **fields).registration == "AP23110001234"
    for invalid in ("STUDENT", "23110001234", "AP", "AP1234567890", "AP123456789012",
                    "AP1234567890A", "AP12345 78901", "XX23110001234"):
        with pytest.raises(ValidationError):
            details(registration=invalid, **fields)
