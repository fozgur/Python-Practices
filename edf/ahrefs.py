"""Ahrefs API v3 zenginleştirme (docs.ahrefs.com/en/api/reference/site-explorer, 2026-11).

Fiyatlama: satır başı alan maliyeti, istek başına en az 50 birim. Gerçek tüketim yanıt
başlığındaki `x-api-units-cost-total-actual` ile ölçülüp api_usage tablosuna yazılır.
  domain-rating       domain_rating 1, ahrefs_rank 1           → 50 (minimum)
  backlinks-stats     live 1, all_time 1, *_refdomains 5       → 50 (minimum)
  refdomains          satır başı ~5+                           → limit ile ölçeklenir
  anchors             anchor 1, refdomains 5, ...              → limit ile ölçeklenir
  metrics-history     date 1, org_traffic 10 (aylık)           → ay sayısı × 11
  limits-and-usage    ücretsiz
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb

from .net import Http
from .spam import is_spam_anchor, spam_anchor_ratio

log = logging.getLogger(__name__)

BASE = "https://api.ahrefs.com/v3/"

USAGE_DDL = """
create table if not exists api_usage (
    day date, provider varchar, domain varchar, endpoint varchar, units integer, ts timestamptz
)
"""


class AhrefsError(RuntimeError):
    pass


class Ahrefs:
    def __init__(self, cfg: dict, http: Http | None = None):
        self.cfg = cfg["ahrefs"]
        key = os.environ.get("AHREFS_API_KEY", "").strip()
        if not key:
            raise AhrefsError("AHREFS_API_KEY .env'de yok")
        self.http = http or Http.from_cfg(cfg, headers={"Authorization": f"Bearer {key}",
                                                        "Accept": "application/json"})
        self.calls: list[tuple[str, int]] = []   # (endpoint, birim) — son domain için
        self.raw: dict = {}                       # son domainin ham yanıtları (hata ayıklama)

    def _get(self, endpoint: str, params: dict) -> dict:
        r = self.http.get(BASE + endpoint, params={**params, "output": "json"})
        units = int(r.headers.get("x-api-units-cost-total-actual")
                    or r.headers.get("x-api-units-cost-total") or 0)
        self.calls.append((endpoint, units))
        if r.status_code != 200:
            raise AhrefsError(f"{endpoint} HTTP {r.status_code}: {r.text[:300]}")
        body = r.json()
        self.raw[endpoint.split("/")[-1]] = body
        return body

    def limits(self) -> dict:
        r = self.http.get(BASE + "subscription-info/limits-and-usage")
        r.raise_for_status()
        return r.json()["limits_and_usage"]

    def remaining(self) -> int:
        lu = self.limits()
        return int(lu["units_limit_api_key"]) - int(lu["units_usage_api_key"])

    def estimate(self) -> int:
        c = self.cfg
        return (50 + 50 + max(50, c["refdomains_limit"] * c["refdomains_unit_guess"])
                + max(50, c["anchors_limit"] * 8) + max(50, c["history_months"] * 11))

    def enrich(self, domain: str, today: date | None = None) -> dict:
        c = self.cfg
        today = today or date.today()
        d = today.isoformat()
        self.calls, self.raw = [], {}
        dr = self._get("site-explorer/domain-rating", {"target": domain, "date": d})
        bl = self._get("site-explorer/backlinks-stats", {"target": domain, "date": d, "mode": "domain"})
        rd = self._get("site-explorer/refdomains", {
            "target": domain, "mode": "domain", "history": "all_time",
            "select": "domain,domain_rating,dofollow_links,first_seen,last_seen,is_spam",
            "order_by": "domain_rating:desc", "limit": c["refdomains_limit"]})
        an = self._get("site-explorer/anchors", {
            "target": domain, "mode": "domain", "history": "all_time",
            "select": "anchor,refdomains",
            "order_by": "refdomains:desc", "limit": c["anchors_limit"]})
        y, m = today.year, today.month - c["history_months"]
        while m <= 0:
            y, m = y - 1, m + 12
        mh = self._get("site-explorer/metrics-history", {
            "target": domain, "mode": "domain", "date_from": f"{y:04d}-{m:02d}-01",
            "date_to": d, "history_grouping": "monthly", "select": "date,org_traffic"})
        doc = build_doc(domain, dr, bl, rd, an, mh, c)
        doc["units"] = sum(u for _, u in self.calls)
        doc["units_by_endpoint"] = {e.split("/")[-1]: u for e, u in self.calls}
        return doc


def _n(v, cast=int):
    try:
        return cast(v)
    except (TypeError, ValueError):
        return 0


def build_doc(domain: str, dr: dict, bl: dict, rd: dict, an: dict, mh: dict, c: dict) -> dict:
    m = bl.get("metrics") or {}
    refs = rd.get("refdomains") or []
    top_refs = [[r.get("domain", ""), round(_n(r.get("domain_rating"), float), 1),
                 _n(r.get("dofollow_links")), (r.get("first_seen") or "")[:10],
                 (r.get("last_seen") or "")[:10], bool(r.get("is_spam"))] for r in refs]
    # Ahrefs'in anchor is_spam bayrağı marka anchor'larını da işaretliyor; kullanılmıyor.
    anchors = [[(a.get("anchor") or "")[:120], _n(a.get("refdomains")),
                is_spam_anchor(a.get("anchor") or "", domain)] for a in (an.get("anchors") or [])]
    hist = sorted([[(h.get("date") or "")[:7], _n(h.get("org_traffic"))]
                   for h in (mh.get("metrics") or [])], key=lambda x: x[0])
    traffic = [t for _, t in hist]
    peak = max(traffic) if traffic else 0
    last = traffic[-1] if traffic else 0
    drs = [r[1] for r in top_refs]
    spam_ratio = sum(a[1] for a in anchors if a[2]) / (sum(a[1] for a in anchors) or 1)
    return {
        "domain": domain,
        "fetched": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "dr": round(_n((dr.get("domain_rating") or {}).get("domain_rating"), float), 1),
        "ahrefs_rank": (dr.get("domain_rating") or {}).get("ahrefs_rank"),
        "live_refdomains": _n(m.get("live_refdomains")),
        "all_time_refdomains": _n(m.get("all_time_refdomains")),
        "live_backlinks": _n(m.get("live")),
        "all_time_backlinks": _n(m.get("all_time")),
        "top_refs": top_refs,
        "refs_dr20": sum(1 for x in drs if x >= c["high_dr"]),
        "refs_dr_low": sum(1 for x in drs if x < c["low_dr"]),
        "refs_spam": sum(1 for r in top_refs if r[5]),
        "anchors": anchors,
        "spam_anchor_ratio": round(spam_ratio, 3),
        "spam_anchors": [a[0] for a in anchors if a[2]][:5],
        "history": hist,
        "traffic_peak": peak,
        "traffic_last": last,
        "traffic_crash": bool(peak >= c["crash_min_peak"] and last <= peak * c["crash_ratio"]),
    }


def run(cfg: dict, con: duckdb.DuckDBPyConnection, domains: list[str], out: Path) -> dict:
    """Domainleri sırayla çeker. Günlük sınır ya da anahtarın kalan birimi yetmeyince durur."""
    con.execute(USAGE_DDL)
    a = Ahrefs(cfg)
    cap = int(os.environ.get(cfg["ahrefs"]["daily_unit_cap_env"], "0") or 0)
    today = date.today()
    used = con.execute("select coalesce(sum(units), 0) from api_usage where day = ? and "
                       "provider = 'ahrefs'", [today]).fetchone()[0]
    est = a.estimate()
    left = a.remaining()
    log.info("Ahrefs: %d domain, tahmini %d birim/domain; bugün %d harcandı (sınır %s); "
             "anahtarda kalan %d", len(domains), est, used, cap or "yok", left)
    results, errors = {}, {}
    for d in domains:
        d = d.strip().lower()
        if cap and used + est > cap:
            log.warning("günlük sınır %d: %d harcandı, %s ve sonrası atlandı", cap, used, d)
            errors[d] = "daily_cap"
            continue
        if left < est + cfg["ahrefs"]["reserve_units"]:
            log.warning("anahtarda %d birim kaldı (rezerv %d), %s ve sonrası atlandı",
                        left, cfg["ahrefs"]["reserve_units"], d)
            errors[d] = "key_units_low"
            continue
        try:
            results[d] = a.enrich(d, today)
        except Exception as e:
            log.error("%s: %s", d, e)
            errors[d] = str(e)[:300]
        raw_dir = out.parent / "raw"
        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / f"{today}-{d}.json").write_text(json.dumps(a.raw, ensure_ascii=False))
        for ep, u in a.calls:
            con.execute("insert into api_usage values (?, 'ahrefs', ?, ?, ?, now())", [today, d, ep, u])
        spent = sum(u for _, u in a.calls)
        used += spent
        left -= spent
        if d in results:
            r = results[d]
            log.info("%-28s DR %5.1f  RD %6d/%6d  spam anchor %3.0f%%  birim %d %s", d, r["dr"],
                     r["live_refdomains"], r["all_time_refdomains"], 100 * r["spam_anchor_ratio"],
                     spent, r["units_by_endpoint"])
    lu = a.limits()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"results": results, "errors": errors, "units_today": used,
                               "limits": lu}, ensure_ascii=False, indent=1))
    log.info("bitti: %d başarılı, %d hata; bugün %d birim; anahtar %s/%s → %s", len(results),
             len(errors), used, lu["units_usage_api_key"], lu["units_limit_api_key"], out)
    return {"results": results, "errors": errors, "limits": lu}
