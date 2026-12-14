# Varsayımlar, sınırlılıklar ve doğruluk ekleri

Bu belge, simülasyon aracının hangi kabullerle çalıştığını ve sonuçlara ne kadar güvenilebileceğini açıklar.

## 1. Gözeneklilik (`akustik/gozeneklilik.py`)

φ = 1 − ρ·(w_t/ρ_t + w_b/ρ_b), ρ_t = 1500 kg/m³ (odun hücre çeperi). Rapor §4.2.

- Hesaplanan φ **toplam** gözenekliliktir. Odun hücrelerinin içindeki boşluklar (lümenler) da sayılır, ama bunlardan hava pek akmaz. Sesin gördüğü **açık (tanecikler arası) gözeneklilik** daha küçüktür.
- Örnek: 400 kg/m³ levhada toplam φ ≈ 0,74. Talaş tanelerinin kendi yoğunluğu ~500 kg/m³ alınırsa tanecikler arası φ yalnızca ≈ 0,1–0,2 çıkar.
- Bu fark σ'yı on kat değiştirebilir. Tek bir K katsayısı bu farkın **seviyesini** düzeltir, **yoğunlukla değişimini** düzeltemez (bkz. §5).
- Çözüm: Açık gözeneklilik ölçülürse `tahmin_et(..., olculen_gozeneklilik=φ)` ile hesaplanan değerin yerine kullanılabilir.

## 2. Hava akış direnci (`akustik/akis_direnci.py`)

σ = K·η·(1−φ)²/(φ³·d²). Kuramsal K = 180 (küresel taneler); K literatür verisiyle ayarlanır.

- d olarak elek boyutu (1,5 mm) kullanılır. Yassı talaşta akışı belirleyen boyut kalınlıktır, bu da elek boyutundan küçüktür.
- **Önemli bulgu:** K = 180 ile 400 kg/m³ levha için σ ≈ 250 Pa·s/m² çıkar. Bu değer, preslenmiş talaş için gerçekçi olamayacak kadar düşüktür (karşılaştırma: daha iri ve daha düşük yoğunluklu, PVA ile yapıştırılmış odun yongasında bile σ ≈ 5.880 Pa·s/m² ölçülmüştür; Lashgari vd., 2024, araştırma notu §4). Model bu durumda paneli ses için “geçirgen” görür. Ayrıca yoğunluk düştükçe α'nın da düştüğünü söyler; literatür ise bunun tersini gösterir (Park vd., 2020; Bertolini vd., 2019).
- Bu yüzden `akustik/tahmin.py` σ·t < 0,1·ρ₀c₀ olduğunda **uyarı** verir. Böyle bir sonuca kalibrasyondan önce güvenilmemelidir.
- σ laboratuvarda ölçülürse (ISO 9053) `olculen_sigma=` ile doğrudan verilebilir. Bu, tahmini en çok iyileştiren tek adımdır.

## 3. Miki modeli (`akustik/miki.py`)

- Lifli ve yüksek gözenekli (φ ≈ 1) malzemeler için ölçümden türetilmiştir. Geçerli olduğu aralık 0,01 ≤ f/σ ≤ 1'dir.
- Aralık dışındaki bantlar işaretlenir (grafikte içi boş nokta ile gösterilir).
- Formül, araştırma notundaki hesap örneğiyle (σ = 5880, üç senaryo) ±0,003 içinde eşleşir (`tests/test_dogruluk.py`).

## 4. JCA modeli (`akustik/jca.py`)

- Fizik tabanlı bir modeldir ve frekans sınırı yoktur. Tanecikli yapılarda literatürde Miki'den iyi sonuç vermiştir (Lashgari vd., 2024; Samaei vd., 2021).
- α∞, Λ ve Λ' ölçülmediği için φ ve σ'dan **kapanış bağıntılarıyla** tahmin edilir:
  - α∞ = 1 + (1−φ)/(2φ): Berryman bağıntısı, küresel taneler için
  - Λ = √(8ηα∞/(σφ))
  - Λ' = 2Λ
- Bu bağıntılar yassı talaş için doğrulanmamıştır. JCA, Miki'nin yerine değil yanında sunulur.
- Hangi modelin kullanılacağına, önceden yazılmış kurala göre **yalnızca literatür kataloğundaki iç sınama hatasıyla** karar verilir. Dış sınama seçime girmez; yalnızca aktarım hatası olarak raporlanır (`docs/literatur_is_akisi.md`).
- Lifli malzemede (φ = 0,98) JCA ve Miki 0,1'den az farkla aynı sonucu verir. Bu, iki bağımsız formülün çapraz kontrolüdür.

## 5. Kalibrasyon (literatür verisiyle)

- Panel üretilmediği ve ölçüm yapılmadığı için K ve ρ_p (taneciklerin kendi yoğunluğu) yayımlanmış ölçümlerle ayarlanır (`literatur/analiz.py`).
- Seri dışarıda bırakma ile bulunan (K, ρ_p) çiftleri parametre belirsizliği olarak hedef tahminine girer.
- Seçilen model `veri/model.json` dosyasına yazılır; Simülasyon ve Teknik föy bu dosyayı kullanır. Dosya yoksa sonuçlar kuramsaldır (M3, K = 180, ρ_p = 500 kg/m³) ve sayfada bu yazılır.
- Katalog yoğunluk aralığı dar kalırsa modelin yoğunluk etkisi yalnızca o aralıkta sınanmış olur; senaryolar katalog aralığı dışına taşarsa sonuç aktarım hatasından daha belirsizdir.

## 6. Hava özellikleri (`akustik/hava.py`)

- ρ₀, c₀ ve η sıcaklığa bağlı hesaplanabilir. Simülasyon ve teknik föy 20 °C kullanır.

## 7. Belirsizlik bandı ve hata payı (`literatur/hedef.py`)

- Yoğunluk ±%10, kalınlık ±%5 (Rapor §4.1 kabul ölçütleri) ve tane boyutu nominalin 0,67–1,33 katı aralığında rastgele değiştirilir; (K, ρ_p) seri dışarıda bırakma çiftlerinden birlikte çekilir. Grafikteki %5–95 bandı bunları gösterir.
- Ortalama α aralığına ve hedefi tutma olasılığına ayrıca model hatası eklenir: önce dış sınama (aktarım) hatası, yoksa iç sınama hatası.
- Teknik föydeki hata payı dış sınama MAE'sidir; dış sınama verisi yoksa iç sınama MAE'si kullanılır ve bu, notta açıkça yazılır.
- Bu bir istatistiksel güven aralığı değil, **senaryo bandıdır**.

## 8. Değişmeyenler

- Sonuçlar dik gelişli α'dır ve NRC olarak adlandırılmaz.
- Sonuçlar ölçüm değil, literatür verisiyle kalibre edilmiş modellerden elde edilen mühendislik tahminleridir.
- İç sınama MAE < 0,10 iyi, < 0,20 kabul edilebilir. Bunlar evrensel standart değil, proje ölçütleridir.
