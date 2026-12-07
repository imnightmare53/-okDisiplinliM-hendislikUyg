"""Gözeneklilik modülü testleri.

Tamamlanma ölçütü: elle hesaplanmış örneklerle uyuşuyor.
Elle hesaplar (ρ_t = 1500, ρ_b = 1665 kg/m³, sitrik asit):

R1: ρ = 400, b = 0.20
    w_t = 1/1.20 = 0.833333      w_b = 0.20/1.20 = 0.166667
    w_t/ρ_t = 5.55556e-4         w_b/ρ_b = 1.00100e-4
    toplam  = 6.55656e-4  →  ρ_s = 1525.19 kg/m³
    φ = 1 − 400 · 6.55656e-4 = 0.737738

R2: ρ = 400, b = 0.30  →  φ = 0.739432
RD: ρ = 500, b = 0.20  →  φ = 0.672172
Bağlayıcısız: ρ = 300, b = 0  →  φ = 1 − 300/1500 = 0.80
"""

import pytest

from talas_akustik.akustik.gozeneklilik import (
    GozeneklilikHatasi,
    gozeneklilik_hesapla,
    kati_yogunlugu,
    kutle_paylari,
    recete_gozenekliligi,
)
from talas_akustik.girdiler import recete_olustur

RHO_SITRIK = 1665.0


def test_kutle_paylari_rapor_ornegi():
    # Rapor §4.2: "b = %20, toplam kuru katı içindeki bağlayıcı payı ≈ %16,7"
    w_t, w_b = kutle_paylari(0.20)
    assert w_b == pytest.approx(0.1667, abs=1e-4)
    assert w_t + w_b == pytest.approx(1.0)


def test_kati_yogunlugu_R1():
    assert kati_yogunlugu(0.20, RHO_SITRIK) == pytest.approx(1525.19, abs=0.01)


@pytest.mark.parametrize("yogunluk, b, beklenen_phi", [
    (400, 0.20, 0.737738),   # R1
    (400, 0.30, 0.739432),   # R2
    (500, 0.20, 0.672172),   # RD
])
def test_elle_hesaplanmis_ornekler(yogunluk, b, beklenen_phi):
    sonuc = gozeneklilik_hesapla(yogunluk, b, RHO_SITRIK)
    assert sonuc.gozeneklilik == pytest.approx(beklenen_phi, abs=1e-6)
    assert sonuc.kati_hacim_orani == pytest.approx(1 - beklenen_phi, abs=1e-6)


def test_bagliyicisiz_sinir_durumu():
    # b = 0 ise formül φ = 1 − ρ/ρ_t'ye indirgenmeli.
    sonuc = gozeneklilik_hesapla(300, 0.0, RHO_SITRIK)
    assert sonuc.gozeneklilik == pytest.approx(0.80)


def test_yogunluk_artinca_gozeneklilik_azalir():
    phi = [gozeneklilik_hesapla(r, 0.20, RHO_SITRIK).gozeneklilik for r in (200, 300, 400, 500, 600)]
    assert phi == sorted(phi, reverse=True)


def test_kati_yogunlugundan_yogun_levha_reddedilir():
    with pytest.raises(GozeneklilikHatasi):
        gozeneklilik_hesapla(1600, 0.20, RHO_SITRIK)


def test_receteden_hedef_yogunlukla():
    recete, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    assert recete_gozenekliligi(recete).gozeneklilik == pytest.approx(0.737738, abs=1e-6)


def test_receteden_olculen_yogunlukla():
    # Kalibrasyonda hedef değil ölçülen kuru yoğunluk kullanılır (Rapor §4.5).
    recete, _ = recete_olustur("RD", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    sonuc = recete_gozenekliligi(recete, olculen_yogunluk=500)
    assert sonuc.yogunluk == 500
    assert sonuc.gozeneklilik == pytest.approx(0.672172, abs=1e-6)


def test_pva_farkli_kati_yogunlugu_verir():
    sitrik, _ = recete_olustur("A", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    pva, _ = recete_olustur("B", "pva", 20, 400, 20, 1.5, 4, 50)
    assert recete_gozenekliligi(sitrik).kati_yogunlugu != recete_gozenekliligi(pva).kati_yogunlugu