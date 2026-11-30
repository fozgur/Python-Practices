import pytest

from edf.config import load_config
from edf.filters import clean_refs, name_reason, row_reason

PF = load_config()["prefilter"]


@pytest.mark.parametrize("sld,expected", [
    ("pickthebrain", None),
    ("alphabetsoup", None),          # içinde "bet" var ama spam değil
    ("sussexgardens", None),
    ("pillowfactory", None),
    ("3dprint", None),               # kısa rakam+harf: kalır
    ("a" * 24, None),
    ("a" * 25, "name_too_long"),
    ("a-b-c", None),
    ("a-b-c-d", "too_many_hyphens"),
    ("x7k2p9qz4", "mixed_alnum"),
    ("onlinecasinoguide", "spam_name"),
    ("esportzbet", "spam_name"),
    ("bet365", "spam_name"),
    ("best-slot-games", "spam_name"),
])
def test_name_reason(sld, expected):
    assert name_reason(sld, PF) == expected


def row(**kw):
    base = dict(tld="com", sld="goodname", is_adult=False, domain_age=15, semrush_as=12)
    return {**base, **kw}


def test_row_reason_order():
    assert row_reason(row(), PF) is None
    assert row_reason(row(tld="net"), PF) == "tld_not_com"
    assert row_reason(row(is_adult=True), PF) == "adult"
    assert row_reason(row(domain_age=None), PF) == "unknown_age"
    assert row_reason(row(domain_age=float("nan")), PF) == "unknown_age"
    assert row_reason(row(domain_age=3), PF) == "low_age"
    assert row_reason(row(semrush_as=2), PF) == "low_authority"


def test_clean_refs():
    junk = {"bye.fyi", "seo-revealed.club"}
    assert clean_refs("bye.fyi, nytimes.com, SEO-REVEALED.CLUB", junk) == ["nytimes.com"]
    assert clean_refs("", junk) == []
    assert clean_refs(None, junk) == []
