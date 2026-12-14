"""Web arayüzü testleri: Simülasyon ve Rapor (Flask test istemcisi; tarayıcı açılmaz).

Her test kendi geçici reçete dosyası ve literatür klasörleriyle çalışır;
gerçek veri/ klasörüne dokunulmaz.
"""

import json
import shutil
from pathlib import Path

import pytest

from talas_akustik.arayuz.web import create_app, insan_dili
from talas_akustik.girdiler import recete_deposu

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


def receteler(dosya):
    return recete_deposu.ham_receteler(dosya)


def html(r):
    return r.get_data(as_text=True)


# ================= Menü =================

def test_sekmeler_acilir(ortam):
    istemci, *_ = ortam
    for adres in ("/", "/literatur", "/rapor"):
        assert istemci.get(adres).status_code == 200, adres
    menu = html(istemci.get("/"))
    for ad in ("Simülasyon", "Literatür verisi", "Rapor"):
        assert ad in menu


# ================= Simülasyon =================

def test_simulasyon_varsayilan_hemen_hesaplar(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/"))
    assert "data:image/svg+xml;base64," in sayfa
    assert "Tartım listesi" in sayfa and "624,00 g" in sayfa and "240,00 g" in sayfa   # Rapor §4.3


def test_simulasyon_tek_ekranda_akustik_ve_tartim(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/", query_string=R1_FORM))
    assert "Hedef karşılan" in sayfa                       # hedef kutusu
    assert "data:image/svg+xml;base64," in sayfa                # grafik
    assert "624,00 g" in sayfa and "240,00 g" in sayfa      # tartım
    assert "σ = 248 Pa·s/m²" in sayfa                       # adım 4 elle hesap
    assert "0,738" in sayfa                                 # adım 2 elle hesap
    assert "Sonuçlar yalnızca kuramsal" in sayfa            # model ayarlanmadı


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


def test_elle_K(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/", query_string={**R1_FORM, "K": "5000"}))
    assert "K = 5.000 (elle girildi)" in sayfa
    assert "ortalama α = 0,59" in sayfa and "Hedef karşılanıyor" in sayfa      # defter 6.1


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
    assert sorted(veri) == ["S1", "S2", "S3", "_aciklama"]
    for ad, yogunluk in (("S1", 320), ("S2", 240), ("S3", 400)):
        recete, uyarilar = recete_deposu.recete_getir(ad, GERCEK_RECETELER)
        assert recete.ad == ad and uyarilar == [] and veri[ad]["hedef_yogunluk_kgm3"] == yogunluk
        assert "simülasyon senaryosu" in veri[ad]["aciklama"].lower()


def test_jca_modeli_ve_belirsizlik_bandi(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/", query_string={**R1_FORM, "model": "jca", "K": "3000"}))
    assert "JCA (tanecikli kapanış)" in sayfa and "Gölgeli bant" in sayfa


def test_bilinmeyen_model_hata(ortam):
    istemci, *_ = ortam
    r = istemci.get("/", query_string={**R1_FORM, "model": "yok"})
    assert r.status_code == 400 and "Model:" in html(r)
