{%- set r = f.recete -%}
# Talaş akustik panel · teknik föy{% if f.yuklenen %} · {{ f.yuklenen }}{% endif %}

Hazırlanma tarihi: {{ tarih }}

## Reçete

| Özellik | Değer |
|---|---|
| Yoğunluk (tam kuru) | {{ r.hedef_yogunluk|binlik }} kg/m³ |
| Kalınlık | {{ (r.kalinlik * 1000)|sayi }} mm |
| Tane boyutu | {{ (r.tane_boyutu * 1000)|sayi }} mm |
| Bağlayıcı | {{ r.baglayici_turu|replace('_', ' ') }}, %{{ (r.baglayici_orani * 100)|sayi }} (kuru talaşa göre) |

## Montaja göre ses yutma katsayısı α (medyan)

| Arka hava boşluğu |{% for b in bantlar %} {{ b }} Hz |{% endfor %} Ort. α (500–2000 Hz) | %5–95 | Kapsam |
|---|{% for b in bantlar %}---|{% endfor %}---|---|---|
{% for m in montajlar %}{% set a = m.h.ort_p5_p50_p95_toplam %}| {{ m.ad }}{% if m.resmi %} (hedef montajı){% endif %} |{% for x in m.h.alfa_medyan %} {{ x|tr }} |{% endfor %} {{ a[1]|tr }} | {{ a[0]|tr }}–{{ a[2]|tr }} | {{ m.kapsam }} |
{% endfor %}
{{ egri_notu }}

## Malzeme ve maliyet (1 m²)

| Kalem | Miktar |
|---|---|
| Kuru talaş | {{ m2.kuru_talas|tr }} kg |
| Kuru bağlayıcı | {{ m2.kuru_baglayici|tr }} kg |
| Bağlayıcı çözeltisi (%{{ f.sayilar.cozelti|sayi }} kuru madde) | {{ m2.cozelti|tr }} kg |
| Nemli talaş (%{{ f.sayilar.nem|sayi }} nem) | {{ m2.talas|tr }} kg |
{% if maliyet %}| m² maliyeti, medyan (P5–P95) | {{ maliyet[1]|binlik }} TL ({{ maliyet[0]|binlik }}–{{ maliyet[2]|binlik }}) |
{% endif %}
## Model bilgisi

- Model: {{ model.kod }} · {{ model.ad }}{% if model.kuramsal %} (kuramsal, K = {{ model.params.K|binlik }}, ρ_p = {{ model.params.rho_p|binlik }} kg/m³){% endif %}
- Katalogdaki numune sayısı: {{ model.numune_sayisi if not model.kuramsal else '—' }}
- İç sınama MAE: {{ model.ic_mae|tr(3) if model.ic_mae is not none else '—' }}
- Dış sınama MAE: {{ model.dis_mae|tr(3) if model.dis_mae is not none else 'dış sınama yok' }}
{% if kapsam %}- Kapsam ({{ kapsam.montaj }}): {{ kapsam.metin }}{% if kapsam.aciklama %} — {{ kapsam.aciklama }}{% endif %}
{% endif %}- Analiz tarihi: {{ model.tarih[:10] if model.tarih else '—' }}
{% for u in model_uyarilari %}
> ⚠ {{ u }}
{% endfor %}
---

{{ foy_notu }} {{ hata_payi }}
