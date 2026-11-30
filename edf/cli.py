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


def main():
    app()
