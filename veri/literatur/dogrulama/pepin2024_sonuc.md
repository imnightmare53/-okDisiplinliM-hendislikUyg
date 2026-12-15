# Pépin 2024 — bağımsız doğrulama sonucu

Tahminler ölçüm eğrileri okunmadan önce kaydedilmiştir (commit 85067be: `pepin2024_tahmin.csv`, `pepin2024_kural.md`). Bu değerlendirme o dosyaları kullanır; tahmin yeniden hesaplanmamış, model bu veriye göre ayarlanmamıştır.

Tahmin dosyasının SHA-256'sı `02b863e590bb326566d30238c4cc35f9454d3d92e22e1f7fb57ab2534e547bb4`; kural dosyasında kayıtlı değerle aynı.

Ölçülen α: alfa.csv (egri = olcum), vektör PDF Şekil 17B'den nokta okuma. Ölçüt kural dosyasındaki gibidir: 250–2000 Hz 1/3 oktav bantlarında MAE ve yanlılık (tahmin − ölçüm); ᾱ 500–2000 Hz; a1 için ölçülen ᾱ'nın Monte Carlo P5–P95 aralığında olup olmadığı. Grup, numunenin a1'deki kapsamıdır (250 grubu kapsam içi, ana test; 300 grubu kapsam dışı, ek test). b1/b2 (18 mm) kalınlık yüzünden reçete kapsamı dışındadır; tabloda o durumun kendi kapsamı yazılıdır.

### Numune ve durum başına (250–2000 Hz MAE ve yanlılık; ᾱ 500–2000 Hz)

| Numune | Durum | Kapsam | MAE | Yanlılık | ᾱ ölçülen | ᾱ tahmin | Fark | MC P50 (P5–P95) | Aralıkta |
|---|---|---|---|---|---|---|---|---|---|
| PEP-250 | a1 | kapsam_ici | 0,202 | 0,003 | 0,560 | 0,622 | 0,062 | 0,593 (0,468–0,695) | evet |
| PEP-250 | a2 | kapsam_ici | 0,209 | -0,163 | 0,560 | 0,412 | -0,149 | — | — |
| PEP-250 | b1 | recete_disi | 0,305 | -0,305 | 0,560 | 0,216 | -0,344 | — | — |
| PEP-250 | b2 | recete_disi | 0,389 | -0,389 | 0,560 | 0,106 | -0,454 | — | — |
| PEP-250-5 | a1 | kapsam_ici | 0,218 | 0,016 | 0,529 | 0,610 | 0,081 | 0,582 (0,454–0,685) | evet |
| PEP-250-5 | a2 | kapsam_ici | 0,220 | -0,151 | 0,529 | 0,398 | -0,130 | — | — |
| PEP-250-5 | b1 | recete_disi | 0,289 | -0,289 | 0,529 | 0,207 | -0,321 | — | — |
| PEP-250-5 | b2 | recete_disi | 0,370 | -0,370 | 0,529 | 0,102 | -0,427 | — | — |
| PEP-250-10 | a1 | kapsam_ici | 0,180 | -0,042 | 0,596 | 0,584 | -0,011 | 0,558 (0,428–0,665) | evet |
| PEP-250-10 | a2 | kapsam_ici | 0,218 | -0,208 | 0,596 | 0,373 | -0,222 | — | — |
| PEP-250-10 | b1 | recete_disi | 0,339 | -0,339 | 0,596 | 0,192 | -0,404 | — | — |
| PEP-250-10 | b2 | recete_disi | 0,414 | -0,414 | 0,596 | 0,094 | -0,501 | — | — |
| PEP-300 | a1 | ikisi_disi | 0,238 | 0,184 | 0,386 | 0,681 | 0,295 | 0,642 (0,548–0,721) | hayır |
| PEP-300 | a2 | ikisi_disi | 0,194 | 0,036 | 0,386 | 0,493 | 0,107 | — | — |
| PEP-300 | b1 | ikisi_disi | 0,196 | -0,124 | 0,386 | 0,280 | -0,106 | — | — |
| PEP-300 | b2 | ikisi_disi | 0,235 | -0,227 | 0,386 | 0,139 | -0,247 | — | — |
| PEP-300-5 | a1 | ikisi_disi | 0,231 | 0,209 | 0,374 | 0,688 | 0,314 | 0,648 (0,559–0,724) | hayır |
| PEP-300-5 | a2 | ikisi_disi | 0,174 | 0,067 | 0,374 | 0,508 | 0,134 | — | — |
| PEP-300-5 | b1 | ikisi_disi | 0,173 | -0,095 | 0,374 | 0,294 | -0,080 | — | — |
| PEP-300-5 | b2 | ikisi_disi | 0,207 | -0,202 | 0,374 | 0,147 | -0,227 | — | — |
| PEP-300-10 | a1 | ikisi_disi | 0,323 | 0,306 | 0,248 | 0,695 | 0,447 | 0,648 (0,575–0,721) | hayır |
| PEP-300-10 | a2 | ikisi_disi | 0,237 | 0,177 | 0,248 | 0,532 | 0,285 | — | — |
| PEP-300-10 | b1 | ikisi_disi | 0,163 | 0,015 | 0,248 | 0,321 | 0,073 | — | — |
| PEP-300-10 | b2 | ikisi_disi | 0,149 | -0,099 | 0,248 | 0,163 | -0,085 | — | — |

