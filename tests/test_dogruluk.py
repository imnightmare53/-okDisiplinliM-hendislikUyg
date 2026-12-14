"""Doğruluk eklerinin testleri.

- Literatür/araştırma notu hesap örneğiyle birebir karşılaştırma (Miki + transfer matrisi)
- Sıcaklığa bağlı hava özellikleri
- JCA modeli (dal seçimi, fiziksel sınırlar, lifli malzemede Miki ile tutarlılık)
- Ölçülen σ / gözeneklilik girişi ve "akustik şeffaflık" uyarısı
- Ters yöntemle etkin σ ve yoğunluk eğilimi kontrolü
- Monte Carlo belirsizlik bandı
"""

from dataclasses import replace

import numpy as np
import pytest

from talas_akustik import sabitler
from talas_akustik.akustik.belirsizlik import belirsizlik_analizi
from talas_akustik.akustik.hava import hava_ozellikleri
from talas_akustik.akustik.jca import jca_karakteristik, kapanis_parametreleri
from talas_akustik.akustik.miki import miki_karakteristik, rijit_yuzey_empedansi, yutma_katsayisi
from talas_akustik.akustik.montaj import montajli_yuzey_empedansi
from talas_akustik.akustik.tahmin import tahmin_et
from talas_akustik.girdiler import recete_olustur
from talas_akustik.kalibrasyon.k_ayari import KalibrasyonVerisi, k_ayarla
from talas_akustik.kalibrasyon.ters_sigma import egilim_kontrolu, etkin_sigma_bul

F = np.array(sabitler.DEGERLENDIRME_BANTLARI, dtype=float)
HEDEF_F = np.array([500, 630, 800, 1000, 1250, 1600, 2000], dtype=float)


@pytest.fixture
def r1():
    return recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)[0]


@pytest.fixture
def rd():
    return recete_olustur("RD", "sitrik_asit", 20, 500, 20, 1.5, 4, 50)[0]


# ---------- 1. Araştırma notu §4: σ = 5880 Pa·s/m², ρ₀ = 1,21, c₀ = 343 ----------

@pytest.mark.parametrize("kalinlik, bosluk, a500, a1000, a2000, ort", [
    (0.020, 0.000, 0.092, 0.193, 0.416, 0.220),
    (0.020, 0.030, 0.226, 0.568, 0.817, 0.551),
    (0.050, 0.000, 0.382, 0.765, 0.955, 0.722),
])
def test_arastirma_notu_hesap_ornegi(kalinlik, bosluk, a500, a1000, a2000, ort):
    """Not, Miki katsayılarını 3 basamağa yuvarlamış; fark ≤ 0,003 olmalı."""
    Zc, kc = miki_karakteristik(HEDEF_F, 5880, rho0=1.21, c0=343)
    a = yutma_katsayisi(montajli_yuzey_empedansi(HEDEF_F, Zc, kc, kalinlik, bosluk, rho0=1.21, c0=343),
                        rho0=1.21, c0=343)
    assert a[0] == pytest.approx(a500, abs=3e-3)
    assert a[3] == pytest.approx(a1000, abs=3e-3)
    assert a[6] == pytest.approx(a2000, abs=3e-3)
    assert a.mean() == pytest.approx(ort, abs=3e-3)


# ---------- 2. Hava ----------

def test_sicaklik_verilmezse_eski_sabitler():
    h = hava_ozellikleri(None)
    assert (h.yogunluk, h.ses_hizi, h.viskozite) == (
        sabitler.HAVA_YOGUNLUGU, sabitler.SES_HIZI, sabitler.HAVA_VISKOZITESI)


def test_20_derecede_formuller_sabitlerle_uyumlu():
    h = hava_ozellikleri(20.0)
    assert h.yogunluk == pytest.approx(sabitler.HAVA_YOGUNLUGU, rel=2e-3)
    assert h.ses_hizi == pytest.approx(sabitler.SES_HIZI, rel=1e-3)
    assert h.viskozite == pytest.approx(sabitler.HAVA_VISKOZITESI, rel=1e-2)


