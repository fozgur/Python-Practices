# Expired Domain Finder — v0 prototip

## Amaç
Süresi dolmuş ya da dolmak üzere olan, **gerçek geçmişi ve kaliteli backlinkleri olan** `.com` domainlerini her gün otomatik bulmak ve kısa bir aday listesi üretmek. Kumar, ilaç, kripto vb. spam nişleri için kullanılmayacak; spam geçmişi olan domainler elenecek.

## Kurallar
- Satın alma ya da teklif verme **yok**. v0 sadece liste ve skor üretir.
- API anahtarları `.env` dosyasında (`AHREFS_API_KEY`); repoya girmez.
- Ahrefs birim bütçesi: günlük üst sınır config'te (`AHREFS_DAILY_UNIT_CAP`). Sınıra yaklaşınca dur, logla.
- ExpiredDomains.net gibi siteleri scrape etme (kullanım şartları). Sadece resmi dosyalar ve API'ler.
- Her ağ isteğinde timeout, retry (exponential backoff) ve makul hız sınırı.

## Stack
Python 3.11+, `httpx`, `pandas`, `duckdb` ya da SQLite (yerel), `python-dotenv`, `typer` (CLI). Sonra BigQuery'ye taşınabilir.

## Pipeline

### 1. İndir — GoDaddy Auctions envanteri
- Kaynak: `https://inventory.auctions.godaddy.com/` (metadata dosyası her gün ~07:00–08:00 PST güncelleniyor; dosyalar ZIP/JSON/XML).
- **İlk iş:** metadata dosyasını oku, hangi dosyaların olduğunu ve şemalarını incele, kolonları `docs/schema.md`'ye yaz. Kolon adlarını tahmin etme.
- Expiring ve closeout listelerini indir, `data/raw/YYYY-MM-DD/` altına koy.

### 2. Ön eleme (ücretsiz)
- Sadece `.com`.
- Ad: rakam+harf karışık uzun dizgiler, 2'den fazla tire, 25+ karakter → ele.
- Dosyada Semrush / backlink sinyali varsa eşik uygula (eşikleri config'e koy, başlangıçta gevşek).
- Hedef: günde birkaç yüz aday.

### 3. Wayback kontrolü (ücretsiz)
- `https://web.archive.org/cdx/search/cdx?url=<domain>&fl=timestamp,statuscode&collapse=timestamp:4`
- İlk kayıt yılı (ABY), toplam kayıt sayısı, son 200'lü kayıt yılı.
- ABY > 2016 ya da hiç kayıt yok → düşük puan.
- Son 3 yıldan 1–2 snapshot'ın `id_` sürümünü çekip başlık ve ilk 500 karakteri kaydet; spam/park sayfası anahtar kelimeleri ara (casino, bet, bonus, viagra, loan, 娱乐, 博彩, "parked", "for sale", "Something amazing will be constructed here").

### 4. Ahrefs zenginleştirme (ücretli, sadece kalan adaylar)
- Ahrefs API v3 dokümanından doğru uç noktaları ve birim maliyetlerini doğrula; aşağıdakiler hedef verilerdir:
  - Domain Rating
  - Backlink ve referans domain istatistikleri (aktif / tüm zamanlar)
  - Referans domainlerin DR dağılımı (ilk N)
  - Anchor dağılımı (ilk N)
  - Organik trafik / anahtar kelime geçmişi
- Önce 20 domainle dene, birim tüketimini logla, sonra ölçekle.

### 5. Skor
Başlangıç formülü (config'ten ayarlanabilir):
- `+` DR, aktif referans domain sayısı (log ölçek), ABY ne kadar eskiyse
- `+` DR 20+ referans domain oranı
- `−` spam anchor oranı (kumar/ilaç/kripto/Asya dilleri) → eşik üstünde **direkt ele**
- `−` referans domainlerin çoğu DR < 5 ise (link çiftliği)
- `−` Wayback'te spam/park içerik
- `−` organik trafik ani sıfırlanma (olası ceza)

### 6. Çıktı
- `data/candidates/YYYY-MM-DD.csv`: domain, skor, DR, ref domain, ABY, spam bayrakları, açık artırma bitiş zamanı, mevcut teklif.
- Günlük özet: en iyi 20 aday (stdout + isteğe bağlı Telegram).

## CLI
```
python -m edf fetch        # envanteri indir
python -m edf prefilter    # ücretsiz eleme + Wayback
python -m edf enrich --limit 20   # Ahrefs
python -m edf score
python -m edf report
python -m edf run --limit 20      # hepsi sırayla
```

## v0 kabul kriterleri
1. `fetch` bugünkü envanteri indiriyor, şema `docs/schema.md`'de.
2. `prefilter` aday sayısını birkaç yüze indiriyor; kaç domainin hangi kuralla elendiği loglanıyor.
3. `enrich --limit 20` 20 domain için Ahrefs verisi çekiyor; harcanan birim loglanıyor.
4. `report` skorlu CSV ve ilk 20 listesi üretiyor.
5. Testler: ad filtresi, spam anchor dedektörü, skor fonksiyonu için birim testleri.

## Sonraki adımlar (v0 sonrası)
- Dynadot / NameJet / DropCatch listeleri
- Konu uyumu: Wayback içeriğinden embedding ile niş sınıflandırma
- BigQuery'ye yazma, günlük cron
- Skorun isabetini ölçmek için birkaç hafta takip
