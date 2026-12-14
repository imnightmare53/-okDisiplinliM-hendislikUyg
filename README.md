# Talaş Akustik Simülasyon Aracı

MHN 4001, Grup 2. Atık talaş levhanın reçetesinden dik gelişli ses yutma eğrisini tahmin eden araç.
Hesap zinciri: Gözeneklilik → Kozeny-Carman (σ) → Miki → montaj (rijit duvar / hava boşluğu).

> Not: Sonuçlar dik gelişli α'dır, **NRC olarak adlandırılmaz**.

## Basitçe: bu proje ne yapıyor?

1. **Ürün:** Mobilya atölyelerinden çıkan atık talaş, formaldehitsiz bir tutkalla (sitrik asit; olmazsa PVA) sıcak preste 30×30×2 cm'lik levhaya dönüştürülüyor. Amaç, odadaki yankıyı azaltan bir duvar paneli.
2. **Soru:** Bu levha sesi ne kadar yutar? Ölçüt α'dır: 0 = ses tamamen yansır, 1 = ses tamamen yutulur. Hedef, 500–2000 Hz arasında (konuşma sesleri) ortalama α ≥ 0,50.
3. **Sorun:** Her reçeteyi deneyerek bulmak çok levha, malzeme ve zaman ister.
4. **Çözüm, yani bu yazılım:** Reçeteyi (tutkal oranı, yoğunluk, kalınlık, tane boyu, duvardan boşluk) girersiniz. Program üretimden **önce** α eğrisini tahmin eder ve tartım listesini (kaç gram talaş, kaç gram çözelti) çıkarır.
5. **Nasıl tahmin ediyor?** Dört adımda:
   - Levhanın ne kadarı hava? Bu gözenekliliktir.
   - Hava levhadan ne kadar zor geçiyor? Bu akış direncidir (σ).
   - Ses bu gözeneklerde sürtünerek ne kadar enerji kaybediyor? Bunu Miki veya JCA modeli hesaplar.
   - Panel duvara yapışık mı, arkasında boşluk mu var? Montaj bu hesaba eklenir.
6. **Dürüstlük kontrolü:**
   - Tahminler ölçümden önce kilitlenir (kör tahmin).
   - Sonra levhalar empedans tüpünde ölçülür.
   - R1 ve R2 levhalarıyla modeldeki tek ayar katsayısı K düzeltilir.
   - Hiç ayarda kullanılmayan RD levhasıyla modelin gerçekten tutup tutmadığı sınanır.

## Üretim olmadan: literatür tabanlı iş akışı

Panel üretilmediği için model, yayımlanmış ölçümlerle ayarlanır ve sınanır. Tek komut:

```
python -m talas_akustik.literatur
```

Bu komut sırasıyla şunları yapar:
- katalog kontrolü ve kod testi
- M0–M4 modellerinin kalibrasyonu
- iki iç sınama ve dış sınama
- önceden yazılmış kurala göre model seçimi
- iki katmanlı Monte Carlo
- maliyet hesabı ve 108 senaryoluk tahmin tablosu

Katalog nasıl doldurulur, roller ve kurallar nelerdir: `docs/literatur_is_akisi.md`.

## Doğruluk ekleri (bu sürüm)

