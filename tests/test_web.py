"""Web arayüzü testleri: Simülasyon, Doğrulama, Rapor (Flask test istemcisi; tarayıcı açılmaz).

Her test kendi geçici reçete dosyası, tahmin ve ölçüm klasörüyle çalışır;
gerçek veri/ klasörüne dokunulmaz.
"""

import io
import json
import shutil
from pathlib import Path

import pytest

from talas_akustik.arayuz.web import create_app, insan_dili
from talas_akustik.girdiler import recete_deposu
from tests.sentetik_olcum import sentetik_csv_yaz

GERCEK_RECETELER = Path(__file__).resolve().parents[1] / "veri" / "receteler.json"

# Rapor §4.3 örneği, 30 mm boşlukla (resmî hedef montajı)
R1_FORM = dict(hesapla=1, baglayici="sitrik_asit", b="20", yogunluk="400", kalinlik="20", bosluk="30",
               en="300", boy="300", tane="1,5", nem="4", cozelti="50", kayip="0", K="")


@pytest.fixture
def ortam(tmp_path):
    recete_dosyasi = tmp_path / "receteler.json"
    shutil.copy(GERCEK_RECETELER, recete_dosyasi)
    tahminler, olcumler = tmp_path / "tahminler", tmp_path / "olcumler"
    tahminler.mkdir(), olcumler.mkdir()
    app = create_app({"TESTING": True, "RECETE_DOSYASI": recete_dosyasi,
                      "TAHMIN_KLASORU": tahminler, "OLCUM_KLASORU": olcumler})
    return app.test_client(), recete_dosyasi, tahminler, olcumler


def receteler(dosya):
    return recete_deposu.ham_receteler(dosya)


def html(r):
    return r.get_data(as_text=True)


# ================= Menü =================

def test_uc_sekme_acilir(ortam):
    istemci, *_ = ortam
    for adres in ("/", "/dogrulama", "/rapor"):
        assert istemci.get(adres).status_code == 200, adres
    menu = html(istemci.get("/"))
    for ad in ("Simülasyon", "Doğrulama", "Rapor"):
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
    assert "Sonuçlar yalnızca teorik" in sayfa              # kalibrasyon yok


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
    sayfa = html(istemci.get("/?recete=RD"))
    assert 'name="yogunluk" value="500"' in sayfa


# ----- Reçete kaydetme -----

def test_yeni_recete_kaydedilir_ve_guncellenir(ortam):
    istemci, dosya, *_ = ortam
    r = istemci.post("/recete/kaydet", data={**R1_FORM, "ad": "R3", "kalinlik": "30"}, follow_redirects=True)
    assert "R3 kaydedildi" in html(r)
    assert receteler(dosya)["R3"]["kalinlik_mm"] == 30
    assert receteler(dosya)["R3"]["tane_boyutu_mm"] == 1.5          # "1,5" → 1.5
    r = istemci.post("/recete/kaydet", data={**R1_FORM, "ad": "R3", "kalinlik": "35"}, follow_redirects=True)
    assert "R3 güncellendi" in html(r)
    assert receteler(dosya)["R3"]["kalinlik_mm"] == 35


@pytest.mark.parametrize("ad", ["R 3", "../x", "cok-uzun-bir-recete-adi-burada"])
def test_gecersiz_recete_adi(ortam, ad):
    istemci, dosya, *_ = ortam
    once = receteler(dosya)
    r = istemci.post("/recete/kaydet", data={**R1_FORM, "ad": ad}, follow_redirects=True)
    assert "kaydedilmedi" in html(r) and receteler(dosya) == once


def test_gecersiz_degerli_recete_kaydedilmez(ortam):
    istemci, dosya, *_ = ortam
    once = receteler(dosya)
    r = istemci.post("/recete/kaydet", data={**R1_FORM, "ad": "R9", "yogunluk": "4000"}, follow_redirects=True)
    assert "kaydedilmedi" in html(r) and receteler(dosya) == once


