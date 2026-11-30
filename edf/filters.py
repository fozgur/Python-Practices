"""Ücretsiz ön eleme kuralları. Her kural saf fonksiyon; ilk takılan kural elenme sebebi olur."""
from __future__ import annotations

import re

_DIGIT = re.compile(r"\d")
_ALPHA = re.compile(r"[a-z]")


def name_reason(sld: str, pf: dict) -> str | None:
    """Ad kuralları. Geçerse None, elenirse sebep kodu döner."""
    sld = sld.lower()
    if len(sld) > pf["max_sld_len"]:
        return "name_too_long"
    if sld.count("-") > pf["max_hyphens"]:
        return "too_many_hyphens"
    if _DIGIT.search(sld) and _ALPHA.search(sld) and len(sld) > pf["max_mixed_alnum_len"]:
        return "mixed_alnum"
    if any(t in sld for t in pf["spam_name_terms"]):
        return "spam_name"
    for t in pf.get("spam_name_weak_terms", []):
        if sld.endswith(t) or re.search(rf"(^|-){t}(-|$)|{t}\d|\d{t}", sld):
            return "spam_name"
    return None


def clean_refs(top_refs: str | None, junk: set[str]) -> list[str]:
    """Semrush top referring domains listesinden domain-listesi/SEO-araç sitelerini çıkarır."""
    if not top_refs:
        return []
    return [d for d in (x.strip().lower() for x in top_refs.split(",")) if d and d not in junk]


def row_reason(row: dict, pf: dict, junk: set[str] | None = None) -> str | None:
    """Tek kayıt için ilk takılan kural (sıra önemli; log'daki sayılar bu sırayla)."""
    if row["tld"] != pf["tld"]:
        return "tld_not_com"
    if pf["drop_adult"] and row.get("is_adult"):
        return "adult"
    r = name_reason(row["sld"], pf)
    if r:
        return r
    age = row.get("domain_age")
    if age is None or age != age:  # None / NaN
        if not pf["allow_unknown_age"]:
            return "unknown_age"
    elif age < pf["min_domain_age"]:
        return "low_age"
    a = row.get("semrush_as")
    if a is None or a != a or a < pf["min_semrush_as"]:
        return "low_authority"
    return None
