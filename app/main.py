from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import agent, mailbox
from .llm import LLMError, from_env

load_dotenv()
app = FastAPI(title="ReplyCraft")
# This app has no login, so it answers only to this computer.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
STATIC = Path(__file__).parent.parent / "static"


class Incoming(BaseModel):
    sender: str = Field("", max_length=300)
    subject: str = Field("", max_length=500)
    body: str = Field(min_length=1, max_length=50_000, pattern=r"\S")


class Draft(BaseModel):
    uid: str
    reply: str = Field(min_length=1, max_length=20_000)


@app.exception_handler(LLMError)
@app.exception_handler(mailbox.MailboxError)
def friendly_error(_: Request, exc: Exception):
    return JSONResponse({"detail": str(exc)}, status_code=502)


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
def status():
    llm = from_env()
    return {"mode": llm.provider if llm else "demo", "model": llm.model if llm else "",
            "mailbox": mailbox.is_configured()}


@app.post("/api/draft")
def draft(mail: Incoming):
    return agent.draft_reply(from_env(), mail.sender, mail.subject, mail.body)


@app.get("/api/inbox")
def inbox():
    return mailbox.list_unread()


@app.post("/api/save-draft")
def save(d: Draft):
    mailbox.save_draft(d.uid, d.reply)
    return {"saved": True}
