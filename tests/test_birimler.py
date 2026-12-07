import pytest

from talas_akustik.girdiler import birimler


def test_mm_m():
    assert birimler.mm_den_m(20) == pytest.approx(0.020)
    assert birimler.m_den_mm(0.030) == pytest.approx(30)


def test_yuzde_oran():
    assert birimler.yuzde_den_oran(20) == pytest.approx(0.20)
    assert birimler.oran_dan_yuzde(0.04) == pytest.approx(4)


def test_yogunluk():
    assert birimler.gcm3_den_kgm3(0.40) == pytest.approx(400)
    assert birimler.kgm3_den_gcm3(1500) == pytest.approx(1.5)


def test_kutle():
    assert birimler.kg_dan_g(0.624) == pytest.approx(624)
    assert birimler.g_dan_kg(240) == pytest.approx(0.240)


@pytest.mark.parametrize("deger", [0.0, 1.0, 17.3, 1e-4])
def test_gidis_donus_degeri_korur(deger):
    assert birimler.m_den_mm(birimler.mm_den_m(deger)) == pytest.approx(deger)
    assert birimler.oran_dan_yuzde(birimler.yuzde_den_oran(deger)) == pytest.approx(deger)
    assert birimler.kgm3_den_gcm3(birimler.gcm3_den_kgm3(deger)) == pytest.approx(deger)
    assert birimler.g_dan_kg(birimler.kg_dan_g(deger)) == pytest.approx(deger)