def test_recete_silinir(ortam):
    istemci, dosya, *_ = ortam
    istemci.post("/recete/R2/sil")
    assert "R2" not in receteler(dosya)


def test_kor_tahmini_olan_recete_kilitli(ortam):
    istemci, dosya, tahminler, _ = ortam
    istemci.post("/kor-tahmin/R1")
    once = receteler(dosya)["R1"]
    r = istemci.post("/recete/kaydet", data={**R1_FORM, "ad": "R1", "yogunluk": "380"}, follow_redirects=True)
    assert "değiştirilemez" in html(r) and receteler(dosya)["R1"] == once
    istemci.post("/recete/R1/sil")
    assert "R1" in receteler(dosya)
    sayfa = html(istemci.get("/?recete=R1"))
    assert "R1 🔒" in sayfa and "reçetesini sil" not in sayfa


# ================= Doğrulama =================

def test_kor_tahmin_sekiz_kayit(ortam):
    """2 model (Miki, JCA) × 2 K × 2 montaj."""
    istemci, _, tahminler, _ = ortam
    r = istemci.post("/kor-tahmin/R1", follow_redirects=True)
    assert "8 kör tahmin kaydedildi" in html(r)
    adlar = sorted(p.name.rsplit("_", 1)[0] for p in tahminler.glob("*.json"))
    assert adlar == ["R1_kor_K1_K180", "R1_kor_K1_K180_JCA", "R1_kor_K1_K720", "R1_kor_K1_K720_JCA",
                     "R1_kor_K2_K180", "R1_kor_K2_K180_JCA", "R1_kor_K2_K720", "R1_kor_K2_K720_JCA"]
    r = istemci.post("/kor-tahmin/R1", follow_redirects=True)
    assert "zaten kaydedilmiş" in html(r) and len(list(tahminler.glob("*.json"))) == 8
    assert html(istemci.get("/dogrulama")).count("SHA-256:") == 8


def test_kor_tahmin_get_ile_kaydedilmez(ortam):
    istemci, _, tahminler, _ = ortam
    assert istemci.get("/kor-tahmin/R1").status_code == 405
    assert not list(tahminler.glob("*.json"))


def test_bozuk_kor_kayit_gosterilir(ortam):
    istemci, _, tahminler, _ = ortam
    istemci.post("/kor-tahmin/R1")
    dosya = next(tahminler.glob("R1_kor_K1_K180_*.json"))
    dosya.write_text(dosya.read_text(encoding="utf-8").replace('"K": 180.0', '"K": 2500.0'), encoding="utf-8")
    assert "parmak iziyle uyuşmuyor" in html(istemci.get("/dogrulama"))


def _yukle(istemci, tur, icerik: bytes, ad="dosya.csv"):
    return istemci.post("/olcumler/yukle", data={"tur": tur, "dosya": (io.BytesIO(icerik), ad)},
                        content_type="multipart/form-data", follow_redirects=True)


def test_olcum_yukleme_ve_yedek(ortam, tmp_path):
    istemci, _, _, olcumler = ortam
    kaynak = tmp_path / "kaynak"
    sentetik_csv_yaz(kaynak)
    assert "yüklendi" in html(_yukle(istemci, "numuneler", (kaynak / "numuneler.csv").read_bytes()))
    _yukle(istemci, "alfa", (kaynak / "alfa_olcumleri.csv").read_bytes())
    _yukle(istemci, "numuneler", (kaynak / "numuneler.csv").read_bytes())
    assert list(olcumler.glob("numuneler.yedek-*.csv"))
    sayfa = html(istemci.get("/dogrulama"))
    assert "Ayarlı K = <strong>2." in sayfa


def test_hatali_olcum_dosyasi_eskisini_bozmaz(ortam):
    istemci, _, _, olcumler = ortam
    sentetik_csv_yaz(olcumler)
    once = (olcumler / "numuneler.csv").read_text(encoding="utf-8")
    assert "yüklenmedi" in html(_yukle(istemci, "numuneler", b"recete,numune\nR1,1\n"))
    assert (olcumler / "numuneler.csv").read_text(encoding="utf-8") == once
    assert len(list(olcumler.glob("*.csv"))) == 2