| Ek | Ne kazandırır | Dosya |
|---|---|---|
| Sıcaklığa bağlı hava (ρ₀, c₀, η) | Ölçüm günündeki sıcaklıkla hesap; ölçüm–tahmin farkından gereksiz sapma kalkar | `akustik/hava.py` |
| JCA modeli (Miki'ye alternatif) | Tanecikli yapı için fizik tabanlı, frekans sınırı yok; model, kalibrasyon hatasına göre seçilir | `akustik/jca.py` |
| Ölçülmüş σ ve açık gözeneklilik girişi | Laboratuvarda ölçülürse en zayıf halka (Kozeny-Carman) atlanır | `akustik/tahmin.py` |
| “Akustik şeffaflık” uyarısı | K = 180 ile çıkan, gerçekçi olmayan çok düşük σ sonuçlarına karşı uyarır | `akustik/tahmin.py` |
| Ters yöntemle etkin σ ve yoğunluk eğilimi kontrolü | Modelin yoğunluk etkisini doğru tahmin edip etmediğini RD ile sınar | `kalibrasyon/ters_sigma.py` |
| Belirsizlik bandı (Monte Carlo) | Üretim toleranslarının α'yı ne kadar oynattığı ve hedefi tutma oranı grafikte görünür | `akustik/belirsizlik.py` |
| JCA kör tahmini | Ölçümden önce iki model de kilitlenir; adil karşılaştırma yapılır | `arayuz/web.py` |
| Araştırma notu hesap örneği testi | Miki + transfer matrisi, nottaki üç senaryoyla ±0,003 içinde eşleşir | `tests/test_dogruluk.py` |

Ayrıntılar ve sınırlılıklar için `docs/varsayimlar.md` dosyasına bakın.

## Şekil 1 (sistem mimarisi) ↔ dosya eşlemesi

| Mimarideki blok | Dosya(lar) |
|---|---|
| **Kullanıcı girdileri** (bağlayıcı türü/oranı, hedef yoğunluk, kalınlık, tane boyutu, hava boşluğu D, talaş nemi, çözelti oranı) | `girdiler/recete.py` (Recete veri yapısı), `girdiler/dogrulayici.py` (geçersiz değerleri reddeder), `girdiler/birimler.py` (mm↔m, %↔oran, g/cm³↔kg/m³) |
| Sabitler (η, ρ₀, c₀, ρ_t = 1500 kg/m³, başlangıç K = 180, değerlendirme bantları 250–2000 Hz) | `sabitler.py`, `veri/baglayicilar.json` (sertleşmiş bağlayıcı yoğunlukları: sitrik asit, PVA) |
| **Simülasyon aracı → Akustik tahmin** (başlangıç ya da ayarlı K) | `akustik/gozeneklilik.py` → `akustik/akis_direnci.py` → `akustik/miki.py` → `akustik/montaj.py`; zinciri `akustik/tahmin.py` birleştirir |
| **Simülasyon aracı → Tartım hesabı** (kütle, nem, çözelti) | `tartim/tartim_hesabi.py` |
| **Simülasyon aracı → Kalibrasyon ve doğrulama** (K: R1, R2 · doğrulama: RD) | `kalibrasyon/` klasörü (aşağıda) |
| **Ses yutma grafiği** (hedef karşılandı mı?) | `ciktilar/grafik.py`, `ciktilar/hedef_kontrolu.py` (500–2000 Hz ort. α ≥ 0,50) |
| **Tartım listesi** (talaş ve çözelti, g) | `ciktilar/tartim_listesi.py` |
| Ekip kararı → Levha üretimi → Ölçüm | Yazılım dışı (laboratuvar). Ölçüm sonuçları `veri/olcumler/` klasörüne CSV olarak girer |
| **Kayıtlı tahminler** (kör tahmin, üretimden önce) | `kayit/tahmin_kaydi.py` → `veri/tahminler/` (zaman damgalı, sonradan değiştirilemez) |
| **Veri kaydı** (ölçümler ve tahminler) | `kayit/olcum_kaydi.py` (Koşul 1/2, tekrarlar, ort. ± std), `kayit/tahmin_kaydi.py` |
| **Kalibrasyon** (R1 ve R2 ile K ayarı) | `kalibrasyon/k_ayari.py` (Koşul 1, R1–R2 eşit ağırlık, kare hata min., K aralık ucu kontrolü) |
| **Doğrulama** (RD, ayarlı K ile tahmin) | `kalibrasyon/dogrulama.py` (RD kör tahmin vs. ayarlı K), `kalibrasyon/hata_metrikleri.py` (OMF; <0,10 iyi, <0,20 kabul edilebilir) |
| **Raporlama** (tahmin hatası ve hedef kontrolü) | `ciktilar/rapor.py` → `veri/sonuclar/` |
| Arayüz (öncelik 7, çekirdek doğrulandıktan sonra) | `arayuz/cli.py` |

## Veri klasörleri

- `veri/tahminler/` – kör tahmin kayıtları (R1, R2, RD; başlangıç K ile)
- `veri/olcumler/` – empedans tüpü ölçümleri (1/3 oktav bantlar)
- `veri/literatur/numuneler.csv`, `alfa.csv` – literatür veri kataloğu (boş şablon; ekip dolduracak)
- `veri/maliyet.json` – birim maliyet girdileri (ön değerler; tarihli tekliflerle güncellenecek)
- `veri/sonuclar/` – üretilen grafikler ve raporlar (git'e girmez)

## Geliştirme sırası (öneri belgesindeki öncelikler)

| Adım | Öncelik | Dosyalar | Tamamlanma ölçütü |
|---|---|---|---|
| 1 | Girdi ve birim kontrolleri | `sabitler.py`, `girdiler/*`, `test_birimler.py`, `test_dogrulayici.py` | Geçersiz değerler reddediliyor, dönüşümler test edilmiş |
| 2 | Yoğunluk ve gözeneklilik | `akustik/gozeneklilik.py`, `test_gozeneklilik.py` | Elle hesaplanmış örneklerle uyuşuyor |
| 3 | Tartım hesabı | `tartim/tartim_hesabi.py`, `ciktilar/tartim_listesi.py`, `test_tartim_hesabi.py` | Rapordaki örnek: 624 g talaş, 240 g çözelti |
| 4 | Hava akış direnci | `akustik/akis_direnci.py`, `test_akis_direnci.py`, `docs/varsayimlar.md` | Varsayımlar belgelenmiş, K duyarlılığı bakılmış |
| 5 | Miki + empedans | `akustik/miki.py`, `test_miki.py` | Literatür örneğiyle karşılaştırılmış |
| 6 | Montaj (hava boşluğu) | `akustik/montaj.py`, `akustik/tahmin.py`, `test_montaj.py` | D = 0 rijit duvar sonucuyla aynı |
| 7 | Ses yutma grafiği + hedef kontrolü | `ciktilar/grafik.py`, `ciktilar/hedef_kontrolu.py` | Seçilen bantlarda eğri üretiliyor |
| 8 | Kayıt (kör tahmin + ölçüm) | `kayit/*` | Tahmin, ölçümden önce kaydediliyor |
| 9 | Kalibrasyon ve doğrulama | `kalibrasyon/*`, `test_k_ayari.py`, `test_dogrulama.py` | Ölçüm ve tahmin aynı grafikte, OMF hesaplanıyor |
| 10 | Raporlama ve arayüz | `ciktilar/rapor.py`, `arayuz/cli.py` | Uçtan uca tek komutla çalışıyor |

Not: Tartım hesabını, mimaride akustik tahminle paralel durduğu ve 5. hafta kilometre taşına (reçete + tartım) gerektiği için hava akış direncinden önceye aldım; öneri belgesindeki öncelik tablosunda ayrı satırı yok.

## Kurulum

```
pip install -r requirements.txt
pytest
```
