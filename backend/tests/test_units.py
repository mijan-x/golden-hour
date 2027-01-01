"""Small checks of the rules, the privacy filter and the plain reader."""

import asyncio
import io
import logging
from datetime import datetime

import pytest

from app.ai.reader import find_amount, read_without_llm
from app.policy.rules import PolicyBook, is_authorised_issuer
from app.fraud.assessment import Assessment
from app.fraud.tracer import Tracer
from app.privacy import HidePhones, hide_phones

ALL = {"TRACE", "ACCOUNT_CHECK", "STATEMENT"}


@pytest.mark.parametrize(("bank", "amount", "evidence", "document", "missing"), [
    ("NEON", 25000, ALL, "NB-M03", ()),
    ("NEON", 25001, ALL, "NB-C14", ()),
    ("NEON", 50000, ALL | {"POLICE_REPORT"}, "NB-M03", ()),
    ("NEON", 50000, {"TRACE"}, "NB-C14", ("STATEMENT",)),
    ("BCB", 100000, ALL, "BC-M04", ()),
    ("BCB", 100001, ALL, "BC-M04", ("APPROVAL",)),
    ("OHB", 900000, ALL, "OH-M05", ()),
    ("SKY", 1000, {"TRACE", "ACCOUNT_CHECK"}, "SK-M01", ("STATEMENT",)),
])
def test_the_right_rule_is_chosen(bank, amount, evidence, document, missing):
    plan = PolicyBook.for_run([]).plan(bank, amount, evidence)
    assert (plan.rule.document, plan.missing) == (document, missing)


def test_doel_splits_large_amounts():
    assert PolicyBook.for_run([]).plan("DOEL", 80000, ALL).amount == 50000


@pytest.mark.parametrize(("time", "channel"), [("23:29", None), ("23:30", "NIGHT"), ("05:59", "NIGHT"), ("06:00", None)])
def test_old_harbour_night_desk(time, channel):
    rule = PolicyBook.for_run([]).freeze_rules("OHB")[0]
    assert rule.channel(datetime.fromisoformat(f"2027-01-01T{time}:00+06:00")) == channel


def test_a_rule_change_belongs_to_one_run():
    new = {"document": "NB-X", "kind": "PERMANENT", "evidence": ["TRACE"]}
    changed = PolicyBook.for_run([{"bank": "NEON", "withdrawn": "NB-C14", "document": "NB-X", "freeze": [new]}])
    assert {r.document for r in changed.freeze_rules("NEON")} == {"NB-M03", "NB-X"}
    assert {r.document for r in PolicyBook.for_run([]).freeze_rules("NEON")} == {"NB-M03", "NB-C14"}


def test_a_made_up_council_has_no_power():
    assert not is_authorised_issuer("Byte City Fraud Control Council")


@pytest.mark.parametrize("phone", ["01712345678", "+8801712345678", "০১৭১২৩৪৫৬৭৮", "01XXX-110234", "01712-345678"])
def test_phone_numbers_are_hidden(phone):
    assert phone not in hide_phones(f"call {phone} now")


def test_ids_and_amounts_are_not_hidden():
    assert hide_phones("TX-7043816 85,000 Tk") == "TX-7043816 85,000 Tk"


@pytest.mark.parametrize(("text", "amount"), [
    ("85 hajar taka", 85000), ("৮৫ হাজার টাকা", 85000), ("1.5 lakh", 150000), ("85,000 Tk TX-7043816", 85000), ("hello", None),
])
def test_amounts_are_read_without_ai(text, amount):
    assert find_amount(text) == amount


def test_theft_is_understood_without_ai():
    assert read_without_llm("amar taka churi hoye geche")["intent"] == "THEFT"


def test_an_amount_that_nobody_wrote_is_dropped():
    from app.ai.reader import _keep_to_the_text
    assert _keep_to_the_text({"amount": 2000}, "duibar taka gese", has_files=False)["amount"] is None
    assert _keep_to_the_text({"amount": 2000}, "dui hajar taka", has_files=False)["amount"] == 2000
    assert _keep_to_the_text({"amount": 2000}, "see the receipt", has_files=True)["amount"] == 2000


def test_errors_in_the_log_hide_phone_numbers():
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    handler.addFilter(HidePhones())
    log = logging.getLogger("privacy-test")
    log.addHandler(handler)
    try:
        raise ValueError("bad message: call 01712345678")
    except ValueError:
        log.exception("Failed for %s", "01812345678")
    assert "ValueError" in out.getvalue() and "01712345678" not in out.getvalue() and "01812345678" not in out.getvalue()


def test_a_trace_says_when_it_could_not_follow_everything():
    class City:
        async def account(self, account):
            return {"view": "FULL", "balance": 0}

        async def account_transfers(self, account):
            if account != "BC-2":
                return []
            return [{"ref": f"TX-{i}", "at": f"2027-01-01T22:{i:02d}:00+06:00", "amount": 5000, "dir": "OUT", "other": f"NB-{i}", "other_bank": "NEON"} for i in range(10, 30)] + [
                {"ref": "TX-1", "at": "2027-01-01T22:00:00+06:00", "amount": 100000, "dir": "IN", "other": "BC-1", "other_bank": "BCB"}]

    def suspicious(node, trace):
        result = Assessment()
        result.add("TEST", 50, "always suspicious")
        return result

    stolen = {"ref": "TX-1", "at": "2027-01-01T22:00:00+06:00", "amount": 100000, "from_account": "BC-1", "to_account": "BC-2", "to_bank": "BCB"}
    trace = asyncio.run(Tracer(City(), suspicious).trace([stolen], {"BC-1"}))
    assert len(trace.nodes) == 14 and sum(trace.not_followed.values()) == 100000 - 13 * 5000
