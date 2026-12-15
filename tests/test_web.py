"""Web arayüzü testleri: Simülasyon ve Rapor (Flask test istemcisi; tarayıcı açılmaz).

Her test kendi geçici reçete dosyası ve literatür klasörleriyle çalışır;
gerçek veri/ klasörüne dokunulmaz.
"""

import dataclasses
import json
import os
import re
import shutil
from pathlib import Path

import pytest

import numpy as np

from talas_akustik import sabitler
from talas_akustik.arayuz.web import ESKI_MODEL_UYARISI, FOY_NOTU, KURAMSAL_UYARI, N_DENEME, create_app, insan_dili
from talas_akustik.girdiler import recete_deposu
from talas_akustik.literatur import analiz as A
from talas_akustik.literatur import hedef as H
from talas_akustik.literatur import katalog as KT
from talas_akustik.literatur import modeller as M
from tests.sentetik_literatur import sentetik_katalog_yaz

GERCEK_RECETELER = Path(__file__).resolve().parents[1] / "veri" / "receteler.json"

# Rapor §4.3 örneği, 30 mm boşlukla (resmî hedef montajı)
R1_FORM = dict(hesapla=1, baglayici="sitrik_asit", b="20", yogunluk="400", kalinlik="20", bosluk="30",
               en="300", boy="300", tane="1,5", nem="4", cozelti="50", kayip="0", K="")


@pytest.fixture
def ortam(tmp_path):
    recete_dosyasi = tmp_path / "receteler.json"
    shutil.copy(GERCEK_RECETELER, recete_dosyasi)
    app = create_app({"TESTING": True, "RECETE_DOSYASI": recete_dosyasi,
                      "LITERATUR_KLASORU": tmp_path / "lit", "LITERATUR_CIKTI": tmp_path / "cikti",
                      "MODEL_DOSYASI": tmp_path / "model.json"})
    return app.test_client(), recete_dosyasi, tmp_path


@pytest.fixture(scope="module")
def ayarli_model(tmp_path_factory):
    """Sentetik katalogla analizde seçilen model (M4)."""
    n, a = sentetik_katalog_yaz(tmp_path_factory.mktemp("analiz"))
    return H.KayitliModel.secimden(A.tum_modelleri_calistir(KT.katalog_oku(n, a)), numune_sayisi=36)


def receteler(dosya):
    return recete_deposu.ham_receteler(dosya)


def html(r):
    return r.get_data(as_text=True)


