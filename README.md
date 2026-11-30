# Expired Domain Finder (edf) — v0

Süresi dolmuş ya da dolmak üzere olan, gerçek geçmişi olan `.com` domainlerini GoDaddy Auctions envanterinden bulup aday listesi üretir. Satın alma yapmaz. Ayrıntılar `CLAUDE.md`, veri şeması `docs/schema.md`.

## Kurulum
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # AHREFS_API_KEY'i doldur
```

## Kullanım
```bash
python -m edf fetch              # envanteri indir (data/raw/YYYY-MM-DD/) ve DuckDB'ye yükle
python -m edf prefilter          # ücretsiz ön eleme; kural başına elenen sayısı loglanır
python -m edf export-prefilter   # adaylar → data/candidates/prefilter-YYYY-MM-DD.{csv,json}
python -m pytest -q
```

Eşikler `config.yaml` içinde. `artifact/aday-listesi.html`, `candidates.json` dosyasını yanında bekleyen inceleme sayfası.

## Durum
- [x] fetch, şema, ön eleme (ad + Semrush AS + yaş), testler
- [ ] Wayback kontrolü (web.archive.org bulut ortamından erişilemiyor)
- [ ] Ahrefs zenginleştirme, skor, rapor

## Ahrefs istekleri (artifact üzerinden)
Sayfada seçilen domainler `requests` koleksiyonuna `status: pending` olarak yazılır ve yorum olarak Claude'a gönderilir. İşleme:
```bash
python -m edf enrich --file domains.txt          # data/ahrefs/<zaman>.json
python -m edf ahrefs-docs data/ahrefs/<zaman>.json   # → <zaman>.db/*.json + _budget.json
```
Sonra `ahrefs/<domain>` ve `meta/budget` dokümanları artifact veritabanına yazılır, istek `done` yapılır.
