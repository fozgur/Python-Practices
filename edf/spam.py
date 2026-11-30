"""Spam anchor dedektörü: kumar / ilaç / kripto / yetişkin terimleri ve Asya alfabeleri."""
from __future__ import annotations

import re

SPAM_TERMS = [
    "casino", "bet", "betting", "poker", "slot", "gacor", "togel", "judi", "toto", "bonus",
    "jackpot", "roulette", "baccarat", "viagra", "cialis", "pharmacy", "pills", "loan", "payday",
    "crypto", "bitcoin", "forex", "porn", "xxx", "sex", "escort", "replica", "essay",
    # SEO hizmeti / link satışı spam'i
    "backlink", "seo service", "seo agency", "guest post", "link building", "buy links",
]
_TERM_RE = re.compile(r"(?<![a-z])(" + "|".join(map(re.escape, SPAM_TERMS)) + r")", re.I)
# CJK, Hangul, Thai, Kana: Asya dili anchor'ları bu nişte çoğunlukla kumar/park spam'i
_ASIAN_RE = re.compile(r"[぀-ヿ㐀-䶿一-鿿가-힯฀-๿]")


def is_spam_anchor(anchor: str) -> bool:
    if not anchor:
        return False
    return bool(_TERM_RE.search(anchor) or _ASIAN_RE.search(anchor))


def spam_anchor_ratio(anchors: list[tuple[str, int]]) -> float:
    """anchors: (anchor, referring domain sayısı). Ağırlıklı spam oranı, 0-1."""
    total = sum(max(n, 0) for _, n in anchors)
    if total == 0:
        return 0.0
    return sum(max(n, 0) for a, n in anchors if is_spam_anchor(a)) / total