def metin(r):
    """Etiketleri atılmış, boşlukları tekleştirilmiş sayfa metni."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html(r)))


# ================= Menü =================

def test_dort_sekme_sirayla(ortam):
    istemci, *_ = ortam
    for adres in ("/", "/literatur", "/teknik-foy", "/rapor"):
        assert istemci.get(adres).status_code == 200, adres
    nav = re.search(r"<nav>(.*?)</nav>", html(istemci.get("/")), re.S).group(1)
    assert re.findall(r">([^<]+)</a>", nav) == ["Simülasyon", "Literatür verisi", "Teknik föy", "Rapor"]


# ================= Simülasyon =================

def test_simulasyon_varsayilan_hemen_hesaplar(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/"))
    assert "data:image/svg+xml;base64," in sayfa
    assert "Tartım listesi" in sayfa and "624,00 g" in sayfa and "240,00 g" in sayfa   # Rapor §4.3


def test_model_json_yokken_kuramsal_model_ve_uyari(ortam):
    istemci, *_ = ortam
    r = istemci.get("/", query_string=R1_FORM)
    sayfa = metin(r)
    assert r.status_code == 200 and KURAMSAL_UYARI in sayfa
    assert "Model: M3" in sayfa and "(kuramsal)" in sayfa and "K = 180" in sayfa and "ρ_p = 500" in sayfa
    assert re.search(r"ortalama α = 0,\d\d \(0,\d\d–0,\d\d\); hedefi tutma olasılığı %\d+", sayfa)
    assert "data:image/svg+xml;base64," in html(r) and "Gölgeli bant (%5–95)" in sayfa
    assert "624,00 g" in sayfa and "240,00 g" in sayfa      # tartım (Rapor §4.3)


def test_maliyet_ve_birlikte_saglama_olasiligi(ortam):
    istemci, *_ = ortam
    sayfa = metin(istemci.get("/", query_string=R1_FORM))
    assert re.search(r"m² maliyeti [\d.]+ TL \([\d.]+–[\d.]+\); ≤ 600 TL/m² olasılığı %\d+; "
                     r"ses ve maliyet hedefini birlikte sağlama olasılığı %\d+", sayfa)


def test_analizden_sonra_ayarli_model_ve_belirsizlik_bandi(ortam, ayarli_model):
    istemci, _, klasor = ortam
    ayarli_model.json_yaz(klasor / "model.json")
    sayfa = metin(istemci.get("/", query_string=R1_FORM))
    assert KURAMSAL_UYARI not in sayfa and ESKI_MODEL_UYARISI not in sayfa
    assert "Model: M4" in sayfa and "36 numune" in sayfa and "kaynak: iç sınama" in sayfa   # ana sonuç: iç sınama hatası
    assert "Gölgeli bant (%5–95)" in sayfa and "Belirsizlik bandı" not in sayfa  # gösterge SVG içinde


def test_katalog_modelden_yeniyse_uyari(ortam, ayarli_model):
    istemci, _, klasor = ortam
    model = ayarli_model.json_yaz(klasor / "model.json")
    n, a = sentetik_katalog_yaz(klasor / "lit")
    zaman = model.stat().st_mtime + 10
    os.utime(n, (zaman, zaman))
    assert ESKI_MODEL_UYARISI in metin(istemci.get("/", query_string=R1_FORM))
    os.utime(n, (zaman - 20, zaman - 20)), os.utime(a, (zaman - 20, zaman - 20))
    assert ESKI_MODEL_UYARISI not in metin(istemci.get("/", query_string=R1_FORM))


def test_parti_nemi_tartimi_degistirir_alfayi_degistirmez(ortam):
    istemci, *_ = ortam
    nem4 = metin(istemci.get("/", query_string=R1_FORM))
    nem8 = metin(istemci.get("/", query_string={**R1_FORM, "nem": "8"}))
    assert "624,00 g" in nem4 and "648,00 g" in nem8          # 600 g kuru talaş × 1,08
    assert "Parti: talaş nemi %8" in nem8
    al = lambda s: s.split("ortalama α = ")[1][:20]          # noqa: E731
    assert al(nem4) == al(nem8)


def test_parti_tane_boyutu_alfa_farkini_gosterir(ortam):
    istemci, *_ = ortam
    assert "Bu parti" not in metin(istemci.get("/", query_string=R1_FORM))
    sayfa = metin(istemci.get("/", query_string={**R1_FORM, "tane": "1", "ref_tane": "1,5"}))
    assert re.search(r"Bu parti: tane boyutu 1 mm \(reçetede 1,5 mm\) → beklenen ortalama α 0,\d\d → 0,\d\d", sayfa)


def test_kayitli_recete_partiyle_karsilastirilir(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/?recete=S1"))
    assert 'name="ref_tane" value="1.5"' in sayfa


def test_levha_olcusu_akustigi_degil_tartimi_degistirir(ortam):
    istemci, *_ = ortam
    buyuk = html(istemci.get("/", query_string=R1_FORM))
    kucuk = html(istemci.get("/", query_string={**R1_FORM, "en": "150", "boy": "150"}))
    assert "156,00 g" in kucuk                              # 624 / 4
    al = lambda s: s.split("ortalama α = ")[1][:4]          # noqa: E731
    assert al(buyuk) == al(kucuk)


def test_kalinlik_akustigi_ve_tartimi_degistirir(ortam):
    istemci, *_ = ortam
    s20 = html(istemci.get("/", query_string=R1_FORM))
    s30 = html(istemci.get("/", query_string={**R1_FORM, "kalinlik": "30"}))
    assert "936,00 g" in s30                                # 624 × 30/20
    assert s20.split("ortalama α = ")[1][:4] != s30.split("ortalama α = ")[1][:4]


def test_duvara_dayali_sonuc_bilgi_amacli(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/", query_string={**R1_FORM, "bosluk": "0"}))
    assert "bilgi amaçlı" in sayfa and "hedef-kutusu notr" in sayfa


def test_elle_K_ve_model(ortam, ayarli_model):
    istemci, _, klasor = ortam
    sayfa = metin(istemci.get("/", query_string={**R1_FORM, "K": "5000"}))
    assert "(elle ayarlandı) · K = 5.000" in sayfa
    ayarli_model.json_yaz(klasor / "model.json")
    sayfa = metin(istemci.get("/", query_string={**R1_FORM, "model": "M1"}))
    # Başka model seçilince ayarlı K o modele ait olmadığından kuramsal K kullanılır
    assert "Model: M1" in sayfa and "(elle ayarlandı) · K = 180" in sayfa
    varsayilan = metin(istemci.get("/", query_string=R1_FORM))
    assert "Model: M4" in varsayilan                       # varsayılan her zaman model.json


@pytest.mark.parametrize("degisiklik, mesaj", [
    ({"yogunluk": "abc"}, "bir sayı değil"),
    ({"yogunluk": "4000"}, "Yoğunluk:"),          # iç alan adı değil, Türkçe etiket
    ({"kalinlik": "0"}, "Kalınlık:"),
    ({"en": "0"}, "Levha eni pozitif"),
    ({"kayip": "100"}, "Pres/kenar kaybı"),
    ({"K": "-1"}, "K katsayısı pozitif"),
])
def test_gecersiz_girdi(ortam, degisiklik, mesaj):
    istemci, *_ = ortam
    r = istemci.get("/", query_string={**R1_FORM, **degisiklik})
    assert r.status_code == 400 and mesaj in html(r)
    assert "Tartım listesi" not in html(r)


def test_aralik_disi_uyari_kullanici_biriminde(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/", query_string={**R1_FORM, "b": "10"}))
    assert "Bağlayıcı oranı: 10 %" in sayfa


def test_kayitli_recete_yuklenir(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/?recete=S3"))
    assert 'name="yogunluk" value="400"' in sayfa


# ----- Reçete kaydetme -----

def test_yeni_recete_kaydedilir_ve_guncellenir(ortam):
    istemci, dosya, *_ = ortam
    r = istemci.post("/recete/kaydet", data={**R1_FORM, "ad": "S4", "kalinlik": "30"}, follow_redirects=True)
    assert "S4 kaydedildi" in html(r)
    assert receteler(dosya)["S4"]["kalinlik_mm"] == 30
    assert receteler(dosya)["S4"]["tane_boyutu_mm"] == 1.5          # "1,5" → 1.5
    r = istemci.post("/recete/kaydet", data={**R1_FORM, "ad": "S4", "kalinlik": "35"}, follow_redirects=True)
    assert "S4 güncellendi" in html(r)
    assert receteler(dosya)["S4"]["kalinlik_mm"] == 35


@pytest.mark.parametrize("ad", ["S 4", "../x", "cok-uzun-bir-recete-adi-burada"])
def test_gecersiz_recete_adi(ortam, ad):
    istemci, dosya, *_ = ortam
    once = receteler(dosya)
    r = istemci.post("/recete/kaydet", data={**R1_FORM, "ad": ad}, follow_redirects=True)
    assert "kaydedilmedi" in html(r) and receteler(dosya) == once


def test_gecersiz_degerli_recete_kaydedilmez(ortam):
    istemci, dosya, *_ = ortam
    once = receteler(dosya)
    r = istemci.post("/recete/kaydet", data={**R1_FORM, "ad": "S9", "yogunluk": "4000"}, follow_redirects=True)
    assert "kaydedilmedi" in html(r) and receteler(dosya) == once


def test_recete_silinir(ortam):
    istemci, dosya, *_ = ortam
    istemci.post("/recete/S2/sil")
    assert "S2" not in receteler(dosya)


def test_recete_kilitsiz_guncellenir_ve_silinir(ortam):
    istemci, dosya, *_ = ortam
    r = istemci.post("/recete/kaydet", data={**R1_FORM, "ad": "S1", "yogunluk": "330"}, follow_redirects=True)
    assert "S1 güncellendi" in html(r) and receteler(dosya)["S1"]["hedef_yogunluk_kgm3"] == 330
    assert "🔒" not in html(istemci.get("/?recete=S1"))
    istemci.post("/recete/S1/sil")
    assert "S1" not in receteler(dosya)


# ================= Rapor =================

def test_rapor_analiz_yokken_yonlendirir(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/rapor"))
    assert "Henüz analiz çalıştırılmadı" in sayfa
    assert istemci.get("/literatur/rapor").status_code == 302


# ================= Hata sayfası ve yardımcılar =================

def test_hata_sayfasi_aciklayici(ortam, monkeypatch):
    def bozuk(*a, **k):
        raise AttributeError("deneme hatası")

    monkeypatch.setattr(recete_deposu, "ham_receteler", bozuk)
    istemci, *_ = ortam
    istemci.application.config["PROPAGATE_EXCEPTIONS"] = False
    r = istemci.get("/")
    assert r.status_code == 500 and "AttributeError" in html(r) and "deneme hatası" in html(r)


def test_insan_dili():
    assert insan_dili("hedef_yogunluk: çok büyük") == "Yoğunluk: çok büyük"
    assert insan_dili("başka bir mesaj") == "başka bir mesaj"


def test_gercek_recete_dosyasi_gecerli():
    veri = json.loads(GERCEK_RECETELER.read_text(encoding="utf-8"))
    assert sorted(veri) == ["Oneri-A", "Oneri-B", "S1", "S2", "S3", "_aciklama"]
    for ad, yogunluk in (("S1", 320), ("S2", 240), ("S3", 400)):
        recete, uyarilar = recete_deposu.recete_getir(ad, GERCEK_RECETELER)
        assert recete.ad == ad and uyarilar == [] and veri[ad]["hedef_yogunluk_kgm3"] == yogunluk
        assert "simülasyon senaryosu" in veri[ad]["aciklama"].lower()
    # Öneri A / B: (yoğunluk, kalınlık mm, tane mm, hava boşluğu mm, bağlayıcı %), açıklama
    for ad, beklenen, aciklama in (
            ("Oneri-A", (240, 20, 1.0, 30, 20), "Öneri A: Kapsam içinde, ana kipte hedefi tutan en düşük maliyetli tarif."),
            ("Oneri-B", (240, 30, 1.0, 0, 20), "Öneri B: Duvara doğrudan montaj için.")):
        recete, uyarilar = recete_deposu.recete_getir(ad, GERCEK_RECETELER)
        h = veri[ad]
        assert uyarilar == [] and h["baglayici_turu"] == "sitrik_asit" and h["aciklama"] == aciklama
        assert (h["hedef_yogunluk_kgm3"], h["kalinlik_mm"], h["tane_boyutu_mm"], h["hava_boslugu_mm"],
                h["baglayici_yuzde"]) == beklenen


def test_m1_kuramsal_degerleri_elle_hesapla_uyusur(ortam):
    """M1 (Miki, toplam φ), K = 180: adım 2 ve 4'teki elle hesaplar."""
    istemci, *_ = ortam
    sayfa = metin(istemci.get("/", query_string={**R1_FORM, "model": "M1"}))
    assert "φ = 0,738" in sayfa and "σ = 248 Pa·s/m²" in sayfa and "Miki geçerlilik aralığı" in sayfa


