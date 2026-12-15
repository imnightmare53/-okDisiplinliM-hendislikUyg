# Pépin 2024 — önceden kayıtlı tahmin ve değerlendirme kuralı

Kayıt tarihi: 15.12.2026. Ölçülen α eğrileri bu kayıt yapılırken **okunmamıştır**.

**Kaynak:** Pépin, Lawrence, Blanchet (2024), BioResources 19(4) 9310–9333, DOI 10.15376/biores.19.4.9310-9333. Kenevir sapı + ham gliserol/sitrik asit bağlayıcı. α: ASTM E2611, ölçülen aktarım matrisinden hesaplanan rijit duvar önü α, 117–4322 Hz.

## Model (değiştirilmedi)

`veri/model.json` (2026-12-15T19:43:49): M4, K = 5566.2, ρ_p = 943.77 kg/m³; M4 ilişkileri c_t = 4.6256, s = 0.4619, r = 2.0830. Model bu veriye göre **ayarlanmayacak**; parametreler, ilişkiler, roller, seçim kuralı ve Monte Carlo değişmeyecek.

## Numuneler (katalogda rol `dogrulama`)

Bağlayıcı oranı b, modelde bağlayıcı kütlesi / kuru tane (sap) kütlesidir. Sap:yapıştırıcı = 6:1 (kütle); -5 ve -10 numunelerinde toplam kütlenin %5 / %10'u mısır nişastası bağlayıcıya eklendi. Kuru yoğunluk = koşullandırılmış ρ (Şekil 6, grafikten, ±5) / (1 + MC).

| numune | ρ koşullandırılmış | MC (%) | ρ kuru | b (%) |
|---|---|---|---|---|
| PEP-250 | 275 | 6,0 | 259,4 | 16,67 |
| PEP-250-5 | 270 | 5,9 | 255,0 | 22,81 |
| PEP-250-10 | 258 | 5,9 | 243,6 | 29,63 |
| PEP-300 | 328 | 5,3 | 311,5 | 16,67 |
| PEP-300-5 | 345 | 5,6 | 326,7 | 22,81 |
| PEP-300-10 | 372 | 5,8 | 351,6 | 29,63 |

## Durumlar

| durum | tanım |
|---|---|
| a1 | t = 36 mm, rijit arka, d = 1,91 mm (ANA) |
| a2 | t = 36 mm, rijit arka, d = 3,82 mm = √(7,64·1,91) (duyarlılık) |
| b1 | t = 18 mm, rijit arka, d = 1,91 mm (yapıştırıcı hattı hava geçirmez varsayımı) |
| b2 | t = 18 mm, rijit arka, d = 3,82 mm |

Ana durum: **a1**. Diğerleri duyarlılık olarak raporlanır; sonuç görüldükten sonra ana durum değiştirilmez.

## Değerlendirme kuralı

- Ölçülen eğri 1/3 oktav bantlarına (250–2000 Hz: 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000) indirgenir; okuma kuralı katalogdaki gibidir (iki okuyucu, `okuma-birlestir`).
- Ölçüt: her numune için 250–2000 Hz bantlarında **MAE** ve **yanlılık** (tahmin − ölçüm); ayrıca 500–2000 Hz ortalaması ᾱ'nın Monte Carlo P5–P95 aralığına düşüp düşmediği.
- **250 grubu** (PEP-250, -5, -10) reçete ve model kapsamı içindedir: **ana test**.
- **300 grubu** (PEP-300, -5, -10) kapsam dışıdır (`ikisi_disi`: reçetede yoğunluk, modelde φ): **ek test** (ekstrapolasyon).
- Başarı eşikleri, iç sınamadaki gibi: MAE < 0,10 iyi, < 0,20 kabul edilebilir.
- Model bu veriye göre **ayarlanmayacak**; sonuç ne çıkarsa çıksın, bu dosyadaki tahminler değiştirilmeyecek.

## Kapsam (mevcut `kapsam_kontrolu`; aralıklar `veri/model.json` → `kapsam`)

