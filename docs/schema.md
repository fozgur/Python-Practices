# GoDaddy Auctions envanter şeması

Kaynak: `https://inventory.auctions.godaddy.com/metadata.json` (2026-11-29 dosyasından incelendi).
Dosyalar her gün ~14:40 UTC'de yenileniyor. Dosya URL'si = `base_url + FileName`.

## metadata.json
Dizi; her eleman: `FileName`, `FileSize` (byte), `FileType` (`.zip`), `LastModified` (ISO UTC).
39 dosya var. Aynı içerik JSON/XML/CSV olarak tekrarlanıyor.

## Kullandığımız dosya: `all_expiring_auctions.json.zip`
- ~81 MB zip, açılmış hali ~960 MB tek JSON. ijson ile stream ediliyor.
- Başlık: "All Expired and Closeout Listings". **Expiring (`Bid`) + closeout (`BuyNow`) kayıtlarının tamamı**
  burada. `closeout_listings.json.zip` (478.093 kayıt) bunun tam alt kümesi, ayrıca indirmeye gerek yok.
- 2026-11-29: 1.229.268 kayıt (751.175 Bid, 478.093 BuyNow); 568.155 `.com`.
- Bitiş zamanları snapshot'tan ~10 gün ileriye kadar uzanıyor.

Yapı: `{"meta": {..., "fieldDescription": {...}}, "data": [ {kayıt}, ... ]}`

| JSON alanı | Tip | Açıklama (GoDaddy) | Not |
|---|---|---|---|
| domainName | str | ilan adı | BÜYÜK HARF |
| link | str | ilan sayfası | ItemID URL'de: `...-<itemid>?isc=...` |
| auctionType | str | satış tipi | `Bid` (expiring) / `BuyNow` (closeout) |
| auctionEndTime | str | bitiş zamanı, UTC | ISO 8601 |
| price | str | USD fiyat | `"$1,525"` biçimi |
| numberOfBids | int | teklif sayısı | |
| domainAge | int | yıl | kayıtların ~%18'inde yok (.com'da %6,5) |
| description | str | satıcı açıklaması | bu dosyada hiç dolu değil |
| pageviews | int | aylık park sayfası görüntülenme | .com'da %0,3'ü > 0 |
| valuation | str | GoDaddy değerlemesi, USD | `"$1,133"` |
| monthlyParkingRevenue | str | aylık park geliri, USD | kayıtların ~%57'sinde var |
| isAdult | bool | yetişkin kategorisi | |
| majesticTf / majesticCf | int | Majestic TF/CF | **hepsi 0** |
| majesticBacklinks / majesticReferringDomains | int | Majestic | **hepsi 0** |
| exactMatchTlds | int | Estibot: aynı adın kayıtlı olduğu TLD sayısı | |
| keywordRegistrations | int | Estibot: anahtar kelimeyle kayıtlı domain sayısı | |
| developedTlds | int | Estibot: geliştirilmiş TLD sayısı | |
| semrushAs | int | Semrush Authority Score (0-100) | .com'un %89'u = 2; ≥5 → ~16 bin |
| semrushReferringDomains | int | Semrush ref. domain | şişkin: .com medyanı ~1.900 (domain-listesi siteleri) |
| semrushBacklinks | int | Semrush backlink | |
| semrushIndexedPages | int | Semrush indeksli sayfa | |
| semrushTopReferringDomains | str | ilk 3 ref. domain, virgülle | çoğunlukla seo-revealed.club, best-seo-domains.com vb. |
| semrushSearchVolume | int | SLD'nin aylık arama hacmi | |
| semrushCpc | float | SLD'nin CPC'si, USD | |

## CSV varyantı (`expiring_service_auctions.csv.zip`)
Aynı kayıtlar; kolonlar: `Domain Name, ItemID, Auction Type, Time Left, Price, Bids, Domain Age, Traffic,
ValuationPrice, MonthlyParkingRevenue, Majestic TF, Majestic CF, Majestic Backlinks, Majestic Referring Domains,
Exact Match TLDs, Keyword Registrations, Developed TLDs, Semrush AS, Semrush Referring Domains, Semrush Backlinks,
Semrush Indexed Pages, Semrush Top Referring Domains, Semrush Search Volume, Semrush CPC`.
`Time Left` PST metin (`11/29/2026 08:00 AM (PST)`); `isAdult` ve `link` yok. Bu yüzden JSON tercih edildi.
`tdnam_all_*` dosyaları 999.999 satırda kesiliyor (devamı `*2` dosyasında).

## DuckDB: `inventory` tablosu
`edf/godaddy.py::INVENTORY_DDL`. Alanlar snake_case. Para alanları double'a, bitiş zamanı timestamptz'ye
çevriliyor. `item_id` link'ten çıkarılıyor. Anahtar `(snapshot, domain)`; snapshot = dosyanın LastModified tarihi.
