"""Ön eleme sonucunu inceleme için dışa aktarır (CSV + artifact'in okuduğu JSON)."""
from __future__ import annotations

import json
import logging
from pathlib import Path

import duckdb

log = logging.getLogger(__name__)

COLS = ["domain", "auction_type", "auction_end", "price", "bids", "domain_age",
        "semrush_as", "semrush_ref_domains", "semrush_backlinks", "semrush_indexed_pages",
        "semrush_search_volume", "semrush_cpc", "pageviews", "exact_match_tlds",
        "developed_tlds", "clean_refs", "semrush_top_refs", "link"]

RULE_ORDER = ["tld_not_com", "adult", "name_too_long", "too_many_hyphens", "mixed_alnum",
              "spam_name", "unknown_age", "low_age", "low_authority", "seen_before"]


def prefilter_export(cfg: dict, con: duckdb.DuckDBPyConnection, out_dir: Path) -> Path:
    snap = con.execute("select max(snapshot) from prefilter").fetchone()[0]
    df = con.execute(f"""
        select {', '.join('i.' + c if c != 'clean_refs' else 'p.clean_refs' for c in COLS)}
        from prefilter p join inventory i using (snapshot, domain)
        where p.snapshot = ? and (p.passed or p.reason = 'seen_before')   -- önceki günlerden kalanlar da listede
        order by i.semrush_as desc, i.domain_age desc
    """, [snap]).df()
    total = con.execute("select count(*) from inventory where snapshot = ?", [snap]).fetchone()[0]
    reasons = dict(con.execute(
        "select reason, count(*) from prefilter where snapshot = ? and not passed group by 1",
        [snap]).fetchall())

    out_dir.mkdir(parents=True, exist_ok=True)
    csv = out_dir / f"prefilter-{snap}.csv"
    df.assign(clean_refs=df["clean_refs"].map(lambda x: ", ".join(x))).to_csv(csv, index=False)

    df["auction_end"] = df["auction_end"].dt.strftime("%Y-%m-%dT%H:%MZ")
    df["clean_refs"] = df["clean_refs"].map(list)
    rows = json.loads(df.to_json(orient="values"))
    payload = {
        "snapshot": str(snap), "total": total, "passed": len(df),
        "funnel": [[r, reasons.get(r, 0)] for r in RULE_ORDER if reasons.get(r)],
        "thresholds": {k: cfg["prefilter"][k] for k in
                       ["min_domain_age", "min_semrush_as", "max_sld_len", "max_hyphens"]},
        "cols": COLS, "rows": rows,
    }
    js = out_dir / f"prefilter-{snap}.json"
    js.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    log.info("yazıldı: %s, %s (%d aday)", csv, js, len(df))
    return js