def test_csv_olmayan_dosya(ortam):
    istemci, *_ = ortam
    assert "Yalnızca .csv" in html(_yukle(istemci, "alfa", b"x", ad="olcum.xlsx"))


def test_sablon_indir(ortam):
    istemci, *_ = ortam
    assert html(istemci.get("/olcumler/sablon/alfa")).startswith("recete,numune,kosul,tekrar,frekans_hz,alfa")
    assert istemci.get("/olcumler/sablon/yok").status_code == 404


def test_dogrulama_veri_yokken_ve_varken(ortam):
    istemci, _, _, olcumler = ortam
    assert "Koşul 1 ölçümleri gerekiyor" in html(istemci.get("/dogrulama"))
    assert istemci.get("/grafik/kalibrasyon.png").status_code == 404
    sentetik_csv_yaz(olcumler)
    sayfa = html(istemci.get("/dogrulama"))
    assert "Ayarlı model" in sayfa and sayfa.count("data:image/svg+xml;base64,") >= 4
    assert istemci.get("/grafik/dogrulama.png").mimetype == "image/png"


def test_kalibrasyondan_sonra_simulasyon_ayarli_K_kullanir(ortam):
    istemci, _, _, olcumler = ortam
    assert "(teorik)" in html(istemci.get("/", query_string=R1_FORM))
    sentetik_csv_yaz(olcumler, K_gercek=2500)
    sayfa = html(istemci.get("/", query_string=R1_FORM))
    assert "(ölçümlerle ayarlandı)" in sayfa and "Sonuçlar yalnızca teorik" not in sayfa
    assert "K = 2." in sayfa


# ================= Rapor =================

def test_rapor(ortam):
    istemci, _, _, olcumler = ortam
    sentetik_csv_yaz(olcumler)
    assert "<table>" in html(istemci.get("/rapor"))
    md = istemci.get("/rapor.md")
    assert "attachment" in md.headers["Content-Disposition"]
    assert html(md).startswith("# Akustik simülasyon aracı")


# ================= Hata sayfası ve yardımcılar =================

def test_hata_sayfasi_aciklayici(ortam, monkeypatch):
    from talas_akustik.ciktilar import rapor as rapor_modulu

    def bozuk(*a, **k):
        raise AttributeError("deneme hatası")

    monkeypatch.setattr(rapor_modulu, "proje_durumu", bozuk)
    istemci, *_ = ortam
    istemci.application.config["PROPAGATE_EXCEPTIONS"] = False
    r = istemci.get("/dogrulama")
    assert r.status_code == 500 and "AttributeError" in html(r) and "deneme hatası" in html(r)


def test_insan_dili():
    assert insan_dili("hedef_yogunluk: çok büyük") == "Yoğunluk: çok büyük"
    assert insan_dili("başka bir mesaj") == "başka bir mesaj"


def test_gercek_recete_dosyasi_gecerli():
    veri = json.loads(GERCEK_RECETELER.read_text(encoding="utf-8"))
    for ad in ("R1", "R2", "RD"):
        recete, uyarilar = recete_deposu.recete_getir(ad, GERCEK_RECETELER)
        assert recete.ad == ad and uyarilar == []
    assert veri["RD"]["hedef_yogunluk_kgm3"] == 500

def test_jca_modeli_ve_belirsizlik_bandi(ortam):
    istemci, *_ = ortam
    sayfa = html(istemci.get("/", query_string={**R1_FORM, "model": "jca", "K": "3000"}))
    assert "JCA (tanecikli kapanış)" in sayfa and "Gölgeli bant" in sayfa


def test_bilinmeyen_model_hata(ortam):
    istemci, *_ = ortam
    r = istemci.get("/", query_string={**R1_FORM, "model": "yok"})
    assert r.status_code == 400 and "Model:" in html(r)
