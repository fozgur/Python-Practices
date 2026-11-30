from __future__ import annotations

import logging
from pathlib import Path

import duckdb
import typer

from . import godaddy, prefilter as pf_mod
from .config import load_config

app = typer.Typer(add_completion=False, help="Expired Domain Finder")


def _setup():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # URL'deki API anahtarı loglanmasın
    cfg = load_config()
    Path(cfg["paths"]["db"]).parent.mkdir(parents=True, exist_ok=True)
    return cfg, duckdb.connect(cfg["paths"]["db"])


@app.command()
def fetch():
    """GoDaddy envanterini indir ve DuckDB'ye yükle."""
    cfg, con = _setup()
    raw = godaddy.fetch(cfg)
    godaddy.load(cfg, raw, con)


@app.command()
def load(raw_dir: str = typer.Option("", help="data/raw/YYYY-MM-DD; boşsa en yenisi")):
    """İndirilmiş envanteri (yeniden) DuckDB'ye yükle."""
    cfg, con = _setup()
    godaddy.load(cfg, Path(raw_dir) if raw_dir else godaddy.latest_raw_dir(cfg), con)


@app.command()
def prefilter():
    """Ücretsiz ön eleme (ad + GoDaddy/Semrush sinyalleri)."""
    cfg, con = _setup()
    pf_mod.run(cfg, con)


@app.command("export-prefilter")
def export_prefilter():
    """Ön eleme adaylarını data/candidates/ altına CSV + JSON olarak yaz."""
    from .export import prefilter_export
    cfg, con = _setup()
    prefilter_export(cfg, con, Path(cfg["paths"]["data_dir"]) / "candidates")


@app.command()
def enrich(domains: list[str] = typer.Argument(None, help="domainler; boşsa --file"),
           file: str = typer.Option("", help="her satırda bir domain"),
           limit: int = typer.Option(20, help="en fazla bu kadar domain"),
           out: str = typer.Option("", help="sonuç JSON; boşsa data/ahrefs/<zaman>.json")):
    """Seçili domainler için Ahrefs verisini çek (DR, ref. domain, anchor, trafik geçmişi)."""
    from datetime import datetime
    from . import ahrefs
    cfg, con = _setup()
    ds = list(domains or [])
    if file:
        ds += [ln.strip() for ln in Path(file).read_text().splitlines() if ln.strip()]
    if not ds:
        raise typer.BadParameter("domain verilmedi")
    o = Path(out) if out else Path(cfg["paths"]["data_dir"]) / "ahrefs" / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    ahrefs.run(cfg, con, ds[:limit], o)


@app.command("ahrefs-docs")
def ahrefs_docs(result: str = typer.Argument(..., help="enrich çıktısı JSON"),
                out_dir: str = typer.Option("", help="boşsa <result>.db/")):
    """enrich sonucunu artifact veritabanına yazılacak doküman dosyalarına böl."""
    import json
    j = json.loads(Path(result).read_text())
    od = Path(out_dir) if out_dir else Path(result).with_suffix(".db")
    od.mkdir(parents=True, exist_ok=True)
    for d, doc in j["results"].items():
        (od / f"{d}.json").write_text(json.dumps(doc, ensure_ascii=False))
    lu = j.get("limits") or {}
    (od / "_budget.json").write_text(json.dumps({
        "key_used": int(lu.get("units_usage_api_key", 0)), "key_limit": int(lu.get("units_limit_api_key", 0)),
        "reset": lu.get("usage_reset_date", ""), "units_today": j.get("units_today", 0)}))
    typer.echo(f"{len(j['results'])} doküman + _budget.json → {od}")


def main():
    app()
