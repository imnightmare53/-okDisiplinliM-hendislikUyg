"""Birim maliyet modeli (Endüstri Mühendisliği ara raporu §3–4).

    M_panel     = 1 m² × t × ρ                       [kg/m², kuru]
    M_talaş     = M_panel / (1 + b)
    M_bağlayıcı = M_panel · b / (1 + b)
    C = (M_talaş·P_talaş + M_bağlayıcı·P_bağlayıcı + E·P_elektrik + G) / (1 − r)   [TL/m² kullanılabilir]

Belirsiz girdiler üçgensel dağılımla çekilir (rapor §4.1):
    P_bağlayıcı: 0,80·B – B – 1,20·B
    P_talaş    : 0,70·T – T – 1,30·T
    E          : 0,85·E₀ – E₀ – 1,15·E₀
    r          : %3 – %5 – %8
Fiyatlar veri/maliyet.json'dan okunur; değerler TARİHLİ tekliflerle güncellenmelidir.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MALIYET_DOSYASI = Path(__file__).resolve().parents[2] / "veri" / "maliyet.json"


@dataclass(frozen=True)
class MaliyetGirdileri:
    tarih: str
    talas_tl_kg: float
    baglayici_tl_kg: dict          # bağlayıcı → kuru madde başına TL/kg
    enerji_kwh_m2: float
    elektrik_tl_kwh: float
    genel_tl_m2: float
    fire: tuple                    # (alt, en olası, üst)
    hedef_tl_m2: float
    kabul_orani: float
    bant: dict                     # değişken → (alt çarpan, üst çarpan)


def maliyet_girdilerini_oku(dosya: Path = MALIYET_DOSYASI) -> MaliyetGirdileri:
    with open(dosya, encoding="utf-8") as f:
        v = json.load(f)
    bag = {k: d["kuru_tl_kg"] for k, d in v["baglayici"].items()}
    return MaliyetGirdileri(
        tarih=v["fiyat_tarihi"], talas_tl_kg=v["talas_tl_kg"], baglayici_tl_kg=bag,
        enerji_kwh_m2=v["enerji_kwh_m2"], elektrik_tl_kwh=v["elektrik_tl_kwh"], genel_tl_m2=v["genel_tl_m2"],
        fire=tuple(v["fire_orani"]), hedef_tl_m2=v["hedef_tl_m2"], kabul_orani=v["kabul_orani"],
        bant={k: tuple(x) for k, x in v["belirsizlik_bantlari"].items()},
    )


def kutleler(yogunluk, kalinlik, baglayici_orani):
    """Kuru kütleler [kg/m²]: (panel, talaş, bağlayıcı). Diziler de kabul edilir."""
    m = np.asarray(kalinlik) * np.asarray(yogunluk)
    return m, m / (1 + baglayici_orani), m * baglayici_orani / (1 + baglayici_orani)


def birim_maliyet(yogunluk, kalinlik, baglayici_orani, p_talas, p_bag, enerji, p_elektrik, genel, fire):
    _, mt, mb = kutleler(yogunluk, kalinlik, baglayici_orani)
    return (mt * p_talas + mb * p_bag + enerji * p_elektrik + genel) / (1 - np.asarray(fire))


def _ucgen(rng, en_olasi, alt_c, ust_c, n):
    if en_olasi == 0:
        return np.zeros(n)
    return rng.triangular(en_olasi * alt_c, en_olasi, en_olasi * ust_c, n)


def maliyet_ornekle(g: MaliyetGirdileri, baglayici: str, yogunluk, kalinlik, baglayici_orani, rng) -> np.ndarray:
    """Her deneme için bir maliyet. yogunluk/kalinlik dizileri akustik denemelerle AYNI çekilişlerdir
    (aynı panel hem akustik hem maliyet hesabına girer)."""
    n = len(np.atleast_1d(yogunluk))
    if baglayici not in g.baglayici_tl_kg:
        raise KeyError(f"maliyet.json'da {baglayici!r} fiyatı yok")
    p_bag = _ucgen(rng, g.baglayici_tl_kg[baglayici], *g.bant["baglayici"], n)
    p_tal = _ucgen(rng, g.talas_tl_kg, *g.bant["talas"], n)
    e = _ucgen(rng, g.enerji_kwh_m2, *g.bant["enerji"], n)
    r = rng.triangular(*g.fire, n)
    return birim_maliyet(yogunluk, kalinlik, baglayici_orani, p_tal, p_bag, e, g.elektrik_tl_kwh, g.genel_tl_m2, r)


def tornado(g: MaliyetGirdileri, baglayici: str, yogunluk, kalinlik, baglayici_orani) -> list[tuple]:
    """Rapor §4.3: her girdi tek tek alt/üst sınıra; diğerleri en olası. [(girdi, alt, üst, fark)] büyükten küçüğe."""
    B, T, E = g.baglayici_tl_kg[baglayici], g.talas_tl_kg, g.enerji_kwh_m2
    taban = dict(p_talas=T, p_bag=B, enerji=E, p_elektrik=g.elektrik_tl_kwh, genel=g.genel_tl_m2, fire=g.fire[1])
    araliklar = {
        "Bağlayıcı fiyatı": ("p_bag", B * g.bant["baglayici"][0], B * g.bant["baglayici"][1]),
        "Talaş fiyatı": ("p_talas", T * g.bant["talas"][0], T * g.bant["talas"][1]),
        "Enerji": ("enerji", E * g.bant["enerji"][0], E * g.bant["enerji"][1]),
        "Fire oranı": ("fire", g.fire[0], g.fire[2]),
    }
    sonuc = []
    for ad, (anahtar, lo, hi) in araliklar.items():
        c_lo = float(birim_maliyet(yogunluk, kalinlik, baglayici_orani, **{**taban, anahtar: lo}))
        c_hi = float(birim_maliyet(yogunluk, kalinlik, baglayici_orani, **{**taban, anahtar: hi}))
        sonuc.append((ad, c_lo, c_hi, abs(c_hi - c_lo)))
    return sorted(sonuc, key=lambda x: -x[3])
