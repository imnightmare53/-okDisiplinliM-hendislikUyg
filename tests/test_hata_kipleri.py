"""Monte Carlo katman 2: model hatası kipleri ("ic", "temkinli", "dis"), seri ağırlıklı örnekleme, kırpma.

Sayılar sentetiktir.
"""

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from talas_akustik import sabitler
from talas_akustik.literatur import analiz as A
from talas_akustik.literatur import hedef as H
from talas_akustik.literatur import maliyet as ML
from talas_akustik.literatur import modeller as M


def kip(hatalar, seriler=None, uygulama="isaretli", kaynak="dis_sinama"):
    seriler = seriler or [f"s{i}" for i in range(len(hatalar))]
    return {"kaynak": kaynak, "uygulama": uygulama,
            "ornekler": [{"seri": s, "numune_id": f"n{i}", "hata": h} for i, (s, h) in enumerate(zip(seriler, hatalar))]}


def ornekle(k, m=20000, tohum=1):
    return H.hata_ornekle(k, m, np.random.default_rng(tohum), np.random.default_rng([tohum, 7]))


DIS = [-0.114, -0.269, -0.326, -0.057, -0.189, -0.408, -0.400, -0.379, -0.379, -0.111, 0.040, -0.253, -0.348]


# ---------- temkinli: simetrik ----------

def test_temkinli_kip_sifir_merkezli_ve_simetrik():
    h = ornekle(kip(DIS, uygulama="simetrik"))
    assert abs(h.mean()) < 0.01                                   # işaretli ortalama −0,25 idi
    assert np.mean(h > 0) == pytest.approx(0.5, abs=0.02)
    assert set(np.round(np.abs(h), 6)) == set(np.round(np.abs(DIS), 6))   # yalnızca mutlak değerler
    assert ornekle(kip(DIS)).mean() == pytest.approx(np.mean(DIS), abs=0.01)


# ---------- seri ağırlıklı örnekleme ----------

def test_seri_kopyalari_secilme_olasiligini_degistirmez():
    tek = kip([1.0, 0.0], ["A", "B"])
    kopyali = kip([1.0, 1.0, 1.0, 1.0, 1.0, 0.0], ["A", "A", "A", "A", "A", "B"])
    a, b = ornekle(tek), ornekle(kopyali)
    assert np.array_equal(a, b)                                   # aynı tohumla birebir aynı çekiliş
    assert np.mean(a == 1.0) == pytest.approx(0.5, abs=0.02)      # numune ağırlıklı olsaydı 5/6


def test_seri_icinde_numuneler_esit_olasilikla_secilir():
    h = ornekle(kip([0.1, 0.3, 0.9], ["A", "A", "B"]))
    assert np.mean(h == 0.9) == pytest.approx(0.5, abs=0.02)
    assert np.mean(h == 0.1) == pytest.approx(0.25, abs=0.02)


# ---------- "dis" kipi = önceki davranış ----------

def _model(hata_kipleri):
    return H.KayitliModel("M3", {"K": 180.0, "rho_p": 500.0}, [{"K": 150.0, "rho_p": 480.0}, {"K": 210.0, "rho_p": 520.0}],
                          None, list(DIS), "dis_sinama", 0.05, 0.2, 0, "", hata_kipleri=hata_kipleri)


def _eski_hedef_tahmini(girdi, model, n, mg, tohum=2026):
    """Değişiklikten önceki hedef_tahmini'nin katman 1–2 ve maliyet kısmı (birebir kopya)."""
    rng = np.random.default_rng(tohum)
    ciftler = model.loso or [model.params]
    secilen_cift = [ciftler[i] for i in rng.integers(0, len(ciftler), n)]
    rho = girdi.yogunluk * rng.uniform(0.9, 1.1, n)
    t = girdi.kalinlik * rng.uniform(0.95, 1.05, n)
    d = np.exp(rng.uniform(np.log(0.001), np.log(0.002), n)) * (girdi.tane_boyutu / 0.0015)
    egriler, gecerli = [], []
    for i in range(n):
        g = M.PanelGirdisi(float(rho[i]), float(t[i]), float(d[i]), girdi.hava_boslugu, girdi.baglayici, girdi.baglayici_orani)
        a = M.tahmin(g, model.kod, secilen_cift[i], H.HEDEF_FREKANSLAR, model.iliskiler)
        if np.all(np.isfinite(a)):
            egriler.append(a)
            gecerli.append(i)
    ort_param = np.array(egriler).mean(axis=1)
    hata = np.array(model.hata_ornekleri, dtype=float)
    ort_toplam = np.clip(ort_param - hata[rng.integers(0, len(hata), len(ort_param))], 0, 1)
    C = ML.maliyet_ornekle(mg, girdi.baglayici, rho[gecerli], t[gecerli], girdi.baglayici_orani, rng)
    return (tuple(float(v) for v in np.percentile(ort_toplam, [5, 50, 95])),
            float(np.mean(ort_toplam >= sabitler.HEDEF_ALFA)), tuple(float(v) for v in np.percentile(C, [5, 50, 95])))


