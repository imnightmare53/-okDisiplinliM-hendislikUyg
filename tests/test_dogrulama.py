"""Hata ölçütleri, doğrulama ve adım 9 grafikleri testleri."""

from datetime import date

import matplotlib.pyplot as plt
import numpy as np
import pytest

from talas_akustik import sabitler
from talas_akustik.akustik.tahmin import tahmin_et
from talas_akustik.ciktilar.grafik import _etiket_yerlestir, dogrulama_grafigi, kalibrasyon_grafigi
from talas_akustik.girdiler import recete_olustur
from talas_akustik.kalibrasyon import KalibrasyonVerisi, dogrula, hata_ozeti, k_ayarla, omf, omf_degerlendir
from talas_akustik.kayit.olcum_kaydi import OlcumOzeti

F = np.array(sabitler.DEGERLENDIRME_BANTLARI, dtype=float)


# =============== Hata ölçütleri ===============

def test_omf_elle():
    # |0,1| + |−0,2| + |0| + |0,3| = 0,6 → 0,6 / 4 = 0,15
    assert omf([0.5, 0.3, 0.4, 0.9], [0.4, 0.5, 0.4, 0.6]) == pytest.approx(0.15)


@pytest.mark.parametrize("deger, beklenen", [
    (0.0, "iyi"), (0.099, "iyi"), (0.10, "kabul edilebilir"),
    (0.199, "kabul edilebilir"), (0.20, "yetersiz"), (0.5, "yetersiz"),
])
def test_omf_sinirlari(deger, beklenen):
    # Rapor: "0,1'in ALTINDAYSA iyi" → 0,10 tam değeri iyi değil
    assert omf_degerlendir(deger) == beklenen


def test_yanlilik_yonu():
    h = hata_ozeti([500, 1000], [0.6, 0.8], [0.5, 0.5])
    assert h.yanlilik == pytest.approx(0.2)           # fazla tahmin
    assert h.en_buyuk_fark == pytest.approx(0.3)
    assert h.en_buyuk_fark_frekansi == 1000
    assert "fazla" in h.ozet()


def test_boyut_uyusmazligi():
    with pytest.raises(ValueError):
        omf([0.1, 0.2], [0.1])


# =============== Doğrulama ===============

def _ozet(recete, K, yogunluk, kalinlik, kosul, gurultu=0.0):
    D = 0.0 if kosul == 1 else sabitler.KOSUL2_HAVA_BOSLUGU
    a = tahmin_et(recete, K=K, frekanslar=F, olculen_yogunluk=yogunluk,
                  olculen_kalinlik=kalinlik, hava_boslugu=D).alfa
    a = a + np.random.default_rng(7).normal(0, gurultu, F.size)
    return OlcumOzeti(recete.ad, kosul, F, a, np.full(F.size, 0.02), 3,
                      yogunluk, kalinlik, date(2026, 12, 15), ())


@pytest.fixture
def rd():
    recete, _ = recete_olustur("RD", "sitrik_asit", 20, 500, 20, 1.5, 4, 50)
    return recete


def test_dogru_K_ile_ayarli_tahmin_mukemmel(rd):
    d = dogrula(rd, _ozet(rd, 2500, 515, 0.0201, 1), K_ayarli=2500)
    assert d.ayarli_hata.omf == pytest.approx(0, abs=1e-10)
    assert d.ayarli_tahmin.olculen_degerler_mi
    assert d.ayarli_tahmin.yogunluk == 515


def test_kor_tahmin_hedef_degerler_ve_baslangic_K(rd):
    d = dogrula(rd, _ozet(rd, 2500, 515, 0.0201, 1), K_ayarli=2500)
    assert d.kor_tahmin.K == sabitler.K_BASLANGIC
    assert not d.kor_tahmin.olculen_degerler_mi
    assert d.kor_tahmin.yogunluk == 500
    assert d.kor_hata.omf > d.ayarli_hata.omf


def test_kosul2_bagimsiz_sinama(rd):
    d = dogrula(rd, _ozet(rd, 2500, 515, 0.0201, 1), 2500, _ozet(rd, 2500, 515, 0.0201, 2))
    assert d.kosul2["tahmin"].hava_boslugu == pytest.approx(0.030)
    assert d.kosul2["hata"].omf == pytest.approx(0, abs=1e-10)
    assert "Koşul 2" in d.ozet()


def test_kosul2_yanlis_vadiyi_ayirt_eder(rd):
    # Defter 9.1: J'nin ikinci vadisindeki K, Koşul 1'de doğru K'ya yakın hata verir;
    # Koşul 2'de ise hata belirgin biçimde büyür. Yanlış K, kalibrasyonun bulduğu
    # ikinci yerel minimumdan alınır (sabit bir sayı değil).
    from talas_akustik.kalibrasyon.k_ayari import yerel_minimumlar
    kal = k_ayarla([KalibrasyonVerisi.ozetten(rd, _ozet(rd, 2500, 515, 0.0201, 1))])
    yerel = yerel_minimumlar(kal.tarama_K, kal.tarama_J)
    assert len(yerel) == 2
    K_yanlis = yerel[1][0]

    o1, o2 = _ozet(rd, 2500, 515, 0.0201, 1), _ozet(rd, 2500, 515, 0.0201, 2)
    dogru = dogrula(rd, o1, 2500, o2)
    yanlis = dogrula(rd, o1, K_yanlis, o2)
    assert dogru.kosul2["hata"].omf < 0.01
    assert yanlis.kosul2["hata"].omf > 3 * yanlis.ayarli_hata.omf    # Koşul 2 ayrımı çok daha net


def test_kosul_ve_recete_kontrolu(rd):
    with pytest.raises(ValueError, match="Koşul 1"):
        dogrula(rd, _ozet(rd, 2500, 515, 0.0201, 2), 2500)
    r1, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    with pytest.raises(ValueError, match="eşleşmiyor"):
        dogrula(rd, _ozet(r1, 2500, 400, 0.02, 1), 2500)


def test_uctan_uca_kalibrasyon_ve_dogrulama(rd):
    r1, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    r2, _ = recete_olustur("R2", "sitrik_asit", 30, 400, 20, 1.5, 4, 50)
    kal = k_ayarla([KalibrasyonVerisi.ozetten(r1, _ozet(r1, 2500, 412, 0.0203, 1, 0.02)),
                    KalibrasyonVerisi.ozetten(r2, _ozet(r2, 2500, 395, 0.0198, 1, 0.02))])
    d = dogrula(rd, _ozet(rd, 2500, 515, 0.0201, 1, 0.02), kal.K)
    assert d.ayarli_hata.degerlendirme == "iyi"


# =============== Grafikler ===============

def test_dogrulama_ve_kalibrasyon_grafikleri(rd, tmp_path):
    r1, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    kal = k_ayarla([KalibrasyonVerisi.ozetten(r1, _ozet(r1, 2500, 412, 0.0203, 1))])
    d = dogrula(rd, _ozet(rd, 2500, 515, 0.0201, 1), kal.K)
    plt.close(dogrulama_grafigi(d, tmp_path / "d.png"))
    plt.close(kalibrasyon_grafigi(kal, tmp_path / "k.png"))
    assert (tmp_path / "d.png").exists() and (tmp_path / "k.png").exists()


def test_etiketler_ust_uste_binmez():
    yerlesim = _etiket_yerlestir([("a", 1, 0.50), ("b", 1, 0.49), ("c", 1, 0.10)], ara=0.045)
    y = sorted(e[2] for e in yerlesim)
    assert all(y2 - y1 >= 0.045 - 1e-12 for y1, y2 in zip(y, y[1:]))