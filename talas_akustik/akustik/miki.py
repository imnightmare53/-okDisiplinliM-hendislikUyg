"""Miki modeli ve empedans hesabı (Geliştirme planı, öncelik 4).

Hesap zincirinin 3. halkası:
    Gözeneklilik → Kozeny-Carman (σ) → **Miki** → montaj

Fikir:
    Gözenekli malzemenin içini "kayıplı bir hava" gibi düşünürüz
    (eşdeğer akışkan). Bu havanın iki özelliği var:
      Zc : karakteristik empedans  → sesin malzemeye ne kadar kolay girdiği
      kc : dalga sayısı            → içeride ilerlerken ne kadar sönümlendiği
    İkisi de karmaşık sayıdır. Gerçek kısım "yaylanma/ilerleme",
    sanal kısım "kayıp/sönüm" bilgisini taşır.

Miki (1990), Delany-Bazley'in (1970) düzeltilmiş hâli. Tek girdi X = f/σ:
    Zc = ρ₀c₀ [1 + 0,0699·X^−0,632  − j·0,1071·X^−0,632]
    kc = (ω/c₀)[1 + 0,1093·X^−0,618 − j·0,1597·X^−0,618]

Zaman kuralı e^{+jωt}: içeride ilerleyen dalga e^{−jkx}, bu yüzden
sönüm için Im(kc) < 0 olmalıdır.

Rijit duvara dayalı d kalınlığında katman (Koşul 1):
    Zs = −j · Zc · cot(kc·d)

Yüzeyden yansıma ve yutma (dik geliş):
    R = (Zs − ρ₀c₀) / (Zs + ρ₀c₀)
    α = 1 − |R|²

Geçerlilik: yaklaşık 0,01 ≤ X ≤ 1 (öneri belgesi, Sınırlılıklar).
Aralık dışında da hesap yapılır ama sonuç işaretlenir.
"""

import numpy as np

from talas_akustik import sabitler

# Miki (1990) katsayıları
_MIKI_Z = (0.0699, 0.1071, 0.632)
_MIKI_K = (0.1093, 0.1597, 0.618)

MIKI_X_MIN = 0.01
MIKI_X_MAX = 1.0


def _x_hesapla(frekans, sigma: float) -> np.ndarray:
    f = np.asarray(frekans, dtype=float)
    if np.any(f <= 0):
        raise ValueError("frekanslar pozitif olmalı")
    if sigma <= 0:
        raise ValueError("σ pozitif olmalı")
    return f / sigma


def miki_karakteristik(frekans, sigma: float,
                       rho0: float = sabitler.HAVA_YOGUNLUGU,
                       c0: float = sabitler.SES_HIZI) -> tuple[np.ndarray, np.ndarray]:
    """Miki modeline göre (Zc [Pa·s/m], kc [1/m]) döndürür; ikisi de karmaşık dizi."""
    X = _x_hesapla(frekans, sigma)
    omega = 2 * np.pi * np.asarray(frekans, dtype=float)

    a, b, n = _MIKI_Z
    Zc = rho0 * c0 * (1 + a * X ** -n - 1j * b * X ** -n)

    a, b, n = _MIKI_K
    kc = (omega / c0) * (1 + a * X ** -n - 1j * b * X ** -n)
    return Zc, kc


def delany_bazley_karakteristik(frekans, sigma: float,
                                rho0: float = sabitler.HAVA_YOGUNLUGU,
                                c0: float = sabitler.SES_HIZI) -> tuple[np.ndarray, np.ndarray]:
    """Delany-Bazley (1970). Yalnızca karşılaştırma/test için.

    Miki bu modeli düzeltmiştir; geçerli aralıkta ikisi yakın sonuç verir.
    """
    X = _x_hesapla(frekans, sigma)
    omega = 2 * np.pi * np.asarray(frekans, dtype=float)
    Zc = rho0 * c0 * (1 + 0.0571 * X ** -0.754 - 1j * 0.087 * X ** -0.732)
    kc = (omega / c0) * (1 + 0.0978 * X ** -0.700 - 1j * 0.189 * X ** -0.595)
    return Zc, kc


def kararli_tan(z) -> np.ndarray:
    """Karmaşık tan(z), taşmasız.

    Sönümlü dalgada Im(z) < 0 ve kalın/çok kayıplı katmanda |Im z| çok büyür;
    np.tan bu durumda sin/cos hesabında taşar (RuntimeWarning, NaN). Burada
        tan z = −j·(1 − e^{−2jz}) / (1 + e^{−2jz})
    kullanılır; Im(z) ≤ 0 için |e^{−2jz}| ≤ 1 olduğundan taşma olmaz.
    Im(z) > 0 için tan(z̄) = conj(tan z) eşitliği kullanılır.
    Limit: Im z → −∞ iken tan z → −j (yarı sonsuz katman: Zs → Zc).
    """
    z = np.asarray(z, dtype=complex)
    alt = z.imag <= 0
    w = np.where(alt, z, np.conj(z))
    with np.errstate(under="ignore"):     # e → 0 zararsızdır (tan → −j)
        e = np.exp(-2j * w)
    t = -1j * (1 - e) / (1 + e)
    return np.where(alt, t, np.conj(t))


def rijit_yuzey_empedansi(Zc, kc, kalinlik: float) -> np.ndarray:
    """Rijit duvara dayalı katmanın yüzey empedansı: Zs = −j·Zc·cot(kc·d)."""
    if kalinlik <= 0:
        raise ValueError("kalınlık pozitif olmalı")
    return -1j * Zc / kararli_tan(kc * kalinlik)


def yutma_katsayisi(Zs, rho0: float = sabitler.HAVA_YOGUNLUGU,
                    c0: float = sabitler.SES_HIZI) -> np.ndarray:
    """Dik gelişli ses yutma katsayısı α = 1 − |R|²."""
    Z0 = rho0 * c0
    R = (Zs - Z0) / (Zs + Z0)
    return 1.0 - np.abs(R) ** 2


def miki_gecerli_mi(frekans, sigma: float) -> np.ndarray:
    """Her frekans için 0,01 ≤ f/σ ≤ 1 koşulu sağlanıyor mu? (bool dizisi)"""
    X = _x_hesapla(frekans, sigma)
    return (X >= MIKI_X_MIN) & (X <= MIKI_X_MAX)


def miki_alfa_rijit(frekans, sigma: float, kalinlik: float) -> np.ndarray:
    """Kısayol: rijit duvara dayalı Miki katmanının α eğrisi."""
    Zc, kc = miki_karakteristik(frekans, sigma)
    return yutma_katsayisi(rijit_yuzey_empedansi(Zc, kc, kalinlik))