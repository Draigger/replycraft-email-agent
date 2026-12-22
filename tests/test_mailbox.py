from email.message import EmailMessage

import pytest

from app import mailbox


def mail(**headers):
    m = EmailMessage()
    m["From"] = "Sam <sam@example.com>"
    m["Subject"] = "Kitchen"
    m["Message-ID"] = "<1@example.com>"
    for k, v in headers.items():
        m[k.replace("_", "-")] = v
    m.set_content("Hello")
    return m


class FakeBox:
    def __init__(self, raw):
        self.raw, self.appended, self.calls = raw, None, []

    def login(self, *a): pass
    def logout(self): pass
    def select(self, name, readonly=False): self.calls.append(("select", readonly))
    def list(self): return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\Drafts \\HasNoChildren) "/" "[Gmail]/Entw&APw-rfe"']

    def uid(self, cmd, *args):
        self.calls.append((cmd, args))
        return ("OK", [b"7"]) if cmd == "search" else ("OK", [(b"7", self.raw), b")"])

    def append(self, folder, flags, when, raw):
        self.appended = (folder, raw)
        return "OK", []


@pytest.fixture
def box(monkeypatch):
    b = FakeBox(mail(Reply_To="sales@example.com").as_bytes())
    monkeypatch.setenv("IMAP_USER", "me@example.com")
    monkeypatch.setenv("IMAP_PASSWORD", "x")
    monkeypatch.setattr(mailbox.imaplib, "IMAP4_SSL", lambda *a, **k: b)
    return b


def test_reading_leaves_mail_unread(box):
    assert mailbox.list_unread()[0]["body"] == "Hello"
    assert ("select", True) in box.calls
    assert any("PEEK" in str(c) for c in box.calls)


def test_draft_goes_to_localised_folder_and_reply_to(box):
    mailbox.save_draft("7", "Thanks")
    folder, raw = box.appended
    assert folder == '"[Gmail]/Entw&APw-rfe"'
    assert b"To: sales@example.com" in raw and b"In-Reply-To: <1@example.com>" in raw
    assert b"Subject: Re: Kitchen" in raw


def test_rejects_bad_uid():
    with pytest.raises(mailbox.MailboxError):
        mailbox.save_draft("1:*", "x")


def test_spots_automated_mail():
    assert mailbox.is_automated(mail(List_Unsubscribe="<x>"))
    assert mailbox.is_automated(mail(Auto_Submitted="auto-replied"))
    assert not mailbox.is_automated(mail())


def test_html_only_mail_is_readable():
    m = EmailMessage()
    m.set_content("<style>x{}</style><p>Hi &amp; bye</p>", subtype="html")
    assert mailbox.body_text(m) == "Hi & bye"
