from edf.spam import is_spam_anchor, spam_anchor_ratio


def test_is_spam_anchor():
    assert is_spam_anchor("best online casino bonus")
    assert is_spam_anchor("slot gacor hari ini")
    assert is_spam_anchor("娱乐城")
    assert is_spam_anchor("บาคาร่า")
    assert is_spam_anchor("x.com Premium SEO Backlinks for Higher Google Rankings")
    assert not is_spam_anchor("The Glass Factory")
    assert not is_spam_anchor("alphabet soup recipes")   # "bet" kelime ortasında
    assert not is_spam_anchor("")


def test_seo_blast_anchor():
    long = "Keywords are where most people start. misorestaurant.com takes local businesses further"
    assert is_spam_anchor(long, "misorestaurant.com")
    assert not is_spam_anchor(long)                       # domain verilmezse kural yok
    assert not is_spam_anchor("Miso Restaurant", "misorestaurant.com")   # kısa marka anchor


def test_spam_anchor_ratio_weighted():
    anchors = [("pickthebrain", 80), ("casino online", 15), ("click here", 5)]
    assert spam_anchor_ratio(anchors) == 0.15
    assert spam_anchor_ratio([]) == 0.0



from edf.ahrefs import build_doc  # noqa: E402

CFG = dict(high_dr=20, low_dr=5, crash_min_peak=300, crash_ratio=0.1)


def test_build_doc_flags():
    dr = {"domain_rating": {"domain_rating": 41.0, "ahrefs_rank": 123456}}
    bl = {"metrics": {"live": 900, "all_time": 10322, "live_refdomains": 120, "all_time_refdomains": 812}}
    rd = {"refdomains": [
        {"domain": "nytimes.com", "domain_rating": 94, "dofollow_links": 2,
         "first_seen": "2012-03-01T00:00:00Z", "last_seen": "2026-10-01T00:00:00Z", "is_spam": False},
        {"domain": "spamfarm.xyz", "domain_rating": 2, "dofollow_links": 40, "is_spam": True}]}
    an = {"anchors": [{"anchor": "pick the brain", "refdomains": 90, "is_spam": True},
                      {"anchor": "situs judi", "refdomains": 10, "is_spam": False}]}
    mh = {"metrics": [{"date": "2026-11-01T00:00:00Z", "org_traffic": 40},
                      {"date": "2025-01-01T00:00:00Z", "org_traffic": 5000}]}
    d = build_doc("pickthebrain.com", dr, bl, rd, an, mh, CFG)
    assert d["dr"] == 41.0 and d["live_refdomains"] == 120 and d["all_time_refdomains"] == 812
    assert d["refs_dr20"] == 1 and d["refs_dr_low"] == 1 and d["refs_spam"] == 1
    assert d["top_refs"][0][3] == "2012-03-01"
    assert d["spam_anchor_ratio"] == 0.1 and d["spam_anchors"] == ["situs judi"]
    assert d["history"][0][0] == "2025-01" and d["traffic_last"] == 40
    assert d["traffic_crash"] is True


def test_build_doc_empty():
    d = build_doc("x.com", {}, {}, {}, {}, {}, CFG)
    assert d["dr"] == 0 and d["top_refs"] == [] and d["traffic_crash"] is False
