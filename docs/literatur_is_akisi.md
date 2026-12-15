# Literatür tabanlı iş akışı (üretim yapılmadan)

Bu projede panel üretilmiyor ve ölçüm yapılmıyor. Bu yüzden modeli ayarlayan ve sınayan bütün veriler yayımlanmış çalışmalardan gelir.

Sonuçlar **ölçüm değil**, literatür verisiyle kalibre edilmiş modellerden elde edilen **mühendislik tahminleridir**. Her tahmin bir hata payıyla birlikte verilir.

**Araştırma sorusu:** Literatürdeki ahşap yonga ve talaş verileriyle kalibre edilen fizik tabanlı modeller (Miki, JCA), sitrik asitle bağlanmış preslenmiş talaş panelin ses yutmasını hangi doğrulukla tahmin edebilir ve parametre belirsizlikleri bu tahmini nasıl etkiler?

## Tek komut

```
python -m talas_akustik.literatur                      # veri/literatur/*.csv ile
python -m talas_akustik.literatur numuneler.csv alfa.csv --cikti klasor
```

Çıktılar `veri/sonuclar/literatur/` klasörüne yazılır (git'e girmez):
- `rapor.md`
- `senaryolar.csv` — ana sonuç (model hatası kipi "ic"), kırpılan oran, kırpmadan önceki ᾱ, φ, σ ve kapsam dahil
- `senaryolar_duyarlilik.csv` — aynı 108 senaryo, üç model hatası kipi yan yana
- `sinama_<model>.png`

Bir model seçildiyse ayrıca **`veri/model.json`** yazılır (git'te izlenir). İçinde seçilen model, ayarlanmış K ve ρ_p, seri dışarıda bırakma çiftleri, M4 ilişkileri, iç ve dış sınama MAE, üç kipin model hatası örnekleri (seri adlarıyla; ana kip belirtilir), kapsam aralıkları (kural 8), numune sayısı ve analiz tarihi vardır. Dosyanın yeri `--model` ile değiştirilebilir.

Sentetik bir katalogla denemek için (gerçek veri değildir; `--model` ile gerçek `veri/model.json` korunur):

```
python tests/sentetik_literatur.py /tmp/lit
python -m talas_akustik.literatur /tmp/lit/numuneler.csv /tmp/lit/alfa.csv --cikti /tmp/lit/cikti --model /tmp/lit/model.json
```

## Analizden sonra

- **Simülasyon** ve **Teknik föy** sekmeleri `veri/model.json` dosyasını okur; sayfa her açıldığında analiz yeniden çalışmaz. Analizi çalıştıran kişi `veri/model.json` dosyasını commit'lerse ekipteki herkes aynı modeli kullanır.
- `veri/model.json` yoksa araç kuramsal M3 modeliyle (K = 180, ρ_p = 500 kg/m³) çalışır ve bunu sayfanın üstünde açıkça yazar.
- Katalog dosyaları (`numuneler.csv`, `alfa.csv`) `model.json`'dan daha yeniyse sayfalar "Katalog son analizden sonra değişti; analizi yeniden çalıştırın." uyarısını gösterir.
- **Rapor** sekmesi son analizin `rapor.md` dosyasını gösterir.

## Aşamalar ve sorumlular

| Aşama | İş | Sorumlu | Yazılımdaki karşılığı |
|---|---|---|---|
| 0 | Kuralları veriye bakmadan önce yaz | Tüm ekip | Bu belge; `analiz.py` dosyasının başındaki seçim kuralı |
| 1 | Literatür kataloğunu doldur | Orman Endüstri, Malzeme | `veri/literatur/numuneler.csv`, `alfa.csv` |
| 2 | Kod testleri | Bilgisayar | `pytest`; rapor §2 (makaledeki JCA eğrisini yeniden üretme) |
| 3 | Rolleri ata (sonuçlara bakmadan) | Tüm ekip | `rol` sütunu; aynı seri hem ayarda hem sınamada olamaz |
| 4–6 | M0–M4 kalibrasyonu, iç sınama, model seçimi | Bilgisayar, Endüstri | `analiz.py` |
| 7 | Dış sınama (aktarım hatası) | Bilgisayar | rapor §3, "Dış sınama" sütunu |
| 8–9 | İki katmanlı Monte Carlo, senaryolar | Bilgisayar, Endüstri | `hedef.py` |
| 10 | Maliyetle birleştirme | Endüstri | `maliyet.py`, `veri/maliyet.json` |
| 11 | Rapor ve sınırlılıklar | Tüm ekip | `rapor.md` |

## Katalog nasıl doldurulur?

**Temel kurallar**
- Kayıt birimi makale değil, **numunedir**: her numune bir satırdır.
- α eğrisi `alfa.csv` dosyasına yazılır. Her frekans ayrı bir satırdır.
- Eksik değer **boş** bırakılır; asla 0 yazılmaz.

**Birimler**
- Gözeneklilik 0–1 aralığında yazılır (% değil).
- Karakteristik uzunluklar µm cinsinden yazılır.

**Parametre yöntemi**
Her parametrenin yanına nasıl elde edildiği yazılır:
- `olculen`: doğrudan ölçülmüş
- `dolayli`: bağımsız bir yöntemle bulunmuş
- `uydurulan`: ölçüm eğrisine uydurulmuş
- `yok`: verilmemiş

Uydurulmuş bir parametre, aynı numunenin tahmininde girdi olarak kullanılmaz.

**Kabul edilen ölçümler**
Yalnızca dik gelişli (empedans tüpü) ölçümler kabul edilir. Çınlama odası sonuçları ve NRC değerleri kataloğa girmez.

**Grafikten okunan veriler**
Eğriler WebPlotDigitizer ile **iki kişi ayrı ayrı** okur. Aradaki fark `okuma_belirsizligi` sütununa yazılır. Ayrıntı: aşağıdaki "Grafikten okuma" bölümü.

**Kod testi verisi**
Makale JCA model eğrisini de veriyorsa, bu eğri `egri=model_jca` olarak ayrıca girilir.

## Grafikten okuma

α eğrisi yalnızca grafikte verilmişse WebPlotDigitizer ile okunur.

1. **Eksenler:** x ekseni (frekans) için **Log Scale** seçilir. Eksen kalibrasyonunda uzak iki etiket kullanılır (ör. 100 Hz ve 5000 Hz). Eksen kategorikse (eşit aralıklı bant etiketleri, atlanan bant olabilir) Log Scale kullanma; frekansı etiketten yaz.
2. **Ne okunur:** Yalnızca **ölçüm işaretleri** (nokta, kare, üçgen) okunur. Model eğrileri okunmaz (ör. Cottone 2023 Şekil 8'deki "AM" çizgisi). Makaledeki JCA eğrisi kod testi için gerekiyorsa ayrı girilir (`egri=model_jca`).
3. **İki kişi, birbirinden bağımsız:** İki kişi aynı grafiği okur ve birbirinin dosyasına bakmaz.
4. **Dosya adı:** Her okuma **Export → CSV** ile şuraya kaydedilir:
   `veri/literatur/okumalar/<numune_id>__<okuyan>.csv` (ör. `LASH2024-01__ayse.csv`). Araya **iki** alt çizgi konur. Dosyada iki sütun vardır: frekans ve α. Başlık satırı olabilir. Ayırıcı `,` ya da `;` olabilir; `;` kullanıldığında ondalık virgül de kabul edilir.
5. **Birleştirme:** Proje kökünde şu komut çalıştırılır (bu komut analizi çalıştırmaz, `veri/model.json` değişmez):

   ```
   python -m talas_akustik.literatur okuma-birlestir
   ```

   Komut her okumayı standart 1/3 oktav merkezlerine indirir. Merkezin ±1/6 oktav içinde nokta yoksa o bant boş kalır: aradaki boşluk düz çizgiyle doldurulmaz. Ardından:
   - Bir bantta iki okumanın farkı 0,05'i geçerse numune birleştirilmez ve "yeniden okunmalı" listesine girer. O bantlar yeniden okunur.
   - Fark 0,05'i geçmezse, iki okumada da bulunan bantların ortalaması `alfa.csv`'ye yazılır ve eski ölçüm eğrisinin yerine geçer. Ortalama mutlak fark `okuma_belirsizligi` sütununa yazılır.
   - Numune `numuneler_bekleyen.csv` dosyasındaysa `numuneler.csv`'ye taşınır.
   - `destek` rolündeki numunelerde tek okuma yeterlidir.
   - Komut sonra katalog denetimini çalıştırır. Hata çıkarsa hiçbir dosya değişmez ve hata ekrana yazılır.

   Komut en sonda okuma farklarının medyanını verir. Bu değer `analiz.py` dosyasındaki `ESITLIK_TOLERANSI` (0,02) ile karşılaştırılır. Tolerans gerekirse ekip kararıyla değiştirilir; komut bu sabiti değiştirmez.
6. Okuma dosyaları silinmez ve commit'lenir, çünkü verinin ham kaydıdır.

Lashgari ve Boubel şekilleri vektör olduğundan değerler PDF'ten sayısal olarak çıkarıldı ve ikinci bir şekille çapraz kontrol edildi (ortalama fark ≤ 0,005). Karlinasari raster olduğundan görsel okundu (±0,02). Okumaları tek okuyucu (Claude) yaptı.

## Gruplar ve roller

Bu bölüm, Literatür verisi sekmesindeki "Grup ve rol nedir?" kutusuyla aynıdır. Kutudaki metinler `talas_akustik/arayuz/literatur_web.py` içindeki `GRUP_ACIKLAMA` ve `ROL_ACIKLAMA` sözlüklerinden gelir; biri değişirse öbürü de güncellenmelidir.

**Neden grup ve rol seçiyoruz?**
Programı bir öğrenciye benzetin: Bazı örneklerle ders çalışır (ayar), sonra hiç görmediği sorularla sınava girer (sınama). Sınav soruları ders çalışırken görülmüşse sınav anlamsız olur. Grup ve rol, hangi numunenin "ders", hangisinin "sınav sorusu" olduğunu belirler.

**Grup: numunenin kaynağı ne kadar güvenilir ve bize ne kadar benziyor?**

| Grup | Ne demek? | Örnek | Olası rolleri |
|---|---|---|---|
| **A — Ana veri** | Ahşap yonga veya talaş; makalede gözeneklilik (φ) ve akış direnci (σ) **ölçülmüş**. Program ayarını bunlarla yapar. | Lashgari 2024, Cottone 2023 | kalibrasyon, ic_sinama_1, ic_sinama_2; farklı bir kaynaktan geliyorsa dis_sinama |
| **B — Sınama verisi** | Bize benzeyen bir levha (ör. sitrik asitle preslenmiş); ses yutma eğrisi var ama φ ve σ yok. Programın tahmin gücünü sınamak için. | kenevir sapı + sitrik asit, Hanifi 2026 | dis_sinama, dogrulama |
| **C — Yalnızca karşılaştırma** | Lifli, köpüklü veya çok farklı bir malzeme. Hesaplara girmez; yalnızca raporda modelin sınırını göstermek için. | Park 2020 (lifli levha) | yalnızca destek |

**Rol: bu numune hesapta ne işe yarayacak?**
- **kalibrasyon (ders):** Program ayarını bu numunelerle yapar.
- **ic_sinama_1 (aynı kaynaktan yeni numune):** Aynı makaleden, ayarda hiç kullanılmayan bir seri; ör. bir elek sınıfının tamamı. Sorduğu soru: benzer yeni bir numuneyi tahmin edebiliyor mu?
- **ic_sinama_2 (kalınlık sınavı):** Ayarda olmayan bir kalınlık; ör. 20–30 mm ile ayar yapıldıysa 50 mm numuneler. Sorduğu soru: farklı kalınlığı tahmin edebiliyor mu?
- **dis_sinama (başka malzeme sınavı):** Başka bir makaleden, bizim panelimize benzeyen ama farklı bir malzeme. Bu sonuç **model seçimine katılmaz**; yalnızca hata payı olarak raporlanır.
- **destek:** Hiçbir hesaba girmez (yalnızca C grubu).
- **dogrulama (bağımsız doğrulama):** Tahmini, ölçüm okunmadan **önce** `veri/literatur/dogrulama/` altına kaydedilen numune (tahmin dosyası + değerlendirme kuralı). Kalibrasyona, iç/dış sınamaya, model seçimine, model hatası örneklerine ve kapsam aralığına girmez; `model.json`'daki numune sayısına da sayılmaz. Ölçüm eğrisi henüz yoksa `alfa.csv`'de satırı olmayabilir. Model bu veriye göre ayarlanmaz. İlk örnek: Pépin vd. 2024 (PEP-250, PEP-300 grupları; `pepin2024_kural.md`).

**Üç kural**
1. Rolleri sonuçlara **bakmadan**, ekipçe karar vererek seçin ve sonradan değiştirmeyin.
2. Aynı deney serisindeki numunelerin hepsi aynı rolü alır. Bir seri hem ayarda hem sınamada olamaz (program buna izin vermez).
3. Emin değilseniz: φ ve σ ölçülmüş ahşap → **A + kalibrasyon**; yalnızca eğri varsa → **B + dis_sinama**.

**Sayfanın verdiği uyarılar**
- *Kaydı engelleyen hatalar* (katalog denetimi): C grubu yalnızca destek olabilir; aynı seri hem kalibrasyonda hem sınamada olamaz.
- *Kaydı engellemeyen uyarılar* (sarı): A grubunda φ veya σ boşsa; B grubu kalibrasyon seçildiyse; dış sınama numunesi kalibrasyondaki bir kaynakla aynı kaynaktansa.
- Katalog tablosunun üstündeki özet, rol başına numune sayısını gösterir. Kalibrasyon yoksa, iç sınama yoksa ya da kalibrasyon tek kaynaktansa uyarır.

**Aday kaynaklar**
- **A grubu:** Lashgari vd. 2024 ve SheikhMozafari vd. 2026 derlemesi (açık erişim); Cottone vd. 2023. Cottone'deki çam rende talaşı (COT-ÇAM) ikinci kalibrasyon kaynağı olarak girildi; zeytin yongaları (CC, CF) farklı bir ağaç türü olduğu için dış sınamaya önerilir. Cottone numuneleri gevşek olduğu için her biri ayrı seri olarak girilir.
- **B grubu:** kenevir sapı + sitrik asit–gliserol levhası (BioResources), Hanifi vd. 2026, Boubel vd. 2021, Karlinasari vd. yonga levhaları.
- **C grubu:** Park vd. 2020, Samaei vd. 2021, poliüretan köpük + talaş kompoziti.

## Aday modeller

| Kod | Akustik model | Kozeny-Carman'a giren gözeneklilik | Ayarlanan parametreler |
|---|---|---|---|
| M0 | — | Kalibrasyon eğrilerinin ortalaması (alt çıta) | — |
| M1 | Miki | Toplam: ρ_hücre = 1500 kg/m³ (raporun orijinal tanımı) | K |
| M2 | Miki | Taneler arası: φ = 1 − ρ(w_t/ρ_p + w_b/ρ_b) | K, ρ_p |
| M3 | JCA | M2 ile aynı; α∞, Λ ve Λ' kapanış bağıntılarıyla bulunur | K, ρ_p |
| M4 | JCA | M2 ile aynı; α∞, Λ ve Λ' kalibrasyon setinden çıkarılan **ilişkilerle** bulunur (değerler kopyalanmaz) | K, ρ_p |

JCAL bilerek eklenmedi. Bu model için statik ısıl geçirgenlik (k₀') dahil altı parametrenin bağımsız olarak bulunması gerekir. Bunları veren bir kaynak bulunursa eklenecek.

**Yoğunluk tanımları birbirine karıştırılmamalı:**
- **ρ (yığın yoğunluğu):** panelin kütlesi / panelin dış hacmi
- **ρ_p (parçacık yoğunluğu):** bir talaş tanesinin kütlesi / tanenin kendi dış hacmi
- **ρ_hücre ≈ 1500 kg/m³:** boşluksuz odun maddesinin yoğunluğu

Kozeny-Carman bağıntısı, havanın akabildiği boşluğu ister; talaşta bu, taneler arasındaki boşluktur. Bu yüzden fiziksel olarak doğru tanım ρ_p'ye dayanan tanımdır.

## Önceden yazılmış kurallar

**1. Model seçimi**
- İç sınama numunelerinde (1 ve 2 birlikte, her numune eşit ağırlıkta) ortalama MAE'si en düşük olan fiziksel model seçilir.
- İki modelin farkı 0,02'den küçükse daha basit olan seçilir. Bu değer, iki kişinin grafikten okuma farkına göre güncellenmelidir.
- Dış sınama verisi seçimde kullanılmaz.
- Seçilen model M0'ı geçemiyorsa bu açıkça raporlanır.

**2. Hata ölçütleri**
- MAE, RMSE ve yanlılık (tahmin − ölçüm) birlikte verilir.
- Hatalar ayrıca üç frekans grubunda raporlanır: 250–400, 500–1000 ve 1250–2000 Hz.
- Her numune eşit ağırlık taşır.

**3. Başarı eşikleri ve gerekçeleri**

| Sınama | Eşik | Gerekçe |
|---|---|---|
| Kod testi | MAE < 0,03 | Aynı denklem ve aynı parametreler aynı eğriyi vermeli; kalan fark grafikten okuma hatasıdır. |
| İç sınama | MAE < 0,10 iyi, < 0,20 kabul edilebilir | 0,50 hedefine göre ±0,10'luk hata, hedefi tutup tutmama kararını değiştirebilecek büyüklüktedir. Eşikler ana rapordan alınmıştır; proje ölçütüdür, standart değildir. |
| Dış sınama | Eşik yok | Çıkan hata, "başka malzemeye aktarmanın bedeli" olarak raporlanır. |

**4. Hata payının bileşenleri (ayrı ayrı raporlanır)**
- **İç sınama hatası:** benzer ahşap malzemelerde beklenen tahmin başarısı
- **Aktarım hatası (dış sınama):** farklı malzemeye aktarım başarısı.
- **Model belirsizliği katmanı (Monte Carlo katman 2):** numune başına 500–2000 Hz ortalama hata (tahmin − ölçüm) seri ağırlıklı çekilir (önce seri eşit olasılıkla, sonra o serinin bir numunesi) ve ᾱ'dan çıkarılır; sonra ᾱ [0, 1] aralığına kırpılır. Üç kip vardır:
  - `ic` (**ana sonuç**): iç sınama hataları, işaretli.
  - `temkinli`: dış sınama hatalarının mutlak değeri, rastgele işaretle (+/− eşit olasılık); merkezi kaydırmaz, yalnızca genişletir.
  - `dis`: dış sınama hataları, işaretli; yalnızca duyarlılık sonucudur.
  - Bir kipin verisi yoksa: dış sınama yoksa iç sınama, o da yoksa model hatası eklenmez.
- **Parametre belirsizliği:**
  - (K, ρ_p) çiftleri, seri dışarıda bırakma sınamasından **birlikte** çekilir.
  - Yoğunluk ±%10 ve kalınlık ±%5 aralığında çekilir.
  - Tane boyutu, nominal değerin 0,67–1,33 katı aralığında çekilir.
  - Gözeneklilik rastgele çekilmez; her denemede yoğunluk ve ρ_p'den hesaplanır.

**5. Ortalama α (ᾱ)**
500, 630, 800, 1000, 1250, 1600 ve 2000 Hz'deki değerlerin eşit ağırlıklı aritmetik ortalaması.

**6. Senaryolar**
- **Panel özellikleri:** yoğunluk 240 / 320 / 400 kg/m³; kalınlık 20 / 30 mm; tane boyutu 1,0 / 1,5 / 2,0 mm
- **Montaj koşulu:** hava boşluğu 0 / 30 mm
- **Üretim seçeneği:** sitrik asit oranı %20 / %25 / %30. Akustik etkisi modelde zayıf olduğu için ağırlıklı olarak maliyeti etkiler.

**7. Sıralama**
1. Önce P(ᾱ ≥ 0,50 **ve** maliyet ≤ 600 TL/m²) olasılığına bakılır.
2. Eşitlikte, 0,01 α başına maliyet indeksine bakılır.
3. Sıralama ana sonuca ("ic" kipi) göredir. Temkinli kip eleme ölçütü değildir; yalnızca bilgi sütunudur.

**8. Kapsam etiketi** (yalnızca etiket; Monte Carlo hesabını, seçimi ve sıralamayı değiştirmez)
- **Reçete kapsamı** (bütün modeller): kalibrasyon rolündeki numunelerin kuru yoğunluk, kalınlık, tane boyu ve hava boşluğu min–maks aralığı. Dördü de içindeyse reçete içi.
- **Model kapsamı** (yalnızca M4): kalibrasyon numunelerinin reçetelerinden, seçilen modelin **ana** parametreleriyle (K, ρ_p) **hesaplanan** φ ve σ'nın min–maks aralığı. `veri/model.json`'a `kapsam` alanı olarak yazılır.
- **Durum:** `kapsam_ici` (ikisi de içinde), `recete_disi`, `model_disi`, `ikisi_disi`. Dışarıda kalan değişkenler ayrıca listelenir. Pay yoktur; aralık birebir uygulanır.
- M1–M3'te ve model veya K elle değiştirildiğinde yalnızca reçete kapsamı uygulanır.
- Neden hesaplanan φ/σ: senaryoların φ ve σ'sı modelde reçeteden hesaplanır (σ Kozeny-Carman'la). Katalogdaki ölçülen ya da uydurulan φ/σ farklı yöntemle elde edildiği için bu değerlerle karşılaştırılamaz; ayrıca M4 ilişkilerinin öğrenildiği numunelerin ölçülen aralığı (φ 0,633–0,725, σ 5310–6390) KC ile hesaplanan σ ile aynı ölçekte değildir. Karşılaştırma aynı hesapla yapılmalıdır.
- Kapsam dışındaki sonuçlar raporda ve arayüzde "ekstrapolasyon" olarak işaretlenir; arayüzde hedef kutusu yeşil gösterilmez.

**Rapor §4 Geçerlilik aralığı** (yalnızca metin ve gösterim; Pépin doğrulaması görüldükten **sonra** eklendi, 15.12.2026)
- Sayısal sınırlar `model.json` → `kapsam` alanından okunur; her sınırı belirleyen kalibrasyon numuneleri gösterilir.
- Malzeme koşulları sabit metindir (bağlı tanecikli levha, organik bağlayıcı, homojen yoğunluk, yassı tanede genişlik, KC ile σ).
- Beklenen hata iki satırdır: ᾱ (500–2000 Hz ortalaması) ve bant bazında eğri (250–2000 Hz MAE); iç sınama, bağımsız doğrulama (kapsam içi, a1) ve dış sınama ayrı sütunlardadır. Pépin'de ᾱ farkı küçük (−0,011…0,081), bant MAE'si ise 0,200 çıktı; bu yüzden model ᾱ ve hedef kararı için kullanılır, frekansa göre ayrıntılı tasarım için kullanılmaz. Arayüzde α eğrilerinin altında bu not gösterilir.
- Bilinen istisnalar: iç sınamada seçilen modelin M0'dan kötü olduğu numuneler otomatik listelenir.
- Bölüm eklendiği için sonraki bölümlerin numarası birer arttı: 5 Hedef panel senaryoları, 6 Sınırlılıklar, 7 Bağımsız doğrulama.

Maliyet fiyatları `veri/maliyet.json` dosyasındadır. Şu an ana rapordaki ön değerler kullanılıyor; **tarihli tekliflerle güncellenmelidir**.

Düzeltme (15.12.2026): ince ayar adımı da arama aralığıyla sınırlandırıldı; önceki sürümde aralık dışına çıkabiliyordu. Aralıklar ve seçim kuralı değişmedi.

Düzeltme (15.12.2026, iç sınama sonuçları görüldükten **sonra** yapıldı): M4'ün ilişki katsayıları (c_t, s, r) artık seri başına bir kez alınıp seriler arasında **geometrik ortalamayla** birleştiriliyor. Önceden numune değerlerinin medyanıydı.
- Neden: (1) Hava boşluklu satırlar aynı numunenin kopyaları olduğu halde ayrı sayılıyordu (LASH-17 üç, LASH-18 iki kez). (2) s değerleri iki kümeye ayrıldığı için medyan kümeler arasındaki boşluğa düşüyor, seri dışarıda bırakma (LOSO) sınamasında bir seri çıkınca sıçrıyordu. Bu yüzden LOSO'nun 12 tekrarının hepsinde K tam uydurmadan düşük çıkıyordu (3817–5436; tam uydurmada 6378).
- Bu değişiklik sonuçlar görüldükten sonra yapıldığı için önceden yazılmış bir kural değildir. Eski sonuçlar kayıt altında: M4 seçildi; iç sınama MAE 0,070 (iç sınama 1: 0,051, iç sınama 2: 0,083); K 6378, ρ_p 1148 kg/m³; c_t 4,18, s 0,37, r 1,86 (14 numuneden, medyan).
- Aralıklar, seçim kuralı ve roller değişmedi. LOSO'da ilişkiler her tekrarda yeniden öğrenilmeye devam ediyor.

Değişiklik (15.12.2026, dış sınama teşhisinden **sonra** yapıldı): Monte Carlo'nun model hatası katmanı. Önceden dış sınama hataları işaretli olarak ᾱ'dan çıkarılıyordu; artık ana sonuç iç sınama hatasıyla hesaplanıyor ve üç kip birlikte raporlanıyor (bkz. kural 4).
- Nedenler:
  - **Kapsam:** 13 dış sınama numunesinin hiçbiri kalibrasyon kapsamında değil (kuru yoğunluk 49,3–264 kg/m³, kalınlık 20–40 mm, tane boyu 0,61–4,90 mm; üçü birden).
  - **Bağımsızlık:** 13 örneğin 9'u tek makaleden (Boubel 2021).
  - **Malzeme biçimi:** Boubel numuneleri gevşek dolgu, Karlinasari 10 mm kalınlıkta yoğun levha; hedef panel bağlı, preslenmiş levha.
  - **İşaretli kaydırma:** dış sınama hatalarının ortalaması −0,25 (model ölçümün altında tahmin ediyor); bu değer çıkarıldığı için tahmin ortalama +0,25 yukarı kayıyordu. Hata belirsizliği genişletmiyor, merkezi taşıyordu.
  - **Kırpma:** kaymış ᾱ'nın büyük kısmı 1'in üstüne çıkıp 1'e kırpılıyordu; medyan 1,000 gerçek bir değer gibi okunuyordu.
- Eski sonuç kayıt altında (dış sınama, işaretli; n 300, tohum 2026): S1 ᾱ P5–P50–P95 0,705–1,000–1,000, P(ᾱ≥0,50) 1,00, simülasyonların %53'ü 1'de kırpıldı (kırpmadan P50 1,012, P95 1,164); S2 0,622–0,921–1,000 (%30 kırpma); S3 0,666–0,959–1,000 (%40 kırpma). Bu sonuç şimdi `dis` kipinde aynen üretilir.
- Bu değişiklik sonuçlar görüldükten sonra yapıldığı için önceden yazılmış bir kural değildir. Ana sonucun iç sınamadan gelmesi de bir sınırlılıktır: iç sınama kalibrasyonla aynı kaynaktan (Lashgari) geldiği için belirsizliği küçük gösterebilir; `temkinli` kip bu yüzden yanında verilir.
- Roller değişmedi. Bekleyen dosyasındaki BOUB2021-R-PS4-040 (112,6 kg/m³, 40 mm, 1,77 mm) ve BOUB2021-R-PS5-040 (62,6 kg/m³, 40 mm, 3,54 mm) sayısal olarak kapsam içindedir; ancak gevşek dolgudur ve sonuç görüldükten sonra rol değiştirmemek için `destek` rolünde bırakılmıştır.
- Aynı tarihte, senaryo sonuçları görüldükten **sonra**: kapsam etiketi eklendi (kural 8). Tanım sonuçlara göre değiştirilmeyecek şekilde sabitlendi; hesaplamaya girmez, yalnızca etikettir.
- Aynı tarihte: M4 ilişkileri için asgari eşik "α∞ ve Λ verilmiş en az 2 numune" yerine "en az 2 seri" oldu; tek serinin kopyaları eşiği geçirmez. Mevcut katalogda sonucu değiştirmez (11 seri).

## Bilinen sınırlılıklar

- Preslenmiş, sitrik asitli odun talaşı için literatürde ses yutma ölçümü bulunamadı. Bu yüzden tahminler aktarım hatasını taşır.
- Bağlayıcının gözenekleri kapatma etkisi modelde yalnızca bağlayıcının kapladığı katı hacim olarak yer alır.
- Preslemeyle parçacık yoğunluğunun artması ayrıca modellenmedi. ρ_p ayarı bu etkiyi yalnızca kalibrasyon aralığında karşılar.
- Kapsam kuralı (sonuçlara bakılmadan, yalnızca girdilerle uygulanır): kuru levha yoğunluğu ağaç türünün yoğunluğuna eşit veya ondan büyükse numune `destek` rolüne alınır; bu numunelerde araç φ ≈ 0 hesaplar ve tahmin üretemez.
- Kozeny-Carman'daki d, elek boyutundan türetilen temsilî bir boyuttur.
- Kapsam içi bağımsız doğrulama: tek kaynak, 3 levha (Pépin 2024, kenevir sapı; `veri/literatur/dogrulama/pepin2024_sonuc.md`); ᾱ iyi tahmin edildi, bant bazında eğri şekli tutmadı. Model Lashgari benzeri bağlı levhalarda doğrulanmıştır; farklı malzemelere aktarımda hata ≈ 0,2'dir (dış sınama MAE).
- Kapsam tanımı (yoğunluk, kalınlık, tane boyu) malzeme biçimini (bağlı levha / gevşek dolgu) içermez.
- `veri/receteler.json` dosyasındaki S1, S2 ve S3 ölçülecek levhalar değil, simülasyon senaryolarıdır.
