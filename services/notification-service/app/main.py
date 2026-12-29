from common.core import *
import smtplib, ssl
import httpx
from email.message import EmailMessage


@app.post("/internal/notice", dependencies=[I])
async def receive(x: dict, d=D):
    if not await find(d, "notice", x["id"]):
        await add(
            d,
            "notice",
            dict(
                message=x["message"],
                read=False,
                delivery="QUEUED" if x["owner"] else "IN_APP",
                attempts=0,
                **({"mail_provider": "brevo"} if brevo_enabled() and x["owner"] else {}),
            ),
            x["id"],
            x["owner"],
        )
    return {"accepted": True}


@app.get("/notifications")
async def inbox(u=U, d=D):
    return [r.view() for r in reversed(await rows(d, "notice", owner=u["id"]))]


@app.patch("/notifications/{id}")
async def read(id: UUID, u=U, d=D):
    r = await get(d, "notice", id)
    check(r.owner_id == u["id"])
    r.change(read=True)
    return r.view()


@app.get("/announcements")
async def announcements(u=U, d=D):
    return [
        r.view()
        for k in ("announcement", "notice")
        for r in await rows(d, k)
        if not r.owner_id
    ]


class Message(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


@app.post("/announcements")
async def publish(x: Message, u=A, d=D):
    return (await add(d, "announcement", x.model_dump())).view()


@app.post("/templates/{name}")
async def template(name: str, x: Message, u=A, d=D):
    e = await find(d, "template", name) or await add(d, "template", {}, name)
    e.change(**x.model_dump())
    return e.view()


def brevo_enabled():
    return bool(env.get("BREVO_API_KEY") and env.get("SMTP_FROM"))


def send(email, body, id):
    if env.get("BREVO_API_KEY"):
        response = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": env["BREVO_API_KEY"]},
            json={
                "sender": {"name": "GymSlot", "email": env["SMTP_FROM"]},
                "to": [{"email": email}],
                "subject": "GymSlot • SRM University-AP",
                "textContent": body,
            },
            timeout=8,
        )
        response.raise_for_status()
        if not response.json().get("messageId"):
            raise ValueError("Missing delivery acknowledgement")
        return
    msg = EmailMessage()
    msg["From"] = env["SMTP_FROM"]
    msg["To"] = email
    msg["Subject"] = "GymSlot • SRM University-AP"
    msg["Message-ID"] = f"<{id}@gymslot.srmap.edu.in>"
    msg.set_content(body)
    mode = env.get("SMTP_MODE", "starttls")
    if mode not in ("tls", "starttls"):
        raise ValueError("Secure SMTP required")
    context = ssl.create_default_context()
    host, port = env["SMTP_HOST"], int(env.get("SMTP_PORT", "587"))
    connection = (
        smtplib.SMTP_SSL(host, port, timeout=8, context=context)
        if mode == "tls"
        else smtplib.SMTP(host, port, timeout=8)
    )
    with connection as smtp:
        if mode == "starttls":
            smtp.starttls(context=context)
        smtp.login(env["SMTP_USER"], env["SMTP_PASSWORD"])
        smtp.send_message(msg)


@app.post("/internal/tick", dependencies=[I])
async def tick(d=D):
    queue = select(Entry).where(text("kind='notice' and data->>'delivery'='QUEUED'"))
    if env.get("BREVO_API_KEY"):
        if not brevo_enabled():
            return
        # Only send notices queued after this provider was configured.
        queue = queue.where(text("data->>'mail_provider'='brevo'"))
    elif env.get("SMTP_HOST"):
        queue = queue.where(text("data->>'mail_provider' IS NULL"))
    else:
        return
    jobs = await d.scalars(
        queue
        .limit(5)
        .with_for_update(skip_locked=True)
    )
    for job in jobs:
        try:
            a = await call("identity", "internal/user/" + job.owner_id)
            if not a["active"]:
                job.change(delivery="SKIPPED")
                continue
            tmpl = await find(d, "template", "email")
            body = (
                tmpl.data["message"].replace("{message}", job.data["message"])
                if tmpl
                else job.data["message"]
            )
            await asyncio.to_thread(send, a["email"], body, job.id)
            job.change(delivery="SENT")
        except Exception as e:
            n = job.data["attempts"] + 1
            job.change(
                attempts=n,
                delivery="FAILED" if n >= 5 else "QUEUED",
                error=type(e).__name__,
            )
