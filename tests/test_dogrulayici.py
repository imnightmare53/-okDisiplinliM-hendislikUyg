import dataclasses
import math

import pytest

from talas_akustik.girdiler import GecersizGirdiHatasi, Recete, baglayici_yogunlugu, dogrula, recete_olustur

# Rapor §4.3 tartım örneğindeki reçete (laboratuvar birimleriyle)
ORNEK = dict(
    ad="R1", baglayici_turu="sitrik_asit", baglayici_yuzde=20, hedef_yogunluk_kgm3=400,
    kalinlik_mm=20, tane_boyutu_mm=1.5, talas_nemi_yuzde=4, cozelti_yuzde=50,
)


def gecerli_recete() -> Recete:
    recete, _ = recete_olustur(**ORNEK)
    return recete


# ---------- Geçerli reçete ----------

def test_rapor_ornegi_gecerli_ve_si_birimine_cevriliyor():
    recete, uyarilar = recete_olustur(**ORNEK)
    assert recete.baglayici_orani == pytest.approx(0.20)
    assert recete.hedef_yogunluk == pytest.approx(400)
    assert recete.kalinlik == pytest.approx(0.020)
    assert recete.tane_boyutu == pytest.approx(0.0015)
    assert recete.talas_nemi == pytest.approx(0.04)
    assert recete.cozelti_orani == pytest.approx(0.50)
    assert uyarilar == []


def test_hava_boslugu_girilmezse_rijit_duvar():
    recete = gecerli_recete()
    assert recete.hava_boslugu == 0.0
    assert recete.rijit_duvara_montaj


def test_kosul2_hava_boslugu():
    recete, _ = recete_olustur(**ORNEK, hava_boslugu_mm=30)
    assert recete.hava_boslugu == pytest.approx(0.030)
    assert not recete.rijit_duvara_montaj


def test_recete_degistirilemez():
    with pytest.raises(dataclasses.FrozenInstanceError):
        gecerli_recete().hedef_yogunluk = 300


def test_baglayici_yogunluklari_okunuyor():
    assert baglayici_yogunlugu("sitrik_asit") > 1000
    assert baglayici_yogunlugu("pva") > 1000
    with pytest.raises(KeyError):
        baglayici_yogunlugu("ure_formaldehit")


# ---------- Geçersiz değerler reddediliyor ----------

@pytest.mark.parametrize("alan, deger", [
    ("baglayici_orani", 0.0),
    ("baglayici_orani", -0.1),
    ("baglayici_orani", 1.5),
    ("hedef_yogunluk", 0.0),
    ("hedef_yogunluk", 1500.0),      # boşluksuz katı: gözeneklilik 0 olur
    ("kalinlik", 0.0),
    ("kalinlik", 20.0),              # mm yerine m olarak girilmiş 20
    ("tane_boyutu", -0.001),
    ("tane_boyutu", 0.030),          # levhadan kalın tane
    ("hava_boslugu", -0.01),
    ("talas_nemi", -0.01),
    ("talas_nemi", 1.0),
    ("cozelti_orani", 0.0),
    ("cozelti_orani", 1.2),
    ("baglayici_turu", "ure_formaldehit"),
    ("ad", "  "),
])
def test_gecersiz_deger_reddedilir(alan, deger):
    bozuk = dataclasses.replace(gecerli_recete(), **{alan: deger})
    with pytest.raises(GecersizGirdiHatasi) as hata:
        dogrula(bozuk)
    assert any(alan in h for h in hata.value.hatalar)


@pytest.mark.parametrize("deger", [math.nan, math.inf, "400", None, True])
def test_sayi_olmayan_deger_reddedilir(deger):
    bozuk = dataclasses.replace(gecerli_recete(), hedef_yogunluk=deger)
    with pytest.raises(GecersizGirdiHatasi):
        dogrula(bozuk)


def test_birden_fazla_hata_birlikte_raporlanir():
    bozuk = dataclasses.replace(gecerli_recete(), kalinlik=0.0, hava_boslugu=-1.0, cozelti_orani=0.0)
    with pytest.raises(GecersizGirdiHatasi) as hata:
        dogrula(bozuk)
    assert len(hata.value.hatalar) == 3


def test_gcm3_ile_girilen_yogunluk_ipucu_verir():
    # 0.4 g/cm³ yanlışlıkla kg/m³ alanına yazılırsa geçerli sayılır ama uyarı verir;
    # 400 g/cm³ gibi bir hata ise 1500 sınırına takılır ve ipucu gösterir.
    bozuk = dataclasses.replace(gecerli_recete(), hedef_yogunluk=4000.0)
    with pytest.raises(GecersizGirdiHatasi, match="g/cm³"):
        dogrula(bozuk)


# ---------- Uyarılar (denenen aralık dışı) ----------

def test_aralik_disi_deger_uyari_verir_ama_hesabi_durdurmaz():
    _, uyarilar = recete_olustur(**{**ORNEK, "hedef_yogunluk_kgm3": 0.4})
    assert any("hedef_yogunluk" in u for u in uyarilar)


def test_bagli_oran_aralik_disi_uyari():
    _, uyarilar = recete_olustur(**{**ORNEK, "baglayici_yuzde": 10})
    assert any("baglayici_orani" in u for u in uyarilar)