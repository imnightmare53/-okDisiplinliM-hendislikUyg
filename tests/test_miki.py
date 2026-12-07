"""Miki modeli testleri.

Doğrulama stratejisi (yayımlanmış sayısal tablo bulunamadığı için üç bağımsız yol):
  1. Bağımsız skaler hesap: aynı formüller cmath ile, numpy kullanmadan.
  2. Delany-Bazley ile karşılaştırma: Miki bu modelin düzeltmesidir;
     geçerli aralıkta iki model yakın sonuç vermelidir.
  3. Fiziksel sınır durumları: pasiflik, sonsuz kalın katman, α ∈ [0, 1].
Literatürden ölçülmüş bir eğriyle karşılaştırma: docs/defter.md 5.1.

Referans nokta (elle/cmath): f = 1000 Hz, σ = 10 000 Pa·s/m², d = 50 mm
    X  = 0,1
    Zc ≈ 536,99 − 189,65j  Pa·s/m
    kc ≈ 26,611 − 12,132j  1/m
    Zs ≈ 270,77 − 198,36j  Pa·s/m
    α  ≈ 0,8824
"""

import cmath
import math

import numpy as np
import pytest

from talas_akustik import sabitler
from talas_akustik.akustik.miki import (
    delany_bazley_karakteristik,
    miki_alfa_rijit,
    miki_gecerli_mi,
    miki_karakteristik,
    rijit_yuzey_empedansi,
    yutma_katsayisi,
)

BANTLAR = np.array(sabitler.DEGERLENDIRME_BANTLARI, dtype=float)
Z0 = sabitler.HAVA_YOGUNLUGU * sabitler.SES_HIZI


# ---------- 1. Bağımsız skaler hesap ----------

def _skaler_miki_alfa(f, sigma, d):
    r0, c0 = sabitler.HAVA_YOGUNLUGU, sabitler.SES_HIZI
    X = f / sigma
    Zc = r0 * c0 * (1 + 0.0699 * X ** -0.632 - 1j * 0.1071 * X ** -0.632)
    k = 2 * math.pi * f / c0 * (1 + 0.1093 * X ** -0.618 - 1j * 0.1597 * X ** -0.618)
    Zs = -1j * Zc * cmath.cos(k * d) / cmath.sin(k * d)
    R = (Zs - r0 * c0) / (Zs + r0 * c0)
    return Zc, k, Zs, 1 - abs(R) ** 2


def test_referans_nokta():
    Zc, kc = miki_karakteristik(1000.0, 1e4)
    Zs = rijit_yuzey_empedansi(Zc, kc, 0.05)
    assert complex(Zc) == pytest.approx(536.99 - 189.65j, abs=0.01)
    assert complex(kc) == pytest.approx(26.611 - 12.132j, abs=0.001)
    assert complex(Zs) == pytest.approx(270.77 - 198.36j, abs=0.01)
    assert float(yutma_katsayisi(Zs)) == pytest.approx(0.8824, abs=1e-4)


@pytest.mark.parametrize("sigma, d", [(5e3, 0.02), (2e4, 0.05), (1e5, 0.02), (300.0, 0.02)])
def test_numpy_ve_skaler_ayni_sonucu_verir(sigma, d):
    beklenen = [_skaler_miki_alfa(f, sigma, d)[3] for f in BANTLAR]
    assert miki_alfa_rijit(BANTLAR, sigma, d) == pytest.approx(beklenen, rel=1e-10)


# ---------- 2. Delany-Bazley ile karşılaştırma ----------

def test_gecerli_aralikta_delany_bazley_ile_yakin():
    sigma, d = 1e4, 0.05     # X = 0,025–0,2 → iki model için de geçerli
    Zm, km = miki_karakteristik(BANTLAR, sigma)
    Zd, kd = delany_bazley_karakteristik(BANTLAR, sigma)
    a_miki = yutma_katsayisi(rijit_yuzey_empedansi(Zm, km, d))
    a_db = yutma_katsayisi(rijit_yuzey_empedansi(Zd, kd, d))
    assert np.max(np.abs(a_miki - a_db)) < 0.06


# ---------- 3. Fiziksel sınır durumları ----------

def test_pasiflik_genis_X_araliginda():
    # Miki'nin Delany-Bazley'e üstünlüğü: Re(Zc) > 0 her X'te (pasif malzeme).
    # Sönüm: e^{+jωt} kuralında Im(kc) < 0.
    X = np.logspace(-3, 1, 200)
    Zc, kc = miki_karakteristik(X * 1e4, 1e4)
    assert np.all(Zc.real > 0)
    assert np.all(kc.imag < 0)


def test_rijit_katmanin_yuzey_direnci_pozitif():
    Zc, kc = miki_karakteristik(BANTLAR, 2e4)
    assert np.all(rijit_yuzey_empedansi(Zc, kc, 0.02).real > 0)


def test_sonsuz_kalin_katmanda_zs_zc_ye_esit():
    # Dalga arkaya ulaşmadan sönerse duvarı "görmez": Zs → Zc
    Zc, kc = miki_karakteristik(BANTLAR, 5e4)
    Zs = rijit_yuzey_empedansi(Zc, kc, 5.0)
    assert Zs == pytest.approx(Zc, rel=1e-6)


@pytest.mark.parametrize("sigma", [1e2, 1e3, 1e4, 1e5, 1e6])
@pytest.mark.parametrize("d", [0.005, 0.02, 0.1])
def test_alfa_sifir_ile_bir_arasinda(sigma, d):
    a = miki_alfa_rijit(BANTLAR, sigma, d)
    assert np.all(a >= 0) and np.all(a <= 1)


def test_kalin_katman_dusuk_frekansta_daha_iyi_yutar():
    ince = miki_alfa_rijit(250.0, 2e4, 0.02)
    kalin = miki_alfa_rijit(250.0, 2e4, 0.05)
    assert kalin > ince


def test_yansitici_yuzey():
    # Empedans çok büyükse ses yansır: α → 0
    assert float(yutma_katsayisi(1e9 + 0j)) == pytest.approx(0, abs=1e-5)
    # Havayla aynı empedans: yansıma yok, α = 1
    assert float(yutma_katsayisi(Z0 + 0j)) == pytest.approx(1.0)


# ---------- Geçerlilik ve hatalar ----------

def test_gecerlilik_maskesi():
    gecerli = miki_gecerli_mi(BANTLAR, 1000.0)    # X = 0,25–2
    assert list(gecerli) == [True] * 7 + [False] * 3   # 1250 Hz ve üstü X > 1


@pytest.mark.parametrize("f, sigma", [(0.0, 1e4), (-100.0, 1e4), (1000.0, 0.0)])
def test_gecersiz_girdi(f, sigma):
    with pytest.raises(ValueError):
        miki_karakteristik(f, sigma)


def test_gecersiz_kalinlik():
    Zc, kc = miki_karakteristik(1000.0, 1e4)
    with pytest.raises(ValueError):
        rijit_yuzey_empedansi(Zc, kc, 0.0)