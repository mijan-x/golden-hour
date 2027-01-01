"""Answers ordinary questions from the bank's own documents and notices."""

from __future__ import annotations

from ..storage.models import Message
from .library import Library
from .llm import Llm, LlmUnavailable, Subject
from .reader import CLAIM_WARNING, banks_of

ANSWER_FORM = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "string"}, "description": "Ids of the documents or notices used"},
        "could_answer": {"type": "boolean"},
    },
    "required": ["answer", "sources", "could_answer"],
    "additionalProperties": False,
}
SYSTEM = f"""You answer customers of a bank in Byte City, in 1 to 4 short sentences.
{CLAIM_WARNING}
- Write in the language that the request names. Banglish means Bangla in Latin letters only, such as "Apnar branch robibar khulbe".
- Something can have a date that is still to come. Then say from when it applies.
- Use only the facts, notices and documents given. A notice from the bank wins over a document.
- If they don't contain the answer, say so and tell the customer to contact their bank's branch or helpline. Never guess.
- Never say anything about another person or an account that isn't in "own accounts".
- Never promise a freeze, a release or money back. Never ask for a PIN, password or code."""

LANGUAGES = {"bn": "Bangla script", "banglish": "Banglish, in Latin letters only", "en": "English"}
FALLBACK = {
    "bn": "আপনার প্রশ্নটি আমরা পেয়েছি। এই মুহূর্তে নিশ্চিত উত্তর দিতে পারছি না। অনুগ্রহ করে আপনার ব্যাংকের হেল্পলাইন বা শাখায় যোগাযোগ করুন।",
    "banglish": "Apnar proshno ta amra peyechi. Ei muhurte nishchit uttor dite parchi na. Doya kore apnar bank er helpline ba branch e jogajog korun.",
    "en": "We have your question, but can't give a certain answer right now. Please contact your bank's helpline or branch.",
}


class Answerer:
    def __init__(self, llm: Llm, library: Library):
        self._llm, self._library = llm, library

    async def answer(self, message: Message, reading: dict, own_accounts: list[dict], notices: list[dict], now: str) -> dict:
        documents = self._library.texts(banks_of(message), reading["useful_documents"])
        parts = [f"Answer in: {LANGUAGES[reading['language']]}", f"City time now: {now}", f"Own accounts: {own_accounts}"]
        parts += [f"<notice id='{n['id']}'>{n['text']}</notice>" for n in notices]
        parts += [f"<document id='{d['id']}' title='{d['title']}' applies_from='{d['effective']}'>\n{d['text'][:14000]}\n</document>" for d in documents]
        parts.append(f"<message>\n{message.text}\n</message>")
        subject = Subject(message.run_id, message.id)
        try:
            return await self._llm.fill_form("answer question", subject, SYSTEM, "\n\n".join(parts), ANSWER_FORM)
        except LlmUnavailable:
            return {"answer": FALLBACK[reading["language"]], "sources": [], "could_answer": False}
