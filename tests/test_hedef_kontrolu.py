import numpy as np
import pytest

from talas_akustik import sabitler
from talas_akustik.akustik.tahmin import tahmin_et
from talas_akustik.ciktilar.hedef_kontrolu import hedef_kontrolu, tahmin_hedef_kontrolu
from talas_akustik.girdiler import recete_olustur

F = np.array(sabitler.DEGERLENDIRME_BANTLARI, dtype=float)   # 10 bant; 500–2000 Hz arası 7 bant


def test_yalnizca_hedef_bandi_ortalamaya_girer():
    # 250–400 Hz çok yüksek olsa da ortalamaya girmemeli
    alfa = np.array([1.0, 1.0, 1.0] + [0.4] * 7)
    k = hedef_kontrolu(F, alfa)
    assert k.frekanslar == (500, 630, 800, 1000, 1250, 1600, 2000)
    assert k.ortalama == pytest.approx(0.4)
    assert not k.ortalama_gecti


def test_ortalama_gecer_ama_her_bant_gecmez():
    # Defter 6.3: iki okuma farklı sonuç verebilir
    alfa = np.array([0, 0, 0, 0.25, 0.35, 0.5, 0.6, 0.7, 0.8, 0.8])
    k = hedef_kontrolu(F, alfa)
    assert k.ortalama == pytest.approx(4.0 / 7)
    assert k.ortalama_gecti
    assert not k.tum_bantlar_gecti
    assert k.gecemeyen_bantlar == (500, 630)


def test_sinir_degeri_gecer():
    k = hedef_kontrolu(F, np.full(10, 0.50))
    assert k.ortalama_gecti and k.tum_bantlar_gecti


def test_olcum_icin_model_gecerliligi_yok():
    assert hedef_kontrolu(F, np.full(10, 0.6)).model_gecerli is None


def test_tahminde_miki_gecerliligi_raporlanir():
    recete, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    kor = tahmin_hedef_kontrolu(tahmin_et(recete))
    assert kor.model_gecerli is False
    assert "Miki" in kor.ozet()
    ayarli = tahmin_hedef_kontrolu(tahmin_et(recete, K=5000))
    assert ayarli.model_gecerli is True


def test_defter_6_1_degerleri():
    recete, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    k1 = tahmin_hedef_kontrolu(tahmin_et(recete, K=5000))
    k2 = tahmin_hedef_kontrolu(tahmin_et(recete, K=5000, hava_boslugu=0.030))
    assert k1.ortalama == pytest.approx(0.24, abs=0.01) and not k1.ortalama_gecti
    assert k2.ortalama == pytest.approx(0.59, abs=0.01) and k2.ortalama_gecti


def test_ozet_turkce_ondalik():
    assert "0,50" in hedef_kontrolu(F, np.full(10, 0.6)).ozet()


def test_uc_frekans_eksikse_hata():
    f = np.array([630, 800, 1000, 1250, 1600], dtype=float)   # 500 ve 2000 yok
    with pytest.raises(ValueError):
        hedef_kontrolu(f, np.full(5, 0.6))


def test_boyut_uyusmazligi():
    with pytest.raises(ValueError):
        hedef_kontrolu(F, np.zeros(9))


def test_resmi_hedef_kosul2():
    # Defter 6.2 kararı: resmî hedef Koşul 2; Koşul 1 bilgi amaçlı
    recete, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    k1 = tahmin_hedef_kontrolu(tahmin_et(recete, K=5000))
    k2 = tahmin_hedef_kontrolu(tahmin_et(recete, K=5000, hava_boslugu=0.030))
    assert k1.resmi_kosul is False and "Bilgi amaçlı" in k1.ozet() and "Koşul 2" in k1.ozet()
    assert k2.resmi_kosul is True and k2.ozet().startswith("Resmî hedef")
    assert hedef_kontrolu(F, np.full(10, 0.6)).resmi_kosul is None     # ölçüm: montaj bilinmiyor