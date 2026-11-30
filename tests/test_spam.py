from edf.spam import is_spam_anchor, spam_anchor_ratio


def test_is_spam_anchor():
    assert is_spam_anchor("best online casino bonus")
    assert is_spam_anchor("slot gacor hari ini")
    assert is_spam_anchor("娱乐城")
    assert is_spam_anchor("บาคาร่า")
    assert not is_spam_anchor("The Glass Factory")
    assert not is_spam_anchor("alphabet soup recipes")   # "bet" kelime ortasında
    assert not is_spam_anchor("")


def test_spam_anchor_ratio_weighted():
    anchors = [("pickthebrain", 80), ("casino online", 15), ("click here", 5)]
    assert spam_anchor_ratio(anchors) == 0.15
    assert spam_anchor_ratio([]) == 0.0