def test_m4_ayarli_model_yokken_secilemez(ortam):
    istemci, *_ = ortam
    r = istemci.get("/", query_string={**R1_FORM, "model": "M4"})
    assert r.status_code == 400 and "Model:" in html(r)


def test_bilinmeyen_model_hata(ortam):
    istemci, *_ = ortam
    r = istemci.get("/", query_string={**R1_FORM, "model": "yok"})
    assert r.status_code == 400 and "Model:" in html(r)


# ================= Teknik föy =================

def test_teknik_foy_dort_montaj_ve_not(ortam):
    istemci, *_ = ortam
    r = istemci.get("/teknik-foy?recete=S1")
    sayfa = metin(r)
    assert r.status_code == 200 and "teknik föy · S1" in sayfa
    for montaj in ("duvara dayalı", "30 mm boşluk (hedef montajı)", "50 mm boşluk", "100 mm boşluk"):
        assert montaj in sayfa
    assert html(r).count("<tr class=") == 4 and "data:image/svg+xml;base64," in html(r)
    assert "Yoğunluk (tam kuru) 320 kg/m³" in sayfa and "Kuru talaş 5,33 kg" in sayfa
    assert re.search(r"m² maliyeti, medyan \(P5–P95\) [\d.]+ TL", sayfa)
    assert FOY_NOTU in sayfa and KURAMSAL_UYARI in sayfa
    assert "Tahmin hata payı: bilinmiyor" in sayfa


