"""Montaj ve tam tahmin zinciri testleri.

Tamamlanma ölçütü: D = 0 ise sonuç rijit duvar sonucuyla aynı.
Ek olarak "empedansı taşıma" formülü iki bağımsız tutarlılık testiyle sınanır:
  - Havadan yapılmış panel + hava boşluğu = tek bir kalın hava katmanı
  - Bir katmanı ikiye bölmek sonucu değiştirmemeli
"""

import numpy as np
import pytest

from talas_akustik import sabitler
from talas_akustik.akustik.miki import miki_karakteristik, rijit_yuzey_empedansi, yutma_katsayisi
from talas_akustik.akustik.montaj import (
    hava_boslugu_empedansi,
    katman_yuzey_empedansi,
    montajli_yuzey_empedansi,
)
from talas_akustik.akustik.tahmin import tahmin_et
from talas_akustik.girdiler import recete_olustur

F = np.array(sabitler.DEGERLENDIRME_BANTLARI, dtype=float)
Z0 = sabitler.HAVA_YOGUNLUGU * sabitler.SES_HIZI
K0 = 2 * np.pi * F / sabitler.SES_HIZI


# ---------- Montaj formülleri ----------

def test_bosluk_sifirsa_rijit_ile_ayni():
    Zc, kc = miki_karakteristik(F, 2e4)
    assert montajli_yuzey_empedansi(F, Zc, kc, 0.02, 0.0) == pytest.approx(
        rijit_yuzey_empedansi(Zc, kc, 0.02))


def test_cok_kucuk_bosluk_rijite_yaklasir():
    Zc, kc = miki_karakteristik(F, 2e4)
    a_rijit = yutma_katsayisi(rijit_yuzey_empedansi(Zc, kc, 0.02))
    a_kucuk = yutma_katsayisi(montajli_yuzey_empedansi(F, Zc, kc, 0.02, 1e-7))
    assert a_kucuk == pytest.approx(a_rijit, abs=1e-4)


def test_arka_empedans_sonsuzsa_rijit_formule_iner():
    Zc, kc = miki_karakteristik(F, 2e4)
    assert katman_yuzey_empedansi(Zc, kc, 0.02, 1e15) == pytest.approx(
        rijit_yuzey_empedansi(Zc, kc, 0.02), rel=1e-6)


def test_hava_panel_arti_bosluk_tek_hava_katmani_gibi():
    # "Panel" havadan olsaydı: d = 20 mm hava + D = 30 mm hava = 50 mm hava
    Zs = katman_yuzey_empedansi(Z0, K0, 0.020, hava_boslugu_empedansi(F, 0.030))
    beklenen = -1j * Z0 / np.tan(K0 * 0.050)
    assert Zs == pytest.approx(beklenen, rel=1e-9)


def test_katmani_ikiye_bolmek_sonucu_degistirmez():
    Zc, kc = miki_karakteristik(F, 2e4)
    tek = rijit_yuzey_empedansi(Zc, kc, 0.030)
    arka = rijit_yuzey_empedansi(Zc, kc, 0.010)
    iki_parca = katman_yuzey_empedansi(Zc, kc, 0.020, arka)
    assert iki_parca == pytest.approx(tek, rel=1e-9)


def test_bos_hava_boslugu_ses_yutmaz():
    # Kayıpsız hava boşluğunun empedansı saf sanal → α = 0
    assert yutma_katsayisi(hava_boslugu_empedansi(F, 0.03)) == pytest.approx(np.zeros_like(F), abs=1e-12)


@pytest.mark.parametrize("sigma", [1e3, 1e4, 1e5])
@pytest.mark.parametrize("D", [0.01, 0.03, 0.1])
def test_alfa_sinirlar_icinde(sigma, D):
    Zc, kc = miki_karakteristik(F, sigma)
    a = yutma_katsayisi(montajli_yuzey_empedansi(F, Zc, kc, 0.02, D))
    assert np.all(a >= 0) and np.all(a <= 1)


def test_hava_boslugu_dusuk_frekans_yutmayi_arttirir():
    Zc, kc = miki_karakteristik(F, 2e4)
    a_rijit = yutma_katsayisi(montajli_yuzey_empedansi(F, Zc, kc, 0.02, 0.0))
    a_bosluk = yutma_katsayisi(montajli_yuzey_empedansi(F, Zc, kc, 0.02, 0.03))
    assert np.all(a_bosluk[:4] > a_rijit[:4])     # 250–500 Hz


def test_gecersiz_bosluk():
    Zc, kc = miki_karakteristik(F, 2e4)
    with pytest.raises(ValueError):
        montajli_yuzey_empedansi(F, Zc, kc, 0.02, -0.01)
    with pytest.raises(ValueError):
        hava_boslugu_empedansi(F, 0.0)


# ---------- Tam zincir: tahmin_et ----------

@pytest.fixture
def r1():
    recete, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    return recete


def test_kor_tahmin_zincir_degerleri(r1):
    t = tahmin_et(r1)
    assert t.K == sabitler.K_BASLANGIC
    assert t.yogunluk == 400
    assert t.kalinlik == pytest.approx(0.020)
    assert t.hava_boslugu == 0.0
    assert not t.olculen_degerler_mi
    assert t.gozenek.gozeneklilik == pytest.approx(0.737738, abs=1e-6)
    assert t.sigma == pytest.approx(248.0, abs=0.1)
    assert t.frekanslar.shape == t.alfa.shape == (10,)


def test_zincir_alt_modullerle_tutarli(r1):
    t = tahmin_et(r1, K=1800)
    Zc, kc = miki_karakteristik(t.frekanslar, t.sigma)
    assert t.alfa == pytest.approx(yutma_katsayisi(rijit_yuzey_empedansi(Zc, kc, 0.02)))


def test_kor_tahmin_gecerlilik_uyarisi(r1):
    # Defter 4.1: K = 180'de hiçbir bant Miki aralığında değil
    t = tahmin_et(r1)
    assert t.gecerli_bant_sayisi == 0
    assert any("geçerlilik" in u for u in t.uyarilar)


def test_K_1800de_tum_bantlar_gecerli(r1):
    t = tahmin_et(r1, K=1800)
    assert t.gecerli_bant_sayisi == 10
    assert t.uyarilar == ()


def test_olculen_degerler_kullanilir(r1):
    t = tahmin_et(r1, olculen_yogunluk=420.0, olculen_kalinlik=0.0205)
    assert t.olculen_degerler_mi
    assert t.yogunluk == 420.0
    assert t.kalinlik == pytest.approx(0.0205)


def test_kosul2_hava_boslugu_ezilebilir(r1):
    k1 = tahmin_et(r1, K=1800)
    k2 = tahmin_et(r1, K=1800, hava_boslugu=sabitler.KOSUL2_HAVA_BOSLUGU)
    assert k2.hava_boslugu == pytest.approx(0.030)
    assert not np.allclose(k1.alfa, k2.alfa)
    assert k1.sigma == k2.sigma          # malzeme aynı, yalnızca montaj farklı