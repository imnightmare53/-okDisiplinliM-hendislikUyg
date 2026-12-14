# Varsayımlar, sınırlılıklar ve doğruluk ekleri

Bu belge, simülasyon aracının hangi kabullerle çalıştığını ve sonuçlara ne kadar güvenilebileceğini açıklar.

## 1. Gözeneklilik (`akustik/gozeneklilik.py`)

φ = 1 − ρ·(w_t/ρ_t + w_b/ρ_b), ρ_t = 1500 kg/m³ (odun hücre çeperi). Rapor §4.2.

- Hesaplanan φ **toplam** gözenekliliktir. Odun hücrelerinin içindeki boşluklar (lümenler) da sayılır, ama bunlardan hava pek akmaz. Sesin gördüğü **açık (tanecikler arası) gözeneklilik** daha küçüktür.
- Örnek: 400 kg/m³ levhada toplam φ ≈ 0,74. Talaş tanelerinin kendi yoğunluğu ~500 kg/m³ alınırsa tanecikler arası φ yalnızca ≈ 0,1–0,2 çıkar.
- Bu fark σ'yı on kat değiştirebilir. Tek bir K katsayısı bu farkın **seviyesini** düzeltir, **yoğunlukla değişimini** düzeltemez (bkz. §5).
- Çözüm: Açık gözeneklilik ölçülürse `tahmin_et(..., olculen_gozeneklilik=φ)` ile hesaplanan değerin yerine kullanılabilir.

## 2. Hava akış direnci (`akustik/akis_direnci.py`)

σ = K·η·(1−φ)²/(φ³·d²). Başlangıç K = 180 (küresel taneler), alternatif 720 (yassı talaş, ψ ≈ 0,5).

- d olarak elek boyutu (1,5 mm) kullanılır. Yassı talaşta akışı belirleyen boyut kalınlıktır, bu da elek boyutundan küçüktür.
- **Önemli bulgu:** K = 180 ile 400 kg/m³ levha için σ ≈ 250 Pa·s/m² çıkar. Bu değer, preslenmiş talaş için gerçekçi olamayacak kadar düşüktür (karşılaştırma: daha iri ve daha düşük yoğunluklu, PVA ile yapıştırılmış odun yongasında bile σ ≈ 5.880 Pa·s/m² ölçülmüştür; Lashgari vd., 2024, araştırma notu §4). Model bu durumda paneli ses için “geçirgen” görür. Ayrıca yoğunluk düştükçe α'nın da düştüğünü söyler; literatür ise bunun tersini gösterir (Park vd., 2020; Bertolini vd., 2019).
- Bu yüzden araç artık σ·t < 0,1·ρ₀c₀ olduğunda **uyarı** verir. Böyle bir sonuca kalibrasyondan önce güvenilmemelidir.
- σ laboratuvarda ölçülürse (ISO 9053) `olculen_sigma=` ile doğrudan verilebilir. Bu, tahmini en çok iyileştiren tek adımdır.

## 3. Miki modeli (`akustik/miki.py`)

- Lifli ve yüksek gözenekli (φ ≈ 1) malzemeler için ölçümden türetilmiştir. Geçerli olduğu aralık 0,01 ≤ f/σ ≤ 1'dir.
- Aralık dışındaki bantlar işaretlenir (grafikte içi boş nokta ile gösterilir).
- Formül, araştırma notundaki hesap örneğiyle (σ = 5880, üç senaryo) ±0,003 içinde eşleşir (`tests/test_dogruluk.py`).

## 4. JCA modeli (`akustik/jca.py`) — yeni

- Fizik tabanlı bir modeldir ve frekans sınırı yoktur. Tanecikli yapılarda literatürde Miki'den iyi sonuç vermiştir (Lashgari vd., 2024; Samaei vd., 2021).
- α∞, Λ ve Λ' ölçülmediği için φ ve σ'dan **kapanış bağıntılarıyla** tahmin edilir:
  - α∞ = 1 + (1−φ)/(2φ): Berryman bağıntısı, küresel taneler için
  - Λ = √(8ηα∞/(σφ))
  - Λ' = 2Λ
- Bu bağıntılar yassı talaş için doğrulanmamıştır. JCA, Miki'nin yerine değil yanında sunulur.
- Hangi modelin kullanılacağına **yalnızca R1–R2 kalibrasyon hatasıyla** karar verilir. RD seçimde kullanılmaz; böylece doğrulama bağımsız kalır.
- Lifli malzemede (φ = 0,98) JCA ve Miki 0,1'den az farkla aynı sonucu verir. Bu, iki bağımsız formülün çapraz kontrolüdür.

## 5. Kalibrasyon ve deney tasarımı

- R1 ve R2 **aynı yoğunluktadır**. Bu yüzden kalibrasyon, yoğunluğun σ üzerindeki etkisini hiç görmez. Bu etki yalnızca RD'de sınanır.
- `kalibrasyon/ters_sigma.py`, her reçetenin ölçümünden “etkin σ” bulur ve RD/R1 oranını Kozeny-Carman'ın öngördüğü oranla karşılaştırır. Fark 1,5 kattan büyükse rapor **UYUMSUZ** der. Bu, sorunun gözeneklilik modelinde olduğunu gösterir.
- Öneri: Bütçe izin verirse R1 ile aynı bağlayıcı oranında, farklı yoğunlukta bir kalibrasyon levhası daha eklenmeli. Böylece K ile yoğunluk etkisi ayrı ayrı ayarlanabilir.

## 6. Hava özellikleri (`akustik/hava.py`) — yeni

- Kalibrasyon ve doğrulamada ρ₀, c₀ ve η, numuneler.csv'deki ölçüm sıcaklığından hesaplanır.
- Kör tahmin ölçüm sıcaklığını bilemez; 20 °C kullanır.

## 7. Belirsizlik bandı (`akustik/belirsizlik.py`) — yeni

- Yoğunluk ±%10, kalınlık ±%5 (Rapor §4.1 kabul ölçütleri) ve tane boyutu 1–2 mm aralığında rastgele değiştirilir. Model 200–300 kez çalıştırılır ve %5–%95 bandı gösterilir.
- Bu bir istatistiksel güven aralığı değil, **senaryo bandıdır**. K sabit tutulur; K belirsizliği isteğe bağlı olarak `K_araligi=` ile eklenebilir.

## 8. Değişmeyenler

- Sonuçlar dik gelişli α'dır ve NRC olarak adlandırılmaz.
- OMF < 0,10 iyi, < 0,20 kabul edilebilir. Bunlar evrensel standart değil, proje ölçütleridir.
- Üç levha yalnızca denenen reçete aralığını temsil eder.