def test_sicaklik_artinca_ses_hizi_artar_yogunluk_azalir():
    soguk, sicak = hava_ozellikleri(15), hava_ozellikleri(30)
    assert sicak.ses_hizi > soguk.ses_hizi and sicak.yogunluk < soguk.yogunluk


def test_makul_olmayan_sicaklik_reddedilir():
    with pytest.raises(ValueError):
        hava_ozellikleri(250)


def test_tahmin_sicakligi_kaydeder(r1):
    t = tahmin_et(r1, K=2500, sicaklik_c=24.0)
    assert t.sicaklik_c == 24.0
    assert not np.allclose(t.alfa, tahmin_et(r1, K=2500).alfa)


# ---------- 3. JCA ----------

def test_jca_dalga_sayisi_sonumlu():
    Zc, kc = jca_karakteristik(F, 0.7, 2e4)
    assert np.all(kc.imag < 0) and np.all(kc.real > 0) and np.all(Zc.real > 0)


@pytest.mark.parametrize("phi, sigma, t", [(0.7, 2e4, 0.02), (0.4, 1e5, 0.02), (0.9, 3e3, 0.05)])
def test_jca_alfa_0_1_araliginda(phi, sigma, t):
    Zc, kc = jca_karakteristik(F, phi, sigma)
    a = yutma_katsayisi(rijit_yuzey_empedansi(Zc, kc, t))
    assert np.all((a >= 0) & (a <= 1))


def test_jca_lifli_malzemede_mikiye_yakin():
    """φ ≈ 1, geçerli aralıkta iki model benzer sonuç vermeli (bağımsız formüllerin çapraz kontrolü)."""
    f = np.array([250, 500, 1000, 2000.0])
    Zc, kc = jca_karakteristik(f, 0.98, 1e4)
    a_jca = yutma_katsayisi(rijit_yuzey_empedansi(Zc, kc, 0.05))
    Zm, km = miki_karakteristik(f, 1e4)
    a_miki = yutma_katsayisi(rijit_yuzey_empedansi(Zm, km, 0.05))
    assert np.max(np.abs(a_jca - a_miki)) < 0.1


def test_kapanis_parametreleri_fiziksel():
    tort, lam, lamp = kapanis_parametreleri(0.5, 2e4)
    assert tort == pytest.approx(1.5)
    assert lamp == pytest.approx(2 * lam) and lam > 0


def test_tahmin_jca_ile_calisir(r1):
    t = tahmin_et(r1, K=2500, model="jca", hava_boslugu=0.03)
    assert t.model == "jca" and t.gecerli_bant_sayisi == len(F)
    assert np.all((t.alfa >= 0) & (t.alfa <= 1))


def test_bilinmeyen_model_reddedilir(r1):
    with pytest.raises(ValueError):
        tahmin_et(r1, model="sihir")


# ---------- 4. Ölçülen σ / φ ve şeffaflık uyarısı ----------

def test_olculen_sigma_kozeny_carmani_atlar(r1):
    t = tahmin_et(r1, K=1, olculen_sigma=12345.0)
    assert t.sigma == 12345.0 and t.sigma_kaynagi == "ölçülen"
    assert np.allclose(t.alfa, tahmin_et(r1, K=999, olculen_sigma=12345.0).alfa)


def test_olculen_gozeneklilik_kullanilir(r1):
    t = tahmin_et(r1, K=180, olculen_gozeneklilik=0.40)
    assert t.gozenek.gozeneklilik == 0.40
    assert t.sigma > tahmin_et(r1, K=180).sigma      # daha az boşluk → daha yüksek σ


def test_seffaflik_uyarisi_baslangic_K_ile(r1):
    t = tahmin_et(r1)                                 # K = 180 → σ·t ≈ 5 Pa·s/m
    assert any("geçirgen" in u for u in t.uyarilar)
    assert not any("geçirgen" in u for u in tahmin_et(r1, K=5000).uyarilar)


# ---------- 5. Ters yöntem ve yoğunluk eğilimi ----------

def _veri(recete, rho, sigma=None, K=None, model="miki"):
    a = tahmin_et(recete, K=K or 1.0, olculen_yogunluk=rho, olculen_kalinlik=0.02, hava_boslugu=0.0,
                  olculen_sigma=sigma, model=model).alfa
    return KalibrasyonVerisi(recete, F, a, rho, 0.02)


