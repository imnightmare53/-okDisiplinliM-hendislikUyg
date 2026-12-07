"""Hava akış direnci testleri.

Elle hesap (R1: φ = 0,737738, d = 1,5 mm, K = 180, η = 1,81e-5 Pa·s):
    (1 − φ)² = 0,068781
    φ³       = 0,401519
    d²       = 2,25e-6 m²
    σ = 180 · 1,81e-5 · 0,068781 / (0,401519 · 2,25e-6) ≈ 248,0 Pa·s/m²
"""

import pytest

from talas_akustik.akustik.akis_direnci import (
    akis_direnci_hesapla,
    k_duyarliligi,
    miki_gecerli_frekans_araligi,
    recete_akis_direnci,
)
from talas_akustik.akustik.gozeneklilik import recete_gozenekliligi
from talas_akustik.girdiler import recete_olustur

PHI_R1 = 0.737738
D = 1.5e-3


def test_elle_hesap_R1():
    assert akis_direnci_hesapla(PHI_R1, D) == pytest.approx(248.0, abs=0.1)


def test_receteden_zincir():
    recete, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    gozenek = recete_gozenekliligi(recete)
    assert recete_akis_direnci(recete, gozenek) == pytest.approx(248.0, abs=0.1)


def test_K_ile_dogrusal():
    s1 = akis_direnci_hesapla(PHI_R1, D, K=180)
    s2 = akis_direnci_hesapla(PHI_R1, D, K=360)
    assert s2 == pytest.approx(2 * s1)


def test_tane_boyutunun_karesiyle_ters_orantili():
    s1 = akis_direnci_hesapla(PHI_R1, 1.0e-3)
    s2 = akis_direnci_hesapla(PHI_R1, 2.0e-3)
    assert s1 == pytest.approx(4 * s2)


def test_gozeneklilik_azalinca_direnc_artar():
    # RD (φ = 0,672) R1'den (φ = 0,738) daha yoğun → σ yaklaşık 2 katı
    s_r1 = akis_direnci_hesapla(PHI_R1, D)
    s_rd = akis_direnci_hesapla(0.672172, D)
    assert s_rd > s_r1
    assert s_rd / s_r1 == pytest.approx(2.07, abs=0.01)


def test_mm_ile_girilen_tane_boyutu_cok_farkli_sonuc_verir():
    # Birim hatası uyarısı: d = 1,5 (m sanılan mm) → σ 10⁶ kat küçük çıkar.
    # Bu yüzden d yalnızca Recete üzerinden (SI) gelmeli.
    assert akis_direnci_hesapla(PHI_R1, 1.5) == pytest.approx(akis_direnci_hesapla(PHI_R1, D) * 1e-6)


@pytest.mark.parametrize("phi, d, K", [(0.0, D, 180), (1.0, D, 180), (PHI_R1, 0.0, 180), (PHI_R1, D, 0.0)])
def test_gecersiz_girdiler(phi, d, K):
    with pytest.raises(ValueError):
        akis_direnci_hesapla(phi, d, K)


def test_miki_gecerlilik_araligi():
    f_min, f_max = miki_gecerli_frekans_araligi(248.0)
    assert f_min == pytest.approx(2.48)
    assert f_max == pytest.approx(248.0)


def test_k_duyarliligi():
    sonuc = k_duyarliligi(PHI_R1, D, [180, 360, 720])
    assert [k for k, _ in sonuc] == [180, 360, 720]
    sigmalar = [s for _, s in sonuc]
    assert sigmalar == sorted(sigmalar)
    assert sigmalar[2] == pytest.approx(4 * sigmalar[0])