def tr3(x):
    return f"{x:.3f}".replace(".", ",")


def ic_seri(model):
    return len({o["seri"] for o in model.hata_kipleri["ic"]["ornekler"]})


def test_teknik_foy_ic_ve_dis_hatasini_ayirir(ortam, ayarli_model):
    istemci, _, klasor = ortam
    ayarli_model.json_yaz(klasor / "model.json")
    sayfa = metin(istemci.get("/teknik-foy?recete=S1"))
    assert (f"α aralığı ve olasılık iç sınama hatasına dayanır (MAE {tr3(ayarli_model.ic_mae)}; {ic_seri(ayarli_model)} seri). "
            f"Dış sınamada hata daha büyüktür (MAE {tr3(ayarli_model.dis_mae)}); bu aralık onu kapsamaz.") in sayfa
    md = istemci.get("/teknik-foy.md?recete=S1").get_data(as_text=True)
    assert "bu aralık onu kapsamaz" in md and "Tahmin hata payı" not in md
    assert "Model M4" in sayfa and "Katalogdaki numune sayısı 36" in sayfa and KURAMSAL_UYARI not in sayfa


def test_teknik_foy_dis_sinama_yoksa_ic_sinamadan(ortam, ayarli_model):
    istemci, _, klasor = ortam
    dataclasses.replace(ayarli_model, dis_mae=None).json_yaz(klasor / "model.json")
    sayfa = metin(istemci.get("/teknik-foy?recete=S1"))
    assert f"iç sınama hatasına dayanır (MAE {tr3(ayarli_model.ic_mae)}; {ic_seri(ayarli_model)} seri). Dış sınama verisi yok." in sayfa
    assert "Dış sınama MAE dış sınama yok" in sayfa