### Grup özeti (ortalama)

| Grup | Durum | n | MAE | Yanlılık |
|---|---|---|---|---|
| kapsam içi (ana test) | a1 | 3 | 0,200 | -0,007 |
| kapsam dışı (ek test) | a1 | 3 | 0,264 | 0,233 |
| kapsam içi (ana test) | a2 | 3 | 0,216 | -0,174 |
| kapsam dışı (ek test) | a2 | 3 | 0,201 | 0,093 |
| kapsam içi (ana test) | b1 | 3 | 0,311 | -0,311 |
| kapsam dışı (ek test) | b1 | 3 | 0,177 | -0,068 |
| kapsam içi (ana test) | b2 | 3 | 0,391 | -0,391 |
| kapsam dışı (ek test) | b2 | 3 | 0,197 | -0,176 |

### Bant bazında yanlılık (tahmin − ölçüm), a1

| Frekans (Hz) | kapsam içi (ana test) | kapsam dışı (ek test) |
|---|---|---|
| 250 | -0,062 | -0,048 |
| 315 | -0,118 | -0,052 |
| 400 | -0,202 | -0,035 |
| 500 | -0,268 | 0,025 |
| 630 | -0,267 | 0,144 |
| 800 | -0,121 | 0,331 |
| 1000 | 0,123 | 0,523 |
| 1250 | 0,320 | 0,578 |
| 1600 | 0,339 | 0,495 |
| 2000 | 0,181 | 0,369 |

## Rapor özeti

| Numune | Kapsam | MAE | Yanlılık | ᾱ ölçülen | ᾱ tahmin | MC P5–P95 | Aralıkta |
|---|---|---|---|---|---|---|---|
| PEP-250 | kapsam_ici | 0,202 | 0,003 | 0,560 | 0,622 | 0,468–0,695 | evet |
| PEP-250-5 | kapsam_ici | 0,218 | 0,016 | 0,529 | 0,610 | 0,454–0,685 | evet |
| PEP-250-10 | kapsam_ici | 0,180 | -0,042 | 0,596 | 0,584 | 0,428–0,665 | evet |
| PEP-300 | ikisi_disi | 0,238 | 0,184 | 0,386 | 0,681 | 0,548–0,721 | hayır |
| PEP-300-5 | ikisi_disi | 0,231 | 0,209 | 0,374 | 0,688 | 0,559–0,724 | hayır |
| PEP-300-10 | ikisi_disi | 0,323 | 0,306 | 0,248 | 0,695 | 0,575–0,721 | hayır |

Tahminler ölçüm eğrileri okunmadan önce kaydedilmiştir (commit 85067be). Kapsam içindeki üç numunede ölçülen ᾱ, %90 tahmin aralığının içindedir. Kapsam dışındaki 300 kg/m³ grubunda model yutmayı büyük ölçüde fazla tahmin etmiştir; bu, kapsam sınırlamasını desteklemektedir. Kaynak tek bir çalışma ve farklı bir malzemedir (kenevir sapı).
