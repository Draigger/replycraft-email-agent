import json

import pytest

from app.agent import SIGN_OFF, draft_reply, find_warnings, tidy
from app.llm import LLMError


class FakeLLM:
    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def chat(self, messages, **_):
        self.seen.append(messages)
        return {"content": self.replies.pop(0)}


def test_flags_commitments_not_in_the_email():
    w = " ".join(find_warnings("It costs ₹5,000, takes 3 weeks and we guarantee it.", "How much?"))
    assert "₹5,000" in w and "3 weeks" in w and "guarantee" in w


def test_allows_facts_the_sender_gave():
    assert find_warnings("Your budget of ₹50,000 and 3 weeks is noted.", "Budget ₹50000, 3 weeks") == []


def test_exactly_one_sign_off():
    out = tidy("Subject: Hello\n\nHi Sam,\n\n**Thanks**.\n\nWarm regards,\nNora")
    assert out == f"Hi Sam,\n\nThanks.\n\n{SIGN_OFF}"


def test_retries_once_when_output_is_unusable():
    good = json.dumps({"intent": "b", "reason": "asks cost", "reply": "Hi Sam,\n\nThanks."})
    out = draft_reply(FakeLLM("nonsense", good), "Sam", "Quote", "Cost?")
    assert out["intent"] == "B" and out["reply"].endswith(SIGN_OFF)


def test_gives_up_with_a_clear_error():
    with pytest.raises(LLMError):
        draft_reply(FakeLLM("x", "{}"), "Sam", "", "Hi")


def test_unknown_intent_is_flagged():
    out = draft_reply(FakeLLM(json.dumps({"intent": "Z", "reply": "Hi"})), "Sam", "", "Hi")
    assert out["warnings"]


@pytest.mark.parametrize("body,intent", [
    ("I want a refund", "E"), ("Please send a quotation", "B"),
    ("Buy backlinks now", "F"), ("Can you help with my bedroom?", "A")])
def test_demo_mode(body, intent):
    out = draft_reply(None, "Asha Rao <asha@example.com>", "", body)
    assert out["intent"] == intent and out["reply"].startswith("Hi Asha,")
