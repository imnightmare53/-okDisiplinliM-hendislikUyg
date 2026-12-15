"""Literatür tabanlı analiz hattının testleri (sentetik katalogla; gerçek veri değildir)."""

import json

import numpy as np
import pytest

from talas_akustik.literatur import analiz as A
from talas_akustik.literatur import hedef as H
from talas_akustik.literatur import katalog as KT
from talas_akustik.literatur import maliyet as ML
from talas_akustik.literatur import modeller as M
from talas_akustik.literatur import rapor as R
from tests.sentetik_literatur import GERCEK, sentetik_katalog_yaz


@pytest.fixture(scope="module")
def katalog(tmp_path_factory):
    n, a = sentetik_katalog_yaz(tmp_path_factory.mktemp("lit"), gurultu=0.0)
    return KT.katalog_oku(n, a)


@pytest.fixture(scope="module")
def secim(katalog):
    return A.tum_modelleri_calistir(katalog)


# ---------- katalog kuralları ----------

def _yaz(tmp_path, degisiklik=None, alfa_ek=""):
    n, a = sentetik_katalog_yaz(tmp_path)
    if degisiklik:
        satirlar = n.read_text(encoding="utf-8").splitlines()
        satirlar[1] = degisiklik(satirlar[1])
        n.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    if alfa_ek:
        a.write_text(a.read_text(encoding="utf-8") + alfa_ek, encoding="utf-8")
    return n, a


def _alan(satir, sutun, deger):
    x = satir.split(",")
    x[KT.NUMUNE_SUTUNLARI.index(sutun)] = deger
    return ",".join(x)


@pytest.mark.parametrize("sutun, deger, mesaj", [
    ("gozeneklilik", "65", "0–1"),
    ("olcum_turu", "diffuz", "dik gelişli"),
    ("rol", "egitim", "rol="),
    ("sigma_yontem", "", "yöntemi yazılmamış"),
])
def test_katalog_kurallari(tmp_path, sutun, deger, mesaj):
    n, a = _yaz(tmp_path, lambda s: _alan(s, sutun, deger))
    with pytest.raises(KT.KatalogHatasi, match=mesaj):
        KT.katalog_oku(n, a)


def test_c_grubu_yalnizca_destek(tmp_path):
    n, a = _yaz(tmp_path, lambda s: _alan(s, "grup", "C"))
    with pytest.raises(KT.KatalogHatasi, match="C grubu"):
        KT.katalog_oku(n, a)


def test_ayni_seri_kalibrasyon_ve_sinamada_olamaz(tmp_path):
    n, a = _yaz(tmp_path, lambda s: _alan(_alan(s, "rol", "ic_sinama_1"), "seri", "e1-30"))
    with pytest.raises(KT.KatalogHatasi, match="hem kalibrasyonda hem sınamada"):
        KT.katalog_oku(n, a)


def test_sahipsiz_alfa_reddedilir(tmp_path):
    n, a = _yaz(tmp_path, alfa_ek="YOK-1,olcum,500,0.3\n")
    with pytest.raises(KT.KatalogHatasi, match="olmayan numuneler"):
        KT.katalog_oku(n, a)


def test_uydurulan_parametre_tahminde_kullanilmaz(katalog):
    n = next(iter(katalog.values()))
    assert n.sigma.tahminde_kullanilabilir and not n.tortuosite.tahminde_kullanilabilir


# ---------- modeller ----------

def test_uygulama_testi_makale_egrisini_uretir(katalog):
    sonuc = [M.uygulama_testi(n) for n in katalog.values()]
    assert [m for m in sonuc if m is not None] == [pytest.approx(0, abs=1e-4)]


def test_yogunluk_tanimlari():
    g = M.PanelGirdisi(320, 0.02, 0.0015, 0, "sitrik_asit", 0.20)
    toplam = M.gozeneklilik_hesapla(g, "toplam", None)
    parcacik = M.gozeneklilik_hesapla(g, "parcacik", 500)
    assert toplam == pytest.approx(0.79, abs=0.01) and parcacik == pytest.approx(0.435, abs=0.01)