def test_dis_kipi_eski_davranisi_birebir_uretir():
    """Dış sınamada 13 seri = 13 numune: seri ağırlıklı örnekleme önceki çekilişi değiştirmez."""
    mg = ML.maliyet_girdilerini_oku()
    model = _model({"dis": kip(DIS), "ic": kip([0.05], kaynak="ic_sinama"), "temkinli": kip(DIS, uygulama="simetrik")})
    for rho in (240.0, 320.0):
        g = M.PanelGirdisi(rho, 0.020, 0.0015, 0.030, "sitrik_asit", 0.20)
        yeni = H.hedef_tahmini(g, model, n=120, maliyet_girdileri=mg, hata_kipi="dis")
        q, p, c = _eski_hedef_tahmini(g, model, 120, mg)
        assert yeni.ort_p5_p50_p95_toplam == q and yeni.p_akustik == p and yeni.maliyet_p5_p50_p95 == c


def test_kipler_birlikte_ve_ayri_ayni_sonucu_verir():
    model = _model({"dis": kip(DIS), "ic": kip([0.05, 0.02], ["a", "a"], kaynak="ic_sinama"),
                    "temkinli": kip(DIS, uygulama="simetrik")})
    g = M.PanelGirdisi(320.0, 0.020, 0.0015, 0.030, "sitrik_asit", 0.20)
    hepsi = H.hedef_tahminleri(g, model, n=80)
    for k in H.HATA_KIPLERI:
        ayri = H.hedef_tahmini(g, model, n=80, hata_kipi=k)
        assert hepsi[k].ort_p5_p50_p95_toplam == ayri.ort_p5_p50_p95_toplam and hepsi[k].kirpilan_oran == ayri.kirpilan_oran
    assert H.hedef_tahmini(g, model, n=80).hata_kipi == "ic"       # varsayılan ana sonuç
    with pytest.raises(ValueError):
        H.hedef_tahmini(g, model, n=10, hata_kipi="yok_boyle")


# ---------- kırpma ----------

def test_kirpilan_oran_dogru_hesaplanir():
    kirp, ham, oran = H.katman2_uygula(np.array([0.9, 0.95, 1.0, 1.05]), np.array([-0.2, 0.0, -0.01, 0.1]))
    assert np.allclose(ham, [1.1, 0.95, 1.01, 0.95]) and np.allclose(kirp, [1.0, 0.95, 1.0, 0.95])
    assert oran == 0.5                                            # tam 1,0 kırpılmış sayılmaz
    assert H.katman2_uygula(np.array([0.2, 1.0]), np.array([0.5, 0.0]))[2] == 0.0   # 0'da kırpma ayrı


def test_kirpma_ozeti_hedef_tahmininde():
    model = _model({"ic": kip([-5.0], kaynak="ic_sinama"), "dis": kip(DIS), "temkinli": kip(DIS, uygulama="simetrik")})
    g = M.PanelGirdisi(320.0, 0.020, 0.0015, 0.030, "sitrik_asit", 0.20)
    h = H.hedef_tahmini(g, model, n=60)
    assert h.kirpilan_oran == 1.0 and h.ort_p5_p50_p95_toplam == (1.0, 1.0, 1.0)
    assert h.ort_ham_p50_p95[0] == pytest.approx(h.ort_p5_p50_p95_parametre[1] + 5.0)


# ---------- kiplerin kaynağı ve geri dönüş ----------

def _secim(roller_seriler_hatalar):
    hatalar = []
    for i, (rol, seri, hata) in enumerate(roller_seriler_hatalar):
        f = np.array([500.0, 1000.0, 2000.0])
        hatalar.append(A.NumuneHatasi(f"n{i}", rol, abs(hata), abs(hata), hata, {}, f, np.full(3, 0.5), np.full(3, 0.5 + hata), seri))
    return SimpleNamespace(sonuclar={"M3": SimpleNamespace(hatalar=hatalar)})


def test_kipler_sinama_rollerinden_cikar_ve_dis_yoksa_ice_duser():
    s = _secim([("ic_sinama_1", "L/12", 0.02), ("ic_sinama_2", "L/12", 0.04), ("dis_sinama", "B/x", -0.3), ("kalibrasyon", "L/1", 0.9)])
    k = H.hata_kiplerini_cikar(s, "M3")
    assert [o["hata"] for o in k["ic"]["ornekler"]] == pytest.approx([0.02, 0.04]) and k["ic"]["kaynak"] == "ic_sinama"
    assert {o["seri"] for o in k["ic"]["ornekler"]} == {"L/12"}
    assert k["temkinli"]["uygulama"] == "simetrik" and k["dis"]["ornekler"][0]["hata"] == pytest.approx(-0.3)
    yok_dis = H.hata_kiplerini_cikar(_secim([("ic_sinama_1", "L/12", 0.02)]), "M3")
    assert all(yok_dis[x]["kaynak"] == "ic_sinama" and yok_dis[x]["uygulama"] == "isaretli" for x in H.HATA_KIPLERI)
    hic = H.hata_kiplerini_cikar(_secim([("kalibrasyon", "L/1", 0.9)]), "M3")
    assert all(hic[x]["kaynak"] == "yok" for x in H.HATA_KIPLERI)


def test_eski_model_json_hata_ornekleriyle_calisir(tmp_path):
    eski = _model({})
    yol = eski.json_yaz(tmp_path / "model.json")
    okunan = H.KayitliModel.json_oku(yol)
    k = okunan.hata_kipi("ic")
    assert [o["hata"] for o in k["ornekler"]] == DIS and len({o["seri"] for o in k["ornekler"]}) == 13
    eski_metin = H.KayitliModel.json_oku(replace(eski, hata_kaynagi="dış sınama (aktarım)").json_yaz(tmp_path / "m2.json"))
    assert eski_metin.hata_kipi("ic")["kaynak"] == "dis_sinama"
