"""Turns an incoming email into a classified, checked draft reply."""
import re
from pathlib import Path

from .llm import LLM, LLMError, parse_json

PROMPT = (Path(__file__).parent.parent / "prompts" / "system.md").read_text(encoding="utf-8")
SIGN_OFF = "Best regards,\nTeam Fernwood Interiors"
INTENTS = {
    "A": "Service inquiry", "B": "Quotation request", "C": "Client support",
    "D": "Partnership", "E": "Complaint or refund", "F": "Unrelated or spam",
}
MAX_BODY = 12_000

_MONEY = re.compile(r"(?:₹|\$|€|£|\brs\.?|\binr\b|\busd\b)\s*\d[\d,.]*|\b\d+(?:\.\d+)?\s*%", re.I)
_TIME = re.compile(
    r"\b\d+\s*(?:-|to|–)?\s*\d*\s*(?:business |working )?(?:hours?|days?|weeks?|months?)\b"
    r"|\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow)\b", re.I)
_PROMISE = re.compile(r"\bguarantee[ds]?\b|\bwe promise\b|\b(?:full|complete) refund\b"
                      r"|\bwill (?:be )?refund(?:ed)?\b", re.I)


def _norm(s: str) -> str:
    return re.sub(r"[\s,]+", "", s.lower()).rstrip(".")


def find_warnings(reply: str, incoming: str) -> list[str]:
    """Flag commitments in the draft that the incoming email never mentioned."""
    source = _norm(incoming)
    out = []
    for label, pattern in (("Price or percentage", _MONEY), ("Date or timeline", _TIME),
                           ("Promise", _PROMISE)):
        for hit in dict.fromkeys(m.group(0).strip() for m in pattern.finditer(reply)):
            if _norm(hit) not in source:
                out.append(f'{label} not in the original email: "{hit}"')
    return out


def tidy(reply: str) -> str:
    """Guarantee plain text and exactly one correct sign-off."""
    reply = re.sub(r"^subject:.*\n+", "", reply.strip(), flags=re.I)
    reply = reply.replace("**", "")
    reply = re.split(r"\n\s*(?:best|kind|warm)?\s*regards\b", reply, flags=re.I)[0].rstrip()
    return f"{reply}\n\n{SIGN_OFF}"


def draft_reply(llm: LLM | None, sender: str, subject: str, body: str) -> dict:
    body = body.strip()[:MAX_BODY]
    incoming = f"From: {sender}\nSubject: {subject}\n\n{body}"
    if llm is None:
        result = _demo(sender, incoming)
    else:
        messages = [{"role": "system", "content": PROMPT},
                    {"role": "user", "content": f"<incoming_email>\n{incoming}\n</incoming_email>"}]
        for _ in range(2):
            result = parse_json(llm.chat(messages, json_mode=True)["content"])
            if isinstance(result.get("reply"), str) and result["reply"].strip():
                break
        else:
            raise LLMError("The model did not return a usable draft. Please try again.")
    intent = str(result.get("intent", "")).strip().upper()[:1]
    reply = tidy(result["reply"])
    warnings = find_warnings(reply, incoming)
    if intent not in INTENTS:
        intent = "A"
        warnings.append("The model was unsure of the intent. Please check it.")
    return {"intent": intent, "intent_label": INTENTS[intent],
            "reason": str(result.get("reason", "")), "reply": reply, "warnings": warnings}


_DEMO = [
    ("E", r"refund|complain|charged|angry|unacceptable|disappoint",
     "We are sorry about this experience, and thank you for telling us. Could you share your invoice or project reference? Our team will look into it and reply with the next step."),
    ("F", r"seo|crypto|lottery|winner|backlink|casino",
     "Thank you for reaching out. This is not something we need at the moment, so we will pass this time."),
    ("D", r"partner|collaborat|supplier|vendor",
     "Thank you for thinking of us. Our team will review your proposal. If you have a catalogue or deck, please share it so we can look at it properly."),
    ("C", r"existing client|my project|not working|broken|issue with",
     "Thank you for letting us know, and we are sorry for the trouble. Could you share a few photos and your project name? Our team will check and guide you from there."),
    ("B", r"quot|proposal|price|cost|estimate",
     "Thank you for your interest in working with us. To prepare a suitable quotation, could you share the room measurements and the style you like? Photos of the space would help too."),
]


def _demo(sender: str, incoming: str) -> dict:
    name = re.sub(r"<.*?>|\S+@\S+", "", sender).strip().split(" ")[0] or "there"
    for intent, pattern, text in _DEMO:
        if re.search(pattern, incoming, re.I):
            break
    else:
        intent, text = "A", ("Thank you for writing to us. We would be glad to help with your space. "
                             "Could you tell us which rooms you have in mind and share a few photos?")
    return {"intent": intent, "reason": "Demo mode: matched by keyword.", "reply": f"Hi {name},\n\n{text}"}
