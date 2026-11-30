"""GoDaddy Auctions envanteri: indirme ve DuckDB'ye yükleme. Şema: docs/schema.md"""
from __future__ import annotations

import json
import logging
import re
import zipfile
from datetime import date, datetime
from pathlib import Path

import duckdb
import ijson
import pandas as pd

from .net import Http

log = logging.getLogger(__name__)

INVENTORY_DDL = """
create table if not exists inventory (
    snapshot date, domain varchar, sld varchar, tld varchar, item_id bigint, link varchar,
    auction_type varchar, auction_end timestamptz, price double, bids integer,
    domain_age integer, pageviews integer, valuation double, parking_revenue double,
    is_adult boolean, majestic_tf integer, majestic_cf integer, majestic_backlinks bigint,
    majestic_ref_domains bigint, exact_match_tlds integer, keyword_registrations integer,
    developed_tlds integer, semrush_as integer, semrush_ref_domains bigint,
    semrush_backlinks bigint, semrush_indexed_pages bigint, semrush_top_refs varchar,
    semrush_search_volume bigint, semrush_cpc double,
    primary key (snapshot, domain)
)
"""

# JSON alanı → tablo kolonu
FIELD_MAP = {
    "link": "link", "auctionType": "auction_type", "auctionEndTime": "auction_end",
    "price": "price", "numberOfBids": "bids", "domainAge": "domain_age", "pageviews": "pageviews",
    "valuation": "valuation", "monthlyParkingRevenue": "parking_revenue", "isAdult": "is_adult",
    "majesticTf": "majestic_tf", "majesticCf": "majestic_cf", "majesticBacklinks": "majestic_backlinks",
    "majesticReferringDomains": "majestic_ref_domains", "exactMatchTlds": "exact_match_tlds",
    "keywordRegistrations": "keyword_registrations", "developedTlds": "developed_tlds",
    "semrushAs": "semrush_as", "semrushReferringDomains": "semrush_ref_domains",
    "semrushBacklinks": "semrush_backlinks", "semrushIndexedPages": "semrush_indexed_pages",
    "semrushTopReferringDomains": "semrush_top_refs", "semrushSearchVolume": "semrush_search_volume",
    "semrushCpc": "semrush_cpc",
}
MONEY = {"price", "valuation", "parking_revenue"}
ITEM_RE = re.compile(r"-(\d+)(?:\?|$)")


def money(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(str(v).replace("$", "").replace(",", ""))
    except ValueError:
        return None


def fetch(cfg: dict, http: Http | None = None) -> Path:
    """metadata.json'u ve config'teki dosyaları data/raw/<envanter tarihi>/ altına indirir."""
    http = http or Http.from_cfg(cfg)
    base = cfg["godaddy"]["base_url"]
    meta = http.get(base + "metadata.json")
    meta.raise_for_status()
    entries = {e["FileName"]: e for e in meta.json()}

    wanted = cfg["godaddy"]["files"]
    missing = [f for f in wanted if f not in entries]
    if missing:
        raise RuntimeError(f"metadata.json'da yok: {missing}. Dosya adları değişmiş olabilir.")
    # Klasör tarihi = dosyaların LastModified (UTC) tarihi; aynı envanteri iki kez indirmez.
    snap = max(entries[f]["LastModified"] for f in wanted)[:10]
    out = Path(cfg["paths"]["data_dir"]) / "raw" / snap
    out.mkdir(parents=True, exist_ok=True)
    (out / "metadata.json").write_text(json.dumps(meta.json(), indent=2))

    for name in wanted:
        e, dest = entries[name], out / name
        if dest.exists() and dest.stat().st_size == e["FileSize"]:
            log.info("zaten var: %s", dest)
            continue
        log.info("indiriliyor %s (%.1f MB)", name, e["FileSize"] / 1e6)
        n = http.download(base + name, dest)
        if n != e["FileSize"]:
            raise RuntimeError(f"{name}: {n} byte indi, metadata {e['FileSize']} diyor")
    log.info("envanter %s → %s", snap, out)
    return out


def iter_records(zip_path: Path):
    """ZIP içindeki tek JSON dosyasının data[] dizisini stream eder (dosya ~1 GB açık hali)."""
    with zipfile.ZipFile(zip_path) as z:
        inner = z.infolist()[0]
        with z.open(inner) as fh:
            yield from ijson.items(fh, "data.item", use_float=True)


def normalize(r: dict) -> dict:
    domain = r["domainName"].strip().lower()
    sld, _, tld = domain.partition(".")
    row = {"domain": domain, "sld": sld, "tld": tld}
    for src, dst in FIELD_MAP.items():
        v = r.get(src)
        row[dst] = money(v) if dst in MONEY else v
    m = ITEM_RE.search(r.get("link") or "")
    row["item_id"] = int(m.group(1)) if m else None
    return row


def load(cfg: dict, raw_dir: Path, con: duckdb.DuckDBPyConnection, batch: int = 200_000) -> int:
    """raw_dir'deki JSON zip'lerini inventory tablosuna yükler (o snapshot'ı önce siler)."""
    snap = date.fromisoformat(raw_dir.name)
    con.execute(INVENTORY_DDL)
    con.execute("delete from inventory where snapshot = ?", [snap])
    cols = [c[0] for c in con.execute("describe inventory").fetchall()]
    total, buf, seen = 0, [], set()

    def flush():
        nonlocal buf
        if not buf:
            return
        df = pd.DataFrame(buf)
        df["snapshot"] = snap
        df["auction_end"] = pd.to_datetime(df["auction_end"], utc=True, errors="coerce")
        df = df.reindex(columns=cols)
        con.register("_batch", df)
        con.execute(f"insert into inventory select {', '.join(cols)} from _batch")
        con.unregister("_batch")
        buf = []

    for zp in sorted(raw_dir.glob("*.json.zip")):
        log.info("yükleniyor %s", zp.name)
        for rec in iter_records(zp):
            row = normalize(rec)
            if row["domain"] in seen:      # dosyalar arası mükerrer
                continue
            seen.add(row["domain"])
            buf.append(row)
            total += 1
            if len(buf) >= batch:
                flush()
    flush()
    log.info("inventory[%s]: %d kayıt", snap, total)
    return total


def latest_raw_dir(cfg: dict) -> Path:
    dirs = sorted(p for p in (Path(cfg["paths"]["data_dir"]) / "raw").glob("????-??-??") if p.is_dir())
    if not dirs:
        raise RuntimeError("data/raw boş; önce `python -m edf fetch`")
    return dirs[-1]