def test_cok_yogun_panel_nan_doner():
    g = M.PanelGirdisi(700, 0.02, 0.0015)
    assert np.all(np.isnan(M.tahmin(g, "M2", {"K": 180, "rho_p": 500}, [500, 1000])))


# ---------- kalibrasyon ve seçim ----------

def test_m4_gercek_parametreleri_bulur(secim):
    kal = secim.sonuclar["M4"].kalibrasyon
    assert kal.params["K"] == pytest.approx(GERCEK["K"], rel=0.03)
    assert kal.params["rho_p"] == pytest.approx(GERCEK["rho_p"], rel=0.03)
    il = kal.iliskiler
    assert (il.c_t, il.s, il.r) == pytest.approx((GERCEK["c_t"], GERCEK["s"], GERCEK["r"]), rel=1e-3)


def test_dogru_model_secilir_ve_m0_gecilir(secim):
    assert secim.secilen == "M4" and secim.m0_gecildi
    assert secim.sonuclar["M4"].ozetler["ic_sinama_2"].mae < 0.01


def test_esitlikte_basit_model_secilir(katalog, monkeypatch):
    monkeypatch.setattr(A, "ESITLIK_TOLERANSI", 1.0)
    assert A.tum_modelleri_calistir(katalog, kodlar=("M1", "M3")).secilen == "M1"


def test_dis_sinama_secimi_etkilemez(tmp_path):
    n, a = sentetik_katalog_yaz(tmp_path / "x", gurultu=0.0)
    s1 = A.tum_modelleri_calistir(KT.katalog_oku(n, a), kodlar=("M1", "M3")).secilen
    n2, a2 = sentetik_katalog_yaz(tmp_path / "y", gurultu=0.0, aktarim_carpani=20.0)
    s2 = A.tum_modelleri_calistir(KT.katalog_oku(n2, a2), kodlar=("M1", "M3")).secilen
    assert s1 == s2


def test_ic_sinama_yoksa_secim_yapilmaz(katalog):
    sadece = {k: v for k, v in katalog.items() if v.rol in ("kalibrasyon", "dis_sinama")}
    s = A.tum_modelleri_calistir(sadece, kodlar=("M1",))
    assert s.secilen is None and "seçilemedi" in s.gerekce


def test_loso_parametre_ciftleri(secim):
    loso = secim.sonuclar["M4"].loso
    assert len(loso) == 6 and all({"K", "rho_p"} <= set(c) for c in loso)


# ---------- maliyet ----------

def test_maliyet_raporu_ornegi():
    m, mt, mb = ML.kutleler(320, 0.020, 0.20)
    assert (float(m), float(mt), float(mb)) == pytest.approx((6.40, 5.333, 1.067), abs=1e-3)
    c = ML.birim_maliyet(320, 0.020, 0.20, 0, 150, 0, 0, 40, 0.05)
    assert float(c) == pytest.approx((1.0667 * 150 + 40) / 0.95, rel=1e-3)


def test_maliyet_dosyasi_okunur():
    g = ML.maliyet_girdilerini_oku()
    assert g.baglayici_tl_kg["sitrik_asit"] == 150 and g.hedef_tl_m2 == 600


# ---------- hedef ----------

def test_hedef_tahmini_tutarli(secim):
    g = M.PanelGirdisi(320, 0.020, 0.0015, 0.030)
    h = H.hedef_tahmini(g, secim, n=200, maliyet_girdileri=ML.maliyet_girdilerini_oku())
    assert 0 <= h.p_birlikte <= min(h.p_akustik, h.p_maliyet) <= 1
    assert h.ort_p5_p50_p95_toplam[0] <= h.ort_p5_p50_p95_toplam[1] <= h.ort_p5_p50_p95_toplam[2]
    assert h.model_hatasi_kaynagi.startswith("iç sınama") and h.hata_kipi == "ic"   # ana sonuç
    h2 = H.hedef_tahmini(g, secim, n=200, maliyet_girdileri=ML.maliyet_girdilerini_oku())
    assert h.ort_p5_p50_p95_toplam == h2.ort_p5_p50_p95_toplam


