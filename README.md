# Talaş Akustik Simülasyon Aracı

MHN 4001, Grup 2. Atık talaştan ses yutucu panel için tasarım, ürün bilgisi ve üretim desteği aracı.
Model yayımlanmış ölçümlerle (literatür) ayarlanır ve sınanır; panel üretilmez, ölçüm yapılmaz.

> Sonuçlar ölçüm değil, literatür verisiyle kalibre edilmiş modellerden elde edilen mühendislik tahminleridir.
> Dik gelişli ses yutma katsayısıdır (α), **NRC olarak adlandırılmaz**.

## Basitçe: bu proje ne yapıyor?

1. **Ürün:** Mobilya atölyelerinden çıkan atık talaş, formaldehitsiz bir tutkalla (sitrik asit; olmazsa PVA) sıcak preste levhaya dönüştürülür. Amaç, odadaki yankıyı azaltan bir duvar paneli.
2. **Soru:** Bu panel sesi ne kadar yutar? Ölçüt α'dır: 0 = ses tamamen yansır, 1 = ses tamamen yutulur. Hedef, 500–2000 Hz arasında (konuşma sesleri) ortalama α ≥ 0,50 ve maliyet ≤ 600 TL/m².
3. **Sorun:** Panel üretilip ölçülmeyecek. Karar, yayımlanmış ölçümlere dayanan tahminlerle verilecek.
4. **Çözüm, yani bu yazılım:**
   - Literatürdeki ahşap yonga ve talaş ölçümleri bir kataloğa girilir.
   - Birkaç fizik tabanlı model (Miki, JCA) bu verilerle ayarlanır. Hiç ayarda kullanılmamış numunelerle sınanır ve önceden yazılmış kurala göre en iyisi seçilir.
   - Seçilen model, aday reçetelerin ses yutmasını **hata payıyla** tahmin eder.
5. **Nasıl tahmin ediyor?** Dört adımda:
   - Levhanın ne kadarı hava? Bu gözenekliliktir.
   - Hava levhadan ne kadar zor geçiyor? Bu akış direncidir (σ).
   - Ses bu gözeneklerde sürtünerek ne kadar enerji kaybediyor? Bunu Miki veya JCA modeli hesaplar.
   - Panel duvara yapışık mı, arkasında boşluk mu var? Montaj bu hesaba eklenir.

## Aracın üç işlevi

| İşlev | Nerede | Ne verir |
|---|---|---|
| **1. Tasarım ve karar desteği** | Simülasyon sekmesi, `python -m talas_akustik.literatur` (senaryo tablosu) | Aday reçetenin α eğrisi (medyan ve %5–95 bandı), ortalama α aralığı, ses hedefini, maliyet hedefini ve ikisini birlikte tutma olasılığı |
| **2. Ürün teknik föyü** | Teknik föy sekmesi | Seçilen panel için 0, 30, 50 ve 100 mm montajlarda bantlara göre α, 1 m² malzeme ve maliyet, model bilgisi, hata payı; yazdırılabilir ve Markdown olarak indirilebilir |
| **3. Üretim desteği** | Simülasyon sekmesi → Parti alanı ve tartım listesi | Her hammadde partisinin nemi ve tane boyutuyla tartım listesi (g), tane boyutundaki değişimin beklenen α'ya etkisi |

## Kullanım

```
pip install -r requirements.txt
python -m talas_akustik.arayuz.web        # http://127.0.0.1:5000
```

Sekmeler: **Simülasyon · Literatür verisi · Teknik föy · Rapor**

1. **Literatür verisi:** numuneleri ve ses yutma eğrilerini girin, "Analizi çalıştır"a basın. Analiz şunları yazar:
   - `veri/model.json`: seçilen model ve parametreleri. Git'te izlenir; commit'lenince ekipteki herkes aynı modeli kullanır.
   - `veri/sonuclar/literatur/`: rapor, senaryo tablosu ve grafikler.
2. **Simülasyon** ve **Teknik föy** `veri/model.json` dosyasını okur.
   - Dosya yoksa kuramsal M3 modeli (K = 180, ρ_p = 500 kg/m³) kullanılır ve sayfada uyarı gösterilir.
   - Katalog analizden sonra değiştiyse "analizi yeniden çalıştırın" uyarısı gösterilir.
