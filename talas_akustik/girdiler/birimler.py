"""Birim dönüşümleri.

Kullanıcı laboratuvar birimleriyle düşünür (mm, %, g/cm³, g); hesap
çekirdeği yalnızca SI ile çalışır (m, oran, kg/m³, kg). Dönüşümün
yapıldığı tek yer burasıdır. Böylece "bu sayı mm miydi m miydi?"
hatası tek bir dosyada yakalanır.
"""


def mm_den_m(deger_mm: float) -> float:
    return deger_mm / 1000.0


def m_den_mm(deger_m: float) -> float:
    return deger_m * 1000.0


def yuzde_den_oran(deger_yuzde: float) -> float:
    """%20 → 0.20"""
    return deger_yuzde / 100.0


def oran_dan_yuzde(oran: float) -> float:
    """0.20 → %20"""
    return oran * 100.0


def gcm3_den_kgm3(deger_gcm3: float) -> float:
    """0.40 g/cm³ → 400 kg/m³"""
    return deger_gcm3 * 1000.0


def kgm3_den_gcm3(deger_kgm3: float) -> float:
    return deger_kgm3 / 1000.0


def kg_dan_g(deger_kg: float) -> float:
    return deger_kg * 1000.0


def g_dan_kg(deger_g: float) -> float:
    return deger_g / 1000.0