def test_etkin_sigma_geri_bulunur(r1):
    e = etkin_sigma_bul(_veri(r1, 400, sigma=8000.0))
    assert e.sigma == pytest.approx(8000, rel=1e-2) and e.omf < 1e-3


def test_egilim_uyumlu_veri_kc_ile_uretildiginde(r1, rd):
    ek, *_ = egilim_kontrolu(_veri(r1, 400, K=3000), _veri(rd, 500, K=3000), K=3000)
    assert ek.uyumlu and ek.oran_olcum == pytest.approx(ek.oran_kc, rel=0.02)


def test_egilim_uyumsuz_yogunluk_etkisi_farkliysa(r1, rd):
    """Gerçek σ oranı 8 iken KC ≈ 2 diyorsa uyumsuz bulunmalı."""
    ek, *_ = egilim_kontrolu(_veri(r1, 400, sigma=4000.0), _veri(rd, 500, sigma=32000.0), K=3000)
    assert not ek.uyumlu and "UYUMSUZ" in ek.ozet()


def test_jca_ile_kalibrasyon_K_yi_bulur(r1):
    r2 = replace(r1, ad="R2", baglayici_orani=0.30)
    veriler = [_veri(r, 400, K=4000, model="jca") for r in (r1, r2)]
    s = k_ayarla(veriler, model="jca")
    assert s.model == "jca" and s.K == pytest.approx(4000, rel=1e-2)


# ---------- 6. Belirsizlik ----------

def test_belirsizlik_bandi_medyani_kapsar(r1):
    b = belirsizlik_analizi(r1, K=2500, n=100)
    assert np.all(b.alt <= b.medyan) and np.all(b.medyan <= b.ust)
    assert 0 <= b.hedef_olasiligi <= 1 and b.n == 100


def test_belirsizlik_tekrarlanabilir(r1):
    a, b = belirsizlik_analizi(r1, K=2500, n=60), belirsizlik_analizi(r1, K=2500, n=60)
    assert np.array_equal(a.ust, b.ust)


def test_tolerans_yoksa_bant_cokmeli(r1):
    b = belirsizlik_analizi(r1, K=2500, n=30, yogunluk_tol=0, kalinlik_tol=0, tane_araligi=(0.0015, 0.0015))
    assert np.allclose(b.alt, b.ust)
    assert np.allclose(b.medyan, tahmin_et(r1, K=2500).alfa)


# ---------- 7. Sayısal kararlılık ve Windows konsolu ----------

def test_kararli_tan_np_tan_ile_ayni_ve_tasmaz():
    from talas_akustik.akustik.miki import kararli_tan
    z = np.array([0.3 - 0.2j, 1.7 - 3j, 0.5 + 0.4j, 2.0 - 0.01j])
    assert np.allclose(kararli_tan(z), np.tan(z))
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        assert kararli_tan(np.array([5.0 - 800j]))[0] == pytest.approx(-1j)


def test_cok_kayipli_katmanda_uyari_yok_ve_zs_zc():
    """Çok yüksek σ ve kalın katman: eskiden 'tan taşması' uyarısı veriyordu."""
    Zc, kc = miki_karakteristik(F, 5e6)
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        Zs = rijit_yuzey_empedansi(Zc, kc, 0.5)
        Zs2 = montajli_yuzey_empedansi(F, Zc, kc, 0.5, 0.03)
    assert np.allclose(Zs, Zc) and np.allclose(Zs2, Zc)


def test_acilis_mesaji_windows_konsolunda_yazilabilir(monkeypatch):
    """cp1254 (Türkçe Windows) konsolunda açılış çökmemeli."""
    import io
    import sys
    from talas_akustik.arayuz import web
    tampon = io.TextIOWrapper(io.BytesIO(), encoding="cp1254", errors="strict")
    monkeypatch.setattr(sys, "stdout", tampon)
    monkeypatch.setattr(web.Flask, "run", lambda *a, **k: None)
    web.main()
    tampon.flush()
    assert b"127.0.0.1:5000" in tampon.buffer.getvalue()
