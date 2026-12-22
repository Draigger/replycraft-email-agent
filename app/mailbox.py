"""Optional Gmail (or any IMAP) connection. It can read mail and save drafts. It cannot send."""
import email
import html
import imaplib
import os
import re
import time
from contextlib import contextmanager
from email.message import EmailMessage
from email.policy import default
from email.utils import parseaddr


class MailboxError(Exception):
    pass


def is_configured() -> bool:
    return bool(os.getenv("IMAP_USER") and os.getenv("IMAP_PASSWORD"))


@contextmanager
def connect():
    if not is_configured():
        raise MailboxError("No mailbox is connected. Add IMAP_USER and IMAP_PASSWORD to .env.")
    box = None
    try:
        box = imaplib.IMAP4_SSL(os.getenv("IMAP_HOST") or "imap.gmail.com", timeout=30)
        box.login(os.environ["IMAP_USER"], os.environ["IMAP_PASSWORD"].replace(" ", ""))
        yield box
    except imaplib.IMAP4.error as e:
        raise MailboxError("The mail server refused the request. Check the address and app password.") from e
    except OSError as e:
        raise MailboxError("Could not reach the mail server.") from e
    finally:
        if box is not None:
            try:
                box.logout()
            except (imaplib.IMAP4.error, OSError):
                pass


def is_automated(msg) -> bool:
    """Newsletters, bounces and no-reply senders should not get a reply."""
    sender = parseaddr(str(msg.get("From", "")))[1].lower()
    return bool(
        re.search(r"(no-?reply|do-?not-?reply|mailer-daemon|postmaster)", sender)
        or msg.get("List-Unsubscribe") or msg.get("List-Id")
        or str(msg.get("Auto-Submitted", "no")).lower() != "no"
        or str(msg.get("Precedence", "")).lower() in {"bulk", "junk", "list"})


def body_text(msg) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        text = part.get_content()
    except (LookupError, UnicodeError):
        text = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
    if part.get_content_subtype() == "html":
        text = re.sub(r"(?is)<(script|style).*?</\1>", "", text)
        text = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", text)
        text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _fetch(box, uid: str):
    # BODY.PEEK leaves the message marked as unread.
    _, data = box.uid("fetch", uid, "(BODY.PEEK[])")
    raw = next((d[1] for d in data or [] if isinstance(d, tuple)), None)
    if raw is None:
        raise MailboxError("That email is no longer in the inbox.")
    return email.message_from_bytes(raw, policy=default)


def list_unread(limit: int = 10) -> list[dict]:
    with connect() as box:
        box.select("INBOX", readonly=True)
        _, data = box.uid("search", None, "UNSEEN")
        out = []
        for uid in reversed((data[0] or b"").split()[-limit:]):
            msg = _fetch(box, uid.decode())
            out.append({"uid": uid.decode(), "sender": str(msg.get("From", "")),
                        "subject": str(msg.get("Subject", "")), "body": body_text(msg),
                        "automated": is_automated(msg)})
        return out


def build_draft(original, reply: str, from_addr: str) -> EmailMessage:
    draft = EmailMessage()
    draft["From"] = from_addr
    draft["To"] = str(original.get("Reply-To") or original.get("From", ""))
    subject = str(original.get("Subject", ""))
    draft["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    message_id = str(original.get("Message-ID", "")).strip()
    if message_id:
        draft["In-Reply-To"] = message_id
        draft["References"] = f"{original.get('References', '')} {message_id}".strip()
    draft.set_content(reply)
    return draft


def drafts_folder(box) -> str:
    """Find the Drafts folder by its flag, since its name changes with account language."""
    _, folders = box.list()
    for line in folders or []:
        text = line.decode("utf-8", "replace") if isinstance(line, bytes) else str(line)
        if r"\Drafts" in text:
            match = re.search(r'("(?:[^"\\]|\\.)*"|\S+)$', text)
            if match:
                return match.group(1)
    return "Drafts"


def save_draft(uid: str, reply: str) -> None:
    if not uid.isdigit():
        raise MailboxError("Invalid email reference.")
    with connect() as box:
        box.select("INBOX", readonly=True)
        original = _fetch(box, uid)
        draft = build_draft(original, reply, os.environ["IMAP_USER"])
        status, _ = box.append(drafts_folder(box), r"(\Draft)",
                               imaplib.Time2Internaldate(time.time()), draft.as_bytes())
        if status != "OK":
            raise MailboxError("The mail server did not save the draft.")
