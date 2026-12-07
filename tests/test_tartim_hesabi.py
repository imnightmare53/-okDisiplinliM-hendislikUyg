"""Tartım hesabı testleri.

Tamamlanma ölçütü: Rapor §4.3 örneği
    ρ = 400 kg/m³, b = 0,20, u = 0,04, c = 0,50, 300 × 300 × 20 mm
    → toplam kuru katı 720 g, kuru talaş 600 g, bağlayıcı 120 g,
      tartılacak talaş 624 g, çözelti 240 g.
"""

import pytest

from talas_akustik.ciktilar.tartim_listesi import tartim_listesi_metni, tartim_listesi_sozluk
from talas_akustik.girdiler import recete_olustur
from talas_akustik.tartim import recete_tartimi, tartim_hesapla


@pytest.fixture
def r1():
    recete, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    return recete


def test_rapor_ornegi(r1):
    t = recete_tartimi(r1)
    assert t.hacim == pytest.approx(0.0018)
    assert t.toplam_kuru_kati == pytest.approx(0.720)
    assert t.kuru_talas == pytest.approx(0.600)
    assert t.kuru_baglayici == pytest.approx(0.120)
    assert t.tartilacak_talas == pytest.approx(0.624)
    assert t.tartilacak_cozelti == pytest.approx(0.240)


def test_su_miktarlari(r1):
    t = recete_tartimi(r1)
    assert t.talastaki_su == pytest.approx(0.024)    # 600 g × 0,04
    assert t.cozeltideki_su == pytest.approx(0.120)  # 240 − 120


def test_kutle_korunumu(r1):
    # Tartılan her şey = kuru katı + su
    t = recete_tartimi(r1)
    toplam_tartim = t.tartilacak_talas + t.tartilacak_cozelti
    assert toplam_tartim == pytest.approx(t.toplam_kuru_kati + t.talastaki_su + t.cozeltideki_su)


def test_kayip_payi_iki_tartimi_da_ayni_oranda_arttirir(r1):
    t0 = recete_tartimi(r1)
    t5 = recete_tartimi(r1, kayip_payi=0.05)
    assert t5.tartilacak_talas == pytest.approx(t0.tartilacak_talas * 1.05)
    assert t5.tartilacak_cozelti == pytest.approx(t0.tartilacak_cozelti * 1.05)


def test_toz_baglayici_c_bir():
    # c = 1 → çözelti yok, bağlayıcı katı olarak tartılır.
    t = tartim_hesapla(400, 0.20, 0.04, 1.0, 0.020)
    assert t.tartilacak_cozelti == pytest.approx(t.kuru_baglayici)
    assert t.cozeltideki_su == pytest.approx(0.0)


def test_kucuk_deneme_levhasi(r1):
    # Rapor §4.1: ön denemelerde küçük levhalar. 150 × 150 mm → kütle 1/4.
    buyuk = recete_tartimi(r1)
    kucuk = recete_tartimi(r1, en=0.15, boy=0.15)
    assert kucuk.tartilacak_talas == pytest.approx(buyuk.tartilacak_talas / 4)


def test_gecersiz_parametreler():
    with pytest.raises(ValueError):
        tartim_hesapla(400, 0.20, 0.04, 0.50, 0.020, kayip_payi=-0.1)
    with pytest.raises(ValueError):
        tartim_hesapla(400, 0.20, 0.04, 0.50, 0.020, en=0)


def test_tartim_listesi_gram_olarak(r1):
    t = recete_tartimi(r1)
    metin = tartim_listesi_metni(r1, t)
    assert "624.00 g" in metin
    assert "240.00 g" in metin
    sozluk = tartim_listesi_sozluk(r1, t)
    assert sozluk["tartilacak_talas_g"] == 624.0
    assert sozluk["tartilacak_cozelti_g"] == 240.0