| numune | durum | kapsam | dışarıda | φ | σ (Pa·s/m²) |
|---|---|---|---|---|---|
| PEP-250 | a1 | kapsam_ici | — | 0,736 | 4833 |
| PEP-250 | a2 | kapsam_ici | — | 0,736 | 1208 |
| PEP-250 | b1 | recete_disi | kalınlık | 0,736 | 4833 |
| PEP-250 | b2 | recete_disi | kalınlık | 0,736 | 1208 |
| PEP-250-5 | a1 | kapsam_ici | — | 0,744 | 4418 |
| PEP-250-5 | a2 | kapsam_ici | — | 0,744 | 1104 |
| PEP-250-5 | b1 | recete_disi | kalınlık | 0,744 | 4418 |
| PEP-250-5 | b2 | recete_disi | kalınlık | 0,744 | 1104 |
| PEP-250-10 | a1 | kapsam_ici | — | 0,758 | 3711 |
| PEP-250-10 | a2 | kapsam_ici | — | 0,758 | 928 |
| PEP-250-10 | b1 | recete_disi | kalınlık | 0,758 | 3711 |
| PEP-250-10 | b2 | recete_disi | kalınlık | 0,758 | 928 |
| PEP-300 | a1 | ikisi_disi | yoğunluk, φ | 0,683 | 8723 |
| PEP-300 | a2 | ikisi_disi | yoğunluk, φ | 0,683 | 2181 |
| PEP-300 | b1 | ikisi_disi | yoğunluk, kalınlık, φ | 0,683 | 8723 |
| PEP-300 | b2 | ikisi_disi | yoğunluk, kalınlık, φ | 0,683 | 2181 |
| PEP-300-5 | a1 | ikisi_disi | yoğunluk, φ | 0,671 | 9847 |
| PEP-300-5 | a2 | ikisi_disi | yoğunluk, φ | 0,671 | 2462 |
| PEP-300-5 | b1 | ikisi_disi | yoğunluk, kalınlık, φ | 0,671 | 9847 |
| PEP-300-5 | b2 | ikisi_disi | yoğunluk, kalınlık, φ | 0,671 | 2462 |
| PEP-300-10 | a1 | ikisi_disi | yoğunluk, φ | 0,651 | 12219 |
| PEP-300-10 | a2 | ikisi_disi | yoğunluk, φ | 0,651 | 3055 |
| PEP-300-10 | b1 | ikisi_disi | yoğunluk, kalınlık, φ | 0,651 | 12219 |
| PEP-300-10 | b2 | ikisi_disi | yoğunluk, kalınlık, φ | 0,651 | 3055 |

## Tahmin özeti: ᾱ (500–2000 Hz)

| numune | a1 (ANA) | a2 | b1 | b2 | a1 Monte Carlo P50 (P5–P95), ana kip, n = 300, tohum 2026 |
|---|---|---|---|---|---|
| PEP-250 | 0,622 | 0,412 | 0,216 | 0,106 | 0,593 (0,468–0,695) |
| PEP-250-5 | 0,610 | 0,398 | 0,207 | 0,102 | 0,582 (0,454–0,685) |
| PEP-250-10 | 0,584 | 0,373 | 0,192 | 0,094 | 0,558 (0,428–0,665) |
| PEP-300 | 0,681 | 0,493 | 0,280 | 0,139 | 0,642 (0,548–0,721) |
| PEP-300-5 | 0,688 | 0,508 | 0,294 | 0,147 | 0,648 (0,559–0,724) |
| PEP-300-10 | 0,695 | 0,532 | 0,321 | 0,163 | 0,648 (0,575–0,721) |

Bant tahminleri: `pepin2024_tahmin.csv` (numune_id, durum, frekans, alfa_tahmin; 250–2000 Hz). SHA-256: `02b863e590bb326566d30238c4cc35f9454d3d92e22e1f7fb57ab2534e547bb4`.