def test_teknik_foy_katalog_degisince_uyari(ortam, ayarli_model):
    istemci, _, klasor = ortam
    model = ayarli_model.json_yaz(klasor / "model.json")
    n, a = sentetik_katalog_yaz(klasor / "lit")
    os.utime(a, (model.stat().st_mtime + 10,) * 2)
    assert ESKI_MODEL_UYARISI in metin(istemci.get("/teknik-foy?recete=S1"))


def test_teknik_foy_markdown_indirilir(ortam):
    istemci, *_ = ortam
    r = istemci.get("/teknik-foy.md?recete=S2")
    assert r.status_code == 200 and "attachment; filename=teknik_foy_S2.md" in r.headers["Content-Disposition"]
    md = html(r)
    assert md.startswith("# Talaş akustik panel · teknik föy · S2")
    for montaj in ("| duvara dayalı |", "| 30 mm boşluk (hedef montajı) |", "| 50 mm boşluk |", "| 100 mm boşluk |"):
        assert montaj in md
    assert FOY_NOTU in md and "| 240 kg/m³ |" in md


def test_simulasyondan_teknik_foy_ayni_recete(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/", query_string={**R1_FORM, "kalinlik": "30", "model": "M1", "K": "900"}))
    adres = re.search(r'href="(/teknik-foy\?[^"]+)"', sayfa).group(1).replace("&amp;", "&")
    assert "kalinlik=30" in adres and "K=" not in adres and "model=" not in adres
    foy = metin(istemci.get(adres))
    assert "Kalınlık 30 mm" in foy and "Model M3" in foy        # föy her zaman varsayılan modelle


def test_teknik_foy_gecersiz_girdi(ortam):
    istemci, *_ = ortam
    r = istemci.get("/teknik-foy", query_string={**R1_FORM, "yogunluk": "abc"})
    assert r.status_code == 400 and "bir sayı değil" in html(r)
    assert istemci.get("/teknik-foy.md", query_string={**R1_FORM, "yogunluk": "abc"}).status_code == 400


# ================= Model hatası: ana sonuç ve temkinli kip =================

def test_simulasyon_temkinli_olasilik_ve_hata_ayrimi(ortam, ayarli_model):
    istemci, _, klasor = ortam
    ayarli_model.json_yaz(klasor / "model.json")
    sayfa = metin(istemci.get("/", query_string=R1_FORM))
    bantlar = np.array(sabitler.DEGERLENDIRME_BANTLARI, dtype=float)
    beklenen = H.hedef_tahminleri(M.PanelGirdisi(400, 0.020, 0.0015, 0.030, "sitrik_asit", 0.20), ayarli_model,
                                  n=N_DENEME, frekanslar=bantlar, kipler=("ic", "temkinli"))
    yuzde = lambda x: f"%{100 * x:.0f}"  # noqa: E731
    assert f"hedefi tutma olasılığı {yuzde(beklenen['ic'].p_akustik)} (temkinli: {yuzde(beklenen['temkinli'].p_akustik)})" in sayfa
    assert "bu aralık onu kapsamaz" in sayfa


def test_elle_ayarlanan_modelde_temkinli_gosterilmez(ortam, ayarli_model):
    istemci, _, klasor = ortam
    ayarli_model.json_yaz(klasor / "model.json")
    sayfa = metin(istemci.get("/", query_string={**R1_FORM, "K": "9000"}))
    assert "(temkinli:" not in sayfa and "α aralığına model hatası eklenmedi" in sayfa


def test_eski_model_json_dis_sinamaya_dayandigini_soyler(ortam, ayarli_model):
    istemci, _, klasor = ortam
    eski = dataclasses.replace(ayarli_model, hata_kipleri={}, hata_kaynagi="dış sınama (aktarım)",
                               hata_ornekleri=[o["hata"] for o in ayarli_model.hata_kipleri["dis"]["ornekler"]])
    eski.json_yaz(klasor / "model.json")
    sayfa = metin(istemci.get("/", query_string=R1_FORM))
    assert "(temkinli:" not in sayfa and "α aralığı ve olasılık dış sınama hatasına dayanır" in sayfa


# ================= Kapsam etiketi =================

def _kapsamli(model, yogunluk_araligi):
    """Sentetik modele elle reçete kapsamı (R1: 400 kg/m³, 20 mm, 1,5 mm, 30 mm boşluk)."""
    recete = {"yogunluk": list(yogunluk_araligi), "kalinlik": [0.020, 0.040],
              "tane_boyutu": [0.001, 0.004], "hava_boslugu": [0.0, 0.030]}
    return dataclasses.replace(model, kapsam={"recete": recete, "model": None, "numuneler": ["x"]})


def test_kapsam_disinda_hedef_kutusu_yesil_olmaz(ortam, ayarli_model):
    istemci, _, klasor = ortam
    _kapsamli(ayarli_model, (100.0, 300.0)).json_yaz(klasor / "model.json")
    # 320 kg/m³, 30 mm: sentetik modelde hedefi tutar (ᾱ ≈ 0,65) ama yoğunluk kapsam dışında
    r = istemci.get("/", query_string={**R1_FORM, "yogunluk": "320", "kalinlik": "30"})
    assert 'class="hedef-kutusu kapsam-disi' in html(r) and 'class="hedef-kutusu basari' not in html(r)
    sayfa = metin(r)
    assert "Kapsam dışı — ekstrapolasyon: yoğunluk" in sayfa
    assert "Tahmine göre hedef karşılanıyor (kapsam dışı, doğrulanmamış)" in sayfa
    assert "Kapsam dışı (reçete dışı; dışarıda: yoğunluk)" in sayfa and "yoğunluk 100–300 kg/m³" in sayfa


def test_kapsam_icinde_etiket_yok(ortam, ayarli_model):
    istemci, _, klasor = ortam
    _kapsamli(ayarli_model, (100.0, 400.0)).json_yaz(klasor / "model.json")
    r = istemci.get("/", query_string=R1_FORM)
    assert "kapsam-disi" not in html(r) and "Kapsam dışı" not in metin(r)
    assert re.search(r'class="hedef-kutusu (basari|hata)', html(r))
    assert "Tahmine göre" not in metin(r) and re.search(r"Hedef karşılan(ıyor|mıyor)", metin(r))


def test_kapsam_disinda_hedef_tutulmuyorsa_baslik(ortam, ayarli_model):
    istemci, _, klasor = ortam
    _kapsamli(ayarli_model, (100.0, 300.0)).json_yaz(klasor / "model.json")
    sayfa = metin(istemci.get("/", query_string={**R1_FORM, "bosluk": "0"}))   # 400 kg/m³, duvara dayalı
    assert "Tahmine göre hedef karşılanmıyor (kapsam dışı)" in sayfa
    assert "Hedef karşılanmıyor" not in sayfa and "karşılanıyor" not in sayfa


def test_teknik_foyde_kapsam_satiri(ortam, ayarli_model):
    istemci, _, klasor = ortam
    _kapsamli(ayarli_model, (100.0, 400.0)).json_yaz(klasor / "model.json")
    sayfa = metin(istemci.get("/teknik-foy?recete=S1"))        # S1: 320 kg/m³, 30 mm hedef montajı
    assert "Kapsam (30 mm boşluk) kapsam içi" in sayfa
    assert "reçete dışı: hava boşluğu" in sayfa                 # 50 ve 100 mm montajları
    md = istemci.get("/teknik-foy.md?recete=S1").get_data(as_text=True)
    assert "- Kapsam (30 mm boşluk): kapsam içi" in md and "| Kapsam |" in md


# ---------------- Geçerlilik: eğri notu ve "Ne zaman güvenilir?" ----------------

from talas_akustik.arayuz.web import EGRI_NOTU, gecerlilik_metni  # noqa: E402


def test_egri_notu_simulasyon_ve_foyde(ortam):
    istemci, *_ = ortam
    sim = istemci.get("/?recete=S1&hesapla=1")
    s = html(sim)
    assert EGRI_NOTU in s and s.index("Ses yutma katsayısının frekansa göre tahmini") < s.index(EGRI_NOTU)
    assert 'class="hedef-kutusu' in s and "ortalama α =" in metin(sim)          # hedef kutusu ve ᾱ yerinde
    foy = html(istemci.get("/teknik-foy?recete=S1"))
    assert EGRI_NOTU in foy and foy.index("Dört montaj için beklenen ses yutma eğrileri") < foy.index(EGRI_NOTU)
    md = istemci.get("/teknik-foy.md?recete=S1").get_data(as_text=True)
    assert EGRI_NOTU in md and md.index("## Montaja göre") < md.index(EGRI_NOTU) < md.index("## Malzeme")


def test_ne_zaman_guvenilir_model_jsondan(ortam, ayarli_model):
    istemci, _, klasor = ortam
    ayarli_model.json_yaz(klasor / "model.json")
    beklenen = gecerlilik_metni(H.model_yukle(klasor / "model.json"))
    r = ayarli_model.kapsam["recete"]
    assert f"kalınlık {r['kalinlik'][0]*1000:g}–{r['kalinlik'][1]*1000:g} mm" in beklenen
    assert "φ " in beklenen and "σ " in beklenen
    (klasor / "cikti").mkdir()
    (klasor / "cikti" / "rapor.md").write_text("# R\n\n## 3. Kalibrasyon ve sınama\n\n## 4. Geçerlilik aralığı\n\nx\n",
                                               encoding="utf-8")
    sayfa = html(istemci.get("/rapor"))        # literatür sayfası: test_literatur_web.py
    assert "Ne zaman güvenilir?" in sayfa and beklenen in sayfa and 'href="/rapor#gecerlilik"' in sayfa
    assert '<h2 id="gecerlilik">4. Geçerlilik aralığı</h2>' in sayfa


def test_ne_zaman_guvenilir_kuramsal_modelde_sayisiz(ortam):
    istemci, _, klasor = ortam
    (klasor / "cikti").mkdir()
    (klasor / "cikti" / "rapor.md").write_text("# R\n\n## 3. Kalibrasyon ve sınama\n", encoding="utf-8")
    sayfa = html(istemci.get("/rapor"))
    assert "Ne zaman güvenilir?" in sayfa and "Analiz çalıştırılınca sınırlar burada gösterilir." in sayfa
