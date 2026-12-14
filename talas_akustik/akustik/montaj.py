"""Montaj senaryosu (öneri belgesi, hesap zinciri 4. adım).

Hesap zincirinin 4. halkası:
    Gözeneklilik → Kozeny-Carman (σ) → Miki → **montaj**

İki senaryo (Rapor §4.4):
    Koşul 1: panel doğrudan rijit duvara dayalı         (D = 0)
    Koşul 2: panel ile duvar arasında D = 30 mm hava    (D > 0)

Fikir: "empedansı arkadan öne taşımak"
    Ses, her katmanın arkasında bir empedansla karşılaşır (Zb).
    Katman, bu arka empedansı kendi önüne "taşır". Arkadan başlayıp
    öne doğru ilerleyerek yüzey empedansı Zs bulunur.

    1. Rijit duvar:              Zb = ∞
    2. Hava boşluğu (D):         Z_boşluk = −j·Z₀·cot(k₀·D)
       (hava da bir katman; arkası rijit duvar, kayıpsız)
    3. Panel (d), arkası Zb:     Zs = Zc · (Zb + j·Zc·tan(kc·d)) / (Zc + j·Zb·tan(kc·d))

    Kontrol: Zb → ∞ için 3. formül Zs = −j·Zc·cot(kc·d) olur;
    bu, miki.py'deki rijit formülle aynıdır.

Neden hava boşluğu işe yarar?
    Rijit duvarın önünde havanın hızı sıfırdır; gözenekli malzeme
    sürtünmeyi hızın yüksek olduğu yerde yapar. Hız, duvardan çeyrek
    dalga boyu uzakta en büyüktür. Boşluk paneli duvardan uzaklaştırır
    ve daha düşük frekansların hız tepesine taşır. Böylece daha az
    malzemeyle daha iyi düşük frekans yutumu elde edilir.
"""

import numpy as np

from talas_akustik import sabitler
from talas_akustik.akustik.miki import kararli_tan, rijit_yuzey_empedansi


def hava_boslugu_empedansi(frekans, bosluk: float,
                           rho0: float = sabitler.HAVA_YOGUNLUGU,
                           c0: float = sabitler.SES_HIZI) -> np.ndarray:
    """Rijit duvar önündeki D kalınlığında hava katmanının yüzey empedansı."""
    if bosluk <= 0:
        raise ValueError("hava boşluğu pozitif olmalı; D = 0 için rijit montaj kullanın")
    k0 = 2 * np.pi * np.asarray(frekans, dtype=float) / c0
    return -1j * rho0 * c0 / np.tan(k0 * bosluk)


def katman_yuzey_empedansi(Zc, kc, kalinlik: float, Zb) -> np.ndarray:
    """Arka empedansı Zb olan katmanın ön yüzey empedansı (genel formül)."""
    if kalinlik <= 0:
        raise ValueError("kalınlık pozitif olmalı")
    t = kararli_tan(kc * kalinlik)
    return Zc * (Zb + 1j * Zc * t) / (Zc + 1j * Zb * t)


def montajli_yuzey_empedansi(frekans, Zc, kc, kalinlik: float, hava_boslugu: float,
                             rho0: float = sabitler.HAVA_YOGUNLUGU,
                             c0: float = sabitler.SES_HIZI) -> np.ndarray:
    """Montaja göre panel yüzey empedansı.

    hava_boslugu == 0 → Koşul 1 (rijit duvar)
    hava_boslugu  > 0 → Koşul 2 (panel + hava + rijit duvar)
    """
    if hava_boslugu < 0:
        raise ValueError("hava boşluğu negatif olamaz")
    if hava_boslugu == 0:
        return rijit_yuzey_empedansi(Zc, kc, kalinlik)
    Zb = hava_boslugu_empedansi(frekans, hava_boslugu, rho0=rho0, c0=c0)
    return katman_yuzey_empedansi(Zc, kc, kalinlik, Zb)