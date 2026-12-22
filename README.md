# ReplyCraft

An email reply agent that sorts incoming mail and drafts a warm, human reply for you to review. It never sends anything.

![ReplyCraft drafting a reply to a complaint](docs/screenshot.png)

The demo business, Fernwood Interiors, is fictional. Change `prompts/system.md` and the sign-off in `app/agent.py` to make it yours.

## What it does

- Sorts each email into one of six types: service inquiry, quotation, client support, partnership, complaint, unrelated.
- Drafts a reply using the approach that suits that type.
- Warns you when the draft mentions a price, date or promise that was not in the original email.
- Optionally reads unread Gmail and saves replies to your Drafts folder. Mail stays unread, and newsletters and no-reply senders are skipped.

## Run it

Needs Python 3.12 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS or Linux
pip install -r requirements.txt
uvicorn app.main:app --port 8101
```

Open http://127.0.0.1:8101. With no setup it runs in demo mode with canned replies.

## Connect a free AI model

Copy `.env.example` to `.env`, then choose one:

- **Groq (fast, online):** create a free key at https://console.groq.com/keys and set `GROQ_API_KEY`. Free use has request limits. Email text is sent to Groq.
- **Ollama (private, offline):** install [Ollama](https://ollama.com), then run `ollama pull qwen3.5:4b`. Nothing leaves your computer. Slower without a good graphics card.

## Connect Gmail (optional)

1. Turn on 2-step verification in your Google account.
2. Create an app password at https://myaccount.google.com/apppasswords.
3. Set `IMAP_USER` and `IMAP_PASSWORD` in `.env` and restart.

An app password gives full mailbox access, so keep `.env` private. Git ignores it.

## How it works

| File | Job |
|---|---|
| `prompts/system.md` | Personality, email types and writing rules |
| `app/agent.py` | Runs the model, fixes the sign-off, checks for invented commitments |
| `app/mailbox.py` | Reads mail and saves drafts over IMAP |
| `app/llm.py` | Talks to Groq, Ollama or another OpenAI-compatible server |

The warnings catch common patterns, not every possible mistake. Read each draft before you send it.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```