3. **Rapor:** son analizin raporu.

Aynı analiz komut satırından da çalışır:

```
python -m talas_akustik.literatur                      # veri/literatur/*.csv ile
```

Katalog nasıl doldurulur, roller, model seçim kuralı ve hata payının bileşenleri: `docs/literatur_is_akisi.md`.
Varsayımlar ve sınırlılıklar: `docs/varsayimlar.md`.

## Neden sadeleştirildi?

Araç başlangıçta "levha üret → empedans tüpünde ölç → modeli ayarla" varsayımıyla kurulmuştu. Bu yüzden kör tahmin kilidi, ölçüm kaydı ve R1/R2/RD reçeteleriyle kalibrasyon ve doğrulama gibi parçaları vardı. Proje kararı değişti: **panel üretilmeyecek, ölçüm yapılmayacak.** Bu parçalar kaldırıldı.

Model artık yalnızca literatür verisiyle ayarlanıp sınanıyor. Aracın rolü de yukarıdaki üç işlevle sınırlı: karar desteği, teknik föy ve üretim desteği.

## Şekil 1 (sistem mimarisi) ↔ dosya eşlemesi

| Mimarideki blok | Dosya(lar) |
|---|---|
| **Kullanıcı girdileri** (bağlayıcı türü/oranı, hedef yoğunluk, kalınlık, tane boyutu, hava boşluğu D, talaş nemi, çözelti oranı) | `girdiler/recete.py` (Recete veri yapısı), `girdiler/dogrulayici.py` (geçersiz değerleri reddeder), `girdiler/birimler.py` (mm↔m, %↔oran), `girdiler/recete_deposu.py` (`veri/receteler.json`: S1, S2, S3 simülasyon senaryoları) |
| Sabitler (η, ρ₀, c₀, ρ_t = 1500 kg/m³, kuramsal K = 180, değerlendirme bantları 250–2000 Hz, hedefler) | `sabitler.py`, `veri/baglayicilar.json` (sertleşmiş bağlayıcı yoğunlukları), `veri/maliyet.json` (birim maliyetler) |
| **Akustik hesap zinciri** | `akustik/gozeneklilik.py` → `akustik/akis_direnci.py` → `akustik/miki.py`, `akustik/jca.py` → `akustik/montaj.py`; `akustik/hava.py` |
| **Literatür kataloğu, kalibrasyon ve sınama** | `literatur/katalog.py` (`veri/literatur/*.csv`), `literatur/modeller.py` (M0–M4), `literatur/analiz.py` (kalibrasyon, iç/dış sınama, model seçimi) |
| **Seçilen model** | `literatur/hedef.py` (`KayitliModel`) → `veri/model.json` |
| **Hedef tahmini** (Monte Carlo: parametre belirsizliği + üretim toleransı + model hatası; maliyet) | `literatur/hedef.py`, `literatur/maliyet.py` |
| **Ses yutma grafiği** (hedef karşılandı mı?) | `ciktilar/grafik.py`, `ciktilar/hedef_kontrolu.py` (500–2000 Hz ort. α ≥ 0,50) |
| **Tartım hesabı ve listesi** (kütle, nem, çözelti) | `tartim/tartim_hesabi.py`, `ciktilar/tartim_listesi.py` |
| **Raporlama** | `literatur/rapor.py` → `veri/sonuclar/literatur/` ve `veri/model.json` |
| **Arayüz** | `arayuz/web.py` (Simülasyon, Teknik föy, Rapor), `arayuz/literatur_web.py` (Literatür verisi) |

## Veri klasörleri

- `veri/literatur/numuneler.csv`, `alfa.csv`: literatür veri kataloğu (ekip dolduracak; Excel'de açılabilir)
- `veri/model.json`: analizde seçilen model (analizden sonra oluşur, git'te izlenir)
- `veri/receteler.json`: simülasyon senaryoları (S1 = 320, S2 = 240, S3 = 400 kg/m³)
- `veri/maliyet.json`: birim maliyet girdileri (ön değerler; tarihli tekliflerle güncellenecek)
- `veri/sonuclar/`: üretilen raporlar ve grafikler (git'e girmez)

## Testler

```
pytest
```