def test_m0_ile_hedef_tahmini_yapilmaz(secim):
    with pytest.raises(ValueError):
        H.hedef_tahmini(M.PanelGirdisi(320, 0.02, 0.0015), secim, model_kodu="M0")


def test_rapor_uretilir(tmp_path):
    n, a = sentetik_katalog_yaz(tmp_path / "k")
    yol = R.calistir(n, a, tmp_path / "c", n_mc=40, model_dosyasi=tmp_path / "model.json")
    metin = yol.read_text(encoding="utf-8")
    for baslik in ("## 1. Katalog", "## 2. Kod", "## 3. Kalibrasyon", "## 4. Geçerlilik aralığı", "## 5. Hedef panel",
                   "## 6. Sınırlılıklar"):
        assert baslik in metin
    assert (tmp_path / "c" / "senaryolar.csv").exists()
    assert "kirpilan_oran" in (tmp_path / "c" / "senaryolar.csv").read_text(encoding="utf-8").splitlines()[0]
    duyarlilik = (tmp_path / "c" / "senaryolar_duyarlilik.csv").read_text(encoding="utf-8").splitlines()
    assert all(f"{k}_alfa_ort_p50" in duyarlilik[0] for k in H.HATA_KIPLERI) and len(duyarlilik) > 1
    assert "Ana sonuçta iç sınama hatası kullanılmıştır" in metin and "malzeme biçimini" in metin
    # kapsam: CSV sütunları ve Sınırlılıklar maddesi (n hesaplanmış haliyle)
    import csv
    satirlar = list(csv.DictReader(open(tmp_path / "c" / "senaryolar.csv", encoding="utf-8")))
    assert {"phi", "sigma", "kapsam", "kapsam_disarida"} <= set(satirlar[0])
    assert {"phi", "sigma", "kapsam", "kapsam_disarida"} <= set(duyarlilik[0].split(","))
    assert all(r["kapsam"] in H.KAPSAM_DURUMLARI for r in satirlar)
    n_ici = sum(r["kapsam"] == "kapsam_ici" for r in satirlar)
    assert f"- {len(satirlar)} senaryodan {R._iyelik(n_ici)} kapsam içinde; diğerleri ekstrapolasyondur" in metin
    assert "| Kapsam |" in metin and "**Kapsam**" in metin and "P temkinli (bilgi)" in metin


# ---------- model.json (kalıcı analiz sonucu) ----------

def test_analiz_model_json_yazar(tmp_path):
    n, a = sentetik_katalog_yaz(tmp_path / "k")
    R.calistir(n, a, tmp_path / "c", n_mc=40, model_dosyasi=tmp_path / "model.json")
    veri = json.loads((tmp_path / "model.json").read_text(encoding="utf-8"))
    assert veri["model_kodu"] == "M4" and veri["model_adi"] == M.MODELLER["M4"].ad
    assert set(veri["params"]) == {"K", "rho_p"} and len(veri["loso"]) >= 2
    assert veri["iliskiler"]["c_t"] > 0
    assert veri["ic_mae"] < 0.05 and veri["dis_mae"] is not None
    assert veri["hata_kaynagi"] == "ic_sinama" and veri["ana_hata_kipi"] == "ic"
    kipler = veri["hata_kipleri"]
    assert set(kipler) == {"ic", "temkinli", "dis"}
    assert [o["hata"] for o in kipler["ic"]["ornekler"]] == veri["hata_ornekleri"]
    assert len(kipler["dis"]["ornekler"]) == 3 and kipler["temkinli"]["uygulama"] == "simetrik"
    assert all(o["seri"] and o["numune_id"] for k in kipler.values() for o in k["ornekler"])
    assert veri["numune_sayisi"] == 36 and veri["tarih"]
    k = veri["kapsam"]
    assert set(k["recete"]) == {"yogunluk", "kalinlik", "tane_boyutu", "hava_boslugu"}
    assert k["model"]["phi"][0] < k["model"]["phi"][1] and k["model"]["sigma"][0] < k["model"]["sigma"][1]
    assert len(k["numuneler"]) == sum(1 for x in KT.katalog_oku(n, a).values() if x.rol == "kalibrasyon")


