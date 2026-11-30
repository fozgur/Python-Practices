"""Ücretsiz ön eleme: inventory snapshot'ı → prefilter tablosu (domain, geçti mi, sebep)."""
from __future__ import annotations

import logging
from collections import Counter
from datetime import date

import duckdb
import pandas as pd

from .filters import clean_refs, row_reason

log = logging.getLogger(__name__)

DDL = """
create table if not exists prefilter (
    snapshot date, domain varchar, passed boolean, reason varchar, clean_refs varchar[],
    primary key (snapshot, domain)
)
"""


def run(cfg: dict, con: duckdb.DuckDBPyConnection, snap: date | None = None) -> pd.DataFrame:
    pf = cfg["prefilter"]
    junk = {d.lower() for d in pf["junk_ref_domains"]}
    con.execute(DDL)
    snap = snap or con.execute("select max(snapshot) from inventory").fetchone()[0]
    cols = "domain, sld, tld, is_adult, domain_age, semrush_as, semrush_top_refs"
    df = con.execute(f"select {cols} from inventory where snapshot = ?", [snap]).df()
    log.info("snapshot %s: %d kayıt", snap, len(df))

    recs = df.to_dict("records")
    reasons = [row_reason(r, pf, junk) for r in recs]
    seen: set[str] = set()
    if pf["skip_seen"]:
        seen = {d for (d,) in con.execute(
            "select distinct domain from prefilter where passed and snapshot < ?", [snap]).fetchall()}
    reasons = ["seen_before" if r is None and rec["domain"] in seen else r
               for r, rec in zip(reasons, recs)]
    out = pd.DataFrame({
        "snapshot": snap, "domain": df["domain"], "passed": [r is None for r in reasons],
        "reason": reasons,
        "clean_refs": [clean_refs(r["semrush_top_refs"], junk) for r in recs],
    })

    con.execute("delete from prefilter where snapshot = ?", [snap])
    con.register("_pf", out)
    con.execute("insert into prefilter select * from _pf")
    con.unregister("_pf")

    counts = Counter(r or "PASSED" for r in reasons)
    log.info("ön eleme sonucu (kural sırasıyla, ilk takılan kural sayılır):")
    for k in ["tld_not_com", "adult", "name_too_long", "too_many_hyphens", "mixed_alnum",
              "spam_name", "unknown_age", "low_age", "low_authority", "seen_before", "PASSED"]:
        if counts.get(k):
            log.info("  %-18s %9d", k, counts[k])
    return out
