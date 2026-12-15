"""Kapsam etiketi: reçete kapsamı (bütün modeller) + model kapsamı (yalnızca M4, hesaplanan φ/σ).

Sayılar sentetiktir. Etiket hesabı değiştirmez.
"""

import dataclasses
from types import SimpleNamespace

import numpy as np
import pytest

from talas_akustik.literatur import hedef as H
from talas_akustik.literatur import modeller as M
from talas_akustik.literatur import rapor as R
from talas_akustik.literatur.katalog import Parametre

PARAMS = {"K": 5000.0, "rho_p": 900.0}
G = M.PanelGirdisi(240.0, 0.020, 0.0015, 0.030, "sitrik_asit", 0.20)


def numune(nid, rho, t, d, D, phi_olculen=None):
    return SimpleNamespace(numune_id=nid, yogunluk=rho, kalinlik=t, tane_boyutu=d, hava_boslugu=D,
                           baglayici="sitrik_asit", baglayici_orani=0.20,
                           gozeneklilik=Parametre(phi_olculen, "olculen"), sigma=Parametre(None, ""))


def model(kod="M4", recete=None, phi=None, sigma=None):
    """Kapsam aralığı elle verilen model; varsayılan aralık G'yi tam sınırda içerir."""
    p0, s0 = M.ara_degerler(G, M.MODELLER[kod], PARAMS)
    recete = recete or {"yogunluk": [200.0, 240.0], "kalinlik": [0.020, 0.040],
                        "tane_boyutu": [0.0015, 0.004], "hava_boslugu": [0.0, 0.030]}
    kapsam = {"recete": recete, "model": {"phi": phi or [p0, 0.95], "sigma": sigma or [10.0, s0], "kaynak": "test"},
              "numuneler": ["a", "b"]}
    return H.KayitliModel(kod, dict(PARAMS), [], None, [0.0], "ic_sinama", 0.05, 0.2, 0, "", kapsam=kapsam)


# ---------- sınırda ve dışarıda doğru durum ----------

def test_sinirlarin_tam_ustu_kapsam_icidir():
    k = H.kapsam_kontrolu(G, model())
    assert k["durum"] == "kapsam_ici" and k["disarida"] == [] and k["recete_ici"] and k["model_ici"]


def test_recete_disi_hangi_degisken_disarida():
    m = model()
    k = H.kapsam_kontrolu(dataclasses.replace(G, yogunluk=240.0001), m)
    assert k["durum"] in ("recete_disi", "ikisi_disi") and "yoğunluk" in k["disarida"]
    k = H.kapsam_kontrolu(dataclasses.replace(G, hava_boslugu=0.050, kalinlik=0.010), m)
    assert k["durum"] == "recete_disi" and k["disarida"] == ["kalınlık", "hava boşluğu"]   # φ, σ değişmez


def test_model_disi_ve_ikisi_disi():
    p0, s0 = M.ara_degerler(G, M.MODELLER["M4"], PARAMS)
    k = H.kapsam_kontrolu(G, model(phi=[p0 + 1e-9, 0.95]))
    assert k["durum"] == "model_disi" and k["disarida"] == ["φ"]
    k = H.kapsam_kontrolu(G, model(sigma=[10.0, s0 - 1e-6]))
    assert k["durum"] == "model_disi" and k["disarida"] == ["σ"]
    k = H.kapsam_kontrolu(dataclasses.replace(G, tane_boyutu=0.0010), model(sigma=[10.0, s0]))
    assert k["durum"] == "ikisi_disi" and k["disarida"] == ["tane boyu", "σ"]   # küçük d → büyük σ


@pytest.mark.parametrize("kod", ["M1", "M2", "M3"])
def test_m1_m3_te_yalnizca_recete_kapsami(kod):
    m = model(kod, phi=[0.99, 0.999], sigma=[1.0, 2.0])          # model aralığı tutmasa bile
    k = H.kapsam_kontrolu(G, m)
    assert k["durum"] == "kapsam_ici" and k["model_ici"] is None and k["disarida"] == []
    k = H.kapsam_kontrolu(dataclasses.replace(G, yogunluk=300.0), m)
    assert k["durum"] == "recete_disi" and k["disarida"] == ["yoğunluk"]


def test_kapsam_kaydi_yoksa_etiket_yok():
    assert H.kapsam_kontrolu(G, dataclasses.replace(model(), kapsam={})) is None
    assert H.kapsam_metni(None) == "—"


# ---------- aralıkların çıkarılması ----------

def test_araliklar_kalibrasyon_receteleri_ve_hesaplanan_phi_sigma():
    kal = [numune("a", 180.0, 0.020, 0.001, 0.0, phi_olculen=0.99),
           numune("b", 260.0, 0.040, 0.004, 0.030, phi_olculen=0.10)]
    k = H.kapsam_araliklari(kal, "M4", PARAMS)
    assert k["recete"] == {"yogunluk": [180.0, 260.0], "kalinlik": [0.020, 0.040],
                           "tane_boyutu": [0.001, 0.004], "hava_boslugu": [0.0, 0.030]}
    hes = [M.ara_degerler(n, M.MODELLER["M4"], PARAMS, "recete") for n in kal]
    assert k["model"]["phi"] == pytest.approx(sorted(p for p, _ in hes))       # ölçülen 0,99 / 0,10 değil
    assert k["model"]["sigma"] == pytest.approx(sorted(s for _, s in hes))
    assert k["numuneler"] == ["a", "b"]
    assert H.kapsam_araliklari(kal, "M2", PARAMS)["model"] is None
    assert H.kapsam_araliklari([], "M4", PARAMS) == {}


def test_kapsam_hesabi_degistirmez_ve_json_gidis_donus(tmp_path):
    m = model("M2")                                              # M4 tahmini ilişki ister; etiket mantığı aynı
    once = H.hedef_tahmini(G, dataclasses.replace(m, kapsam={}), n=40)
    sonra = H.hedef_tahmini(G, m, n=40)
    assert once.ort_p5_p50_p95_toplam == sonra.ort_p5_p50_p95_toplam and once.kapsam is None
    assert sonra.kapsam["durum"] == "kapsam_ici"
    assert all(x.kapsam == sonra.kapsam for x in H.hedef_tahminleri(G, m, n=40).values())
    okunan = H.KayitliModel.json_oku(m.json_yaz(tmp_path / "model.json"))
    assert okunan.kapsam == m.kapsam


def test_iyelik_eki():
    assert [R._iyelik(n) for n in (0, 1, 2, 3, 6, 9, 10, 36, 40, 59, 100, 108)] == \
        ["0'ı", "1'i", "2'si", "3'ü", "6'sı", "9'u", "10'u", "36'sı", "40'ı", "59'u", "100'ü", "108'i"]


def test_phi_sigma_sonlu():
    k = H.kapsam_kontrolu(G, model())
    assert np.isfinite(k["phi"]) and np.isfinite(k["sigma"])