def test_model_json_gidis_donus_ayni_sonucu_verir(secim, tmp_path):
    """model.json'dan okunan model, analiz sonucuyla birebir aynı hedef tahminini verir."""
    yol = H.KayitliModel.secimden(secim, numune_sayisi=36).json_yaz(tmp_path / "model.json")
    okunan = H.KayitliModel.json_oku(yol)
    assert okunan.kod == secim.secilen and okunan.iliskiler == secim.sonuclar["M4"].kalibrasyon.iliskiler
    g = M.PanelGirdisi(320, 0.020, 0.0015, 0.030)
    a, b = H.hedef_tahmini(g, secim, n=100), H.hedef_tahmini(g, okunan, n=100)
    assert a.ort_p5_p50_p95_toplam == b.ort_p5_p50_p95_toplam and a.p_akustik == b.p_akustik
    assert np.array_equal(a.alfa_medyan, b.alfa_medyan)


def test_genis_frekans_ortalamayi_degistirmez(secim):
    g = M.PanelGirdisi(320, 0.020, 0.0015, 0.030)
    dar = H.hedef_tahmini(g, secim, n=100)
    genis = H.hedef_tahmini(g, secim, n=100, frekanslar=(250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000))
    assert dar.ort_p5_p50_p95_toplam == pytest.approx(genis.ort_p5_p50_p95_toplam, abs=1e-12)
    assert genis.alfa_medyan.shape == (10,) and np.allclose(genis.alfa_medyan[3:], dar.alfa_medyan)
    with pytest.raises(ValueError):
        H.hedef_tahmini(g, secim, n=50, frekanslar=(250, 500, 1000))


def test_model_yukle_dosya_yoksa_kuramsal(tmp_path):
    m = H.model_yukle(tmp_path / "yok.json")
    assert m.kuramsal and m.kod == "M3" and m.params == {"K": 180.0, "rho_p": 500.0}
    h = H.hedef_tahmini(M.PanelGirdisi(320, 0.020, 0.0015, 0.030), m, n=50)
    assert h.model_hatasi_kaynagi.startswith("yok")


def test_excel_ile_kaydedilmis_dosya_okunur(tmp_path):
    """Türkçe Excel: ';' ayırıcı, ondalık virgül, BOM, tırnaklı yorum ve boş ';;;' satırları."""
    n, a = sentetik_katalog_yaz(tmp_path / "e", gurultu=0.0)
    for dosya in (n, a):
        satirlar = dosya.read_text(encoding="utf-8").splitlines()
        satirlar = [";".join(x.replace(".", ",") if x.replace(".", "").isdigit() else x for x in s.split(","))
                    for s in satirlar]
        dosya.write_text('"# not; açıklama"\n' + "\n".join(satirlar) + "\n;;;;\n", encoding="utf-8-sig")
    assert len(KT.katalog_oku(n, a)) == len(KT.katalog_oku(*sentetik_katalog_yaz(tmp_path / "f", gurultu=0.0)))


def test_kalibrasyon_kaynak_uyarisi(tmp_path):
    n, a = sentetik_katalog_yaz(tmp_path / "k")
    metin = R.calistir(n, a, tmp_path / "c", n_mc=40, model_dosyasi=tmp_path / "m.json").read_text(encoding="utf-8")
    assert "Kalibrasyon tek kaynaktan" in metin            # sentetik katalog tek kaynaklı
    bos_n, bos_a = tmp_path / "bos_n.csv", tmp_path / "bos_a.csv"
    bos_n.write_text(",".join(KT.NUMUNE_SUTUNLARI) + "\n", encoding="utf-8")
    bos_a.write_text(",".join(KT.ALFA_SUTUNLARI) + "\n", encoding="utf-8")
    metin = R.calistir(bos_n, bos_a, tmp_path / "c2", n_mc=40, model_dosyasi=tmp_path / "m2.json").read_text(encoding="utf-8")
    assert "kalibrasyon numunesi yok" in metin and "tek kaynaktan" not in metin
