"""K ayarı testleri — sentetik ölçümlerle.

Gerçek ölçüm henüz yok. Strateji: K'nın "gerçek" değerini biz seçeriz,
modelle ölçüm üretiriz (isteğe bağlı gürültüyle) ve kalibrasyonun bu
değeri geri bulup bulmadığına bakarız. Bulamıyorsa kod hatalıdır.
"""

import numpy as np
import pytest

from talas_akustik import sabitler
from talas_akustik.akustik.tahmin import tahmin_et
from talas_akustik.girdiler import recete_olustur
from talas_akustik.kalibrasyon import KalibrasyonVerisi, amac_fonksiyonu, k_ayarla
from talas_akustik.kalibrasyon.k_ayari import yerel_minimumlar
from talas_akustik.kayit.olcum_kaydi import OlcumOzeti

F = np.array(sabitler.DEGERLENDIRME_BANTLARI, dtype=float)


@pytest.fixture
def receteler():
    r1, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    r2, _ = recete_olustur("R2", "sitrik_asit", 30, 400, 20, 1.5, 4, 50)
    return r1, r2


def sentetik(recete, K, yogunluk, kalinlik, gurultu=0.0, tohum=0):
    a = tahmin_et(recete, K=K, frekanslar=F, olculen_yogunluk=yogunluk, olculen_kalinlik=kalinlik).alfa
    a = a + np.random.default_rng(tohum).normal(0, gurultu, F.size)
    return KalibrasyonVerisi(recete, F, a, yogunluk, kalinlik)


def test_gurultusuz_veride_K_tam_bulunur(receteler):
    r1, r2 = receteler
    s = k_ayarla([sentetik(r1, 2500, 412, 0.0203), sentetik(r2, 2500, 395, 0.0198)])
    assert s.K == pytest.approx(2500, rel=1e-3)
    assert s.J == pytest.approx(0, abs=1e-10)
    assert not s.kenarda
    for h in s.recete_hatalari.values():
        assert h.omf == pytest.approx(0, abs=1e-4)


def test_gurultulu_veride_K_yakin_bulunur(receteler):
    r1, r2 = receteler
    s = k_ayarla([sentetik(r1, 2500, 412, 0.0203, 0.02, 1), sentetik(r2, 2500, 395, 0.0198, 0.02, 2)])
    assert s.K == pytest.approx(2500, rel=0.15)
    assert all(h.degerlendirme == "iyi" for h in s.recete_hatalari.values())


def test_olculen_degerler_kullanilir(receteler):
    # Ölçüm, hedeften farklı yoğunlukta üretildiyse K yine doğru bulunmalı;
    # hedef yoğunluk kullanılsaydı K yanlış çıkardı.
    r1, r2 = receteler
    s = k_ayarla([sentetik(r1, 2500, 460, 0.0210), sentetik(r2, 2500, 350, 0.0190)])
    assert s.K == pytest.approx(2500, rel=1e-3)


def test_iki_vadi_uyarisi(receteler):
    # Defter 9.1: J'nin yüksek σ kolunda ikinci bir minimumu var
    r1, r2 = receteler
    s = k_ayarla([sentetik(r1, 2500, 412, 0.0203), sentetik(r2, 2500, 395, 0.0198)])
    assert len(yerel_minimumlar(s.tarama_K, s.tarama_J)) == 2
    assert any("birden fazla yerel minimum" in u for u in s.uyarilar)


def test_gercek_K_yuksek_kolda_ise_o_bulunur(receteler):
    r1, r2 = receteler
    s = k_ayarla([sentetik(r1, 3e5, 412, 0.0203), sentetik(r2, 3e5, 395, 0.0198)])
    assert s.K == pytest.approx(3e5, rel=1e-2)


def test_dar_aralikta_kenar_uyarisi(receteler):
    # Rapor §4.5: minimum aralığın ucuna düşmemeli
    r1, r2 = receteler
    s = k_ayarla([sentetik(r1, 2500, 412, 0.0203), sentetik(r2, 2500, 395, 0.0198)], K_alt=50, K_ust=1000)
    assert s.kenarda
    assert any("ucunda" in u for u in s.uyarilar)


def test_minimum_aralik_disinda_iken_uyari(receteler):
    # Gerçek K = 300 000, aralık 100 000'de bitiyor: bulunan nokta iç yerel minimum,
    # kenarda değil; ama J üst uca doğru azaldığı için yine de uyarılmalı.
    r1, r2 = receteler
    s = k_ayarla([sentetik(r1, 3e5, 412, 0.0203), sentetik(r2, 3e5, 395, 0.0198)], K_ust=1e5)
    assert not s.kenarda
    assert any("hâlâ azalıyor" in u for u in s.uyarilar)


def test_esit_agirlik(receteler):
    # Bant sayısı farklı olsa da her reçete eşit ağırlık taşımalı
    r1, r2 = receteler
    v1 = sentetik(r1, 2500, 412, 0.0203)
    v2 = sentetik(r2, 2500, 395, 0.0198)
    v2_az = KalibrasyonVerisi(r2, F[:4], v2.olcum[:4] + 0.1, 395, 0.0198)   # 4 bant, sabit 0,1 hata
    J = amac_fonksiyonu(2500, [v1, v2_az])
    assert J == pytest.approx(0.5 * 0.1 ** 2, rel=1e-6)


def test_ozetten_yalnizca_kosul1(receteler):
    r1, _ = receteler
    from datetime import date
    oz = OlcumOzeti("R1", 2, F, np.full(10, 0.3), np.zeros(10), 3, 400, 0.02, date(2026, 12, 15), ())
    with pytest.raises(ValueError, match="Koşul 1"):
        KalibrasyonVerisi.ozetten(r1, oz)


def test_ozetten_yalnizca_degerlendirme_bantlari(receteler):
    r1, _ = receteler
    from datetime import date
    f = np.array([200, 250, 500, 2000, 2500], dtype=float)
    oz = OlcumOzeti("R1", 1, f, np.full(5, 0.3), np.zeros(5), 3, 400, 0.02, date(2026, 12, 15), ())
    v = KalibrasyonVerisi.ozetten(r1, oz)
    assert list(v.frekanslar) == [250, 500, 2000]


def test_ayni_recete_iki_kez_reddedilir(receteler):
    r1, _ = receteler
    v = sentetik(r1, 2500, 412, 0.0203)
    with pytest.raises(ValueError):
        k_ayarla([v, v])