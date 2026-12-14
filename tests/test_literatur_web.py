"""Web arayüzü: Literatür verisi sekmesi."""

import pytest

from talas_akustik.arayuz.web import create_app
from talas_akustik.literatur import katalog as KT
from tests.sentetik_literatur import sentetik_katalog_yaz

FORM = {
    "numune_id": "LASH-1", "kaynak": "Lashgari 2024", "doi": "10.1016/j.apacoust.2024.109963",
    "tablo_sekil": "Tablo 4", "seri": "e2-20", "grup": "A", "rol": "kalibrasyon",
    "malzeme": "odun yongasi", "yapi": "bagli", "baglayici": "pva", "baglayici_orani_yuzde": "7,5",
    "yogunluk_kgm3": "200", "kalinlik_mm": "20", "tane_alt_mm": "1", "tane_ust_mm": "2", "hava_boslugu_mm": "",
    "gozeneklilik": "0,68", "gozeneklilik_yontem": "olculen", "sigma_pa_s_m2": "5880", "sigma_yontem": "olculen",
    "tortuosite": "", "tortuosite_yontem": "", "viskoz_uzunluk_um": "", "viskoz_uzunluk_yontem": "",
    "isil_uzunluk_um": "", "isil_uzunluk_yontem": "", "olcum_turu": "dik", "veri_kaynagi": "tablo",
    "okuma_belirsizligi": "", "notlar": "",
    "alfa_metni": "250\t0,12\n500\t0,35\n1000\t0,71\n2000\t0,90", "model_metni": "",
}


@pytest.fixture
def ortam(tmp_path):
    app = create_app({"TESTING": True, "LITERATUR_KLASORU": tmp_path / "lit", "LITERATUR_CIKTI": tmp_path / "cikti",
                      "RECETE_DOSYASI": tmp_path / "r.json", "TAHMIN_KLASORU": tmp_path / "t",
                      "OLCUM_KLASORU": tmp_path / "o"})
    return app.test_client(), tmp_path / "lit"


def html(r):
    return r.get_data(as_text=True)


def test_bos_sayfa_acilir(ortam):
    istemci, _ = ortam
    sayfa = html(istemci.get("/literatur"))
    assert "Henüz numune yok" in sayfa and "Literatür verisi" in sayfa


def test_numune_kaydedilir_ve_katalog_gecerli(ortam):
    istemci, klasor = ortam
    r = istemci.post("/literatur/kaydet", data=FORM, follow_redirects=True)
    assert "LASH-1 kaydedildi (4 frekans noktası)" in html(r)
    k = KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")
    n = k["LASH-1"]
    assert n.gozeneklilik.deger == pytest.approx(0.68) and n.baglayici_orani == pytest.approx(0.075)
    assert list(n.alfa) == pytest.approx([0.12, 0.35, 0.71, 0.90])
    assert (klasor / "numuneler.csv").read_bytes().startswith(b"\xef\xbb\xbf")     # Excel için BOM
    assert "0,68" in (klasor / "numuneler.csv").read_text(encoding="utf-8-sig")     # ondalık virgül


def test_webplotdigitizer_bicimi(ortam):
    istemci, klasor = ortam
    istemci.post("/literatur/kaydet", data={**FORM, "alfa_metni": "251.3,0.118\n498.7,0.352\n"})
    k = KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")
    assert list(k["LASH-1"].frekanslar) == pytest.approx([251.3, 498.7])


@pytest.mark.parametrize("degisiklik, mesaj", [
    ({"gozeneklilik": "68"}, "0–1"),
    ({"sigma_yontem": ""}, "yöntemi yazılmamış"),
    ({"alfa_metni": ""}, "eğrisi"),
    ({"alfa_metni": "500 0,3 9"}, "iki sayı"),
    ({"yogunluk_kgm3": "iki yüz"}, "sayı değil"),
    ({"grup": "C"}, "C grubu"),
])
def test_hatali_giris_kaydedilmez_ve_form_korunur(ortam, degisiklik, mesaj):
    istemci, klasor = ortam
    r = istemci.post("/literatur/kaydet", data={**FORM, **degisiklik})
    assert r.status_code == 400 and mesaj in html(r)
    assert 'value="Lashgari 2024"' in html(r)
    assert not (klasor / "numuneler.csv").exists()


def test_ayni_kimlik_ikinci_kez_eklenemez(ortam):
    istemci, _ = ortam
    istemci.post("/literatur/kaydet", data=FORM)
    r = istemci.post("/literatur/kaydet", data=FORM)
    assert r.status_code == 400 and "zaten var" in html(r)


def test_duzenleme_ve_yeniden_adlandirma(ortam):
    istemci, klasor = ortam
    istemci.post("/literatur/kaydet", data=FORM)
    assert "0,35" in html(istemci.get("/literatur?duzenle=LASH-1"))
    istemci.post("/literatur/kaydet", data={**FORM, "eski_id": "LASH-1", "numune_id": "LASH-2", "rol": "ic_sinama_1",
                                            "seri": "e4-20"})
    k = KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")
    assert list(k) == ["LASH-2"] and k["LASH-2"].rol == "ic_sinama_1"


def test_silme(ortam):
    istemci, klasor = ortam
    istemci.post("/literatur/kaydet", data=FORM)
    istemci.post("/literatur/kaydet", data={**FORM, "numune_id": "LASH-3", "seri": "e3-20"})
    istemci.post("/literatur/LASH-1/sil")
    k = KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")
    assert list(k) == ["LASH-3"] and (klasor / "numuneler.csv.yedek").exists()


def test_izinsiz_dosya_indirilemez(ortam):
    istemci, _ = ortam
    assert istemci.get("/literatur/dosya/..%2Fr.json").status_code == 404
    assert istemci.get("/literatur/dosya/gizli.txt").status_code == 404


def test_analiz_dugmesi_rapor_uretir(ortam):
    istemci, klasor = ortam
    sentetik_katalog_yaz(klasor)
    r = istemci.post("/literatur/analiz", follow_redirects=True)
    sayfa = html(r)
    assert "Analiz tamamlandı" in sayfa and "Kalibrasyon ve sınama" in sayfa
    assert istemci.get("/literatur/dosya/sinama_M4.png").status_code == 200
    assert istemci.get("/literatur/dosya/senaryolar.csv").status_code == 200


def test_kaydedilen_dosyada_kural_satirlari_kalir(ortam):
    """Excel'de doğrudan dolduran da kuralları görsün; okuyucu bu satırları atlar."""
    istemci, klasor = ortam
    istemci.post("/literatur/kaydet", data=FORM)
    numune_metni = (klasor / "numuneler.csv").read_text(encoding="utf-8-sig")
    assert numune_metni.startswith("# Literatür numune kataloğu") and "0 yazılmaz" in numune_metni
    assert (klasor / "alfa.csv").read_text(encoding="utf-8-sig").startswith("# Her (numune")
    assert list(KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")) == ["LASH-1"]


def test_bos_katalogla_analiz_calistirilmaz(ortam):
    istemci, klasor = ortam
    istemci.post("/literatur/kaydet", data=FORM)
    istemci.post("/literatur/LASH-1/sil")
    r = istemci.post("/literatur/analiz", follow_redirects=True)
    assert "Katalog boş" in html(r) and "Analiz tamamlandı" not in html(r)


def test_eski_analiz_ciktilari_temizlenir(ortam, tmp_path):
    """Yeni analiz senaryo üretmezse eski senaryolar.csv indirilemez ve düğmesi görünmez."""
    istemci, klasor = ortam
    sentetik_katalog_yaz(klasor)
    istemci.post("/literatur/analiz")
    assert istemci.get("/literatur/dosya/senaryolar.csv").status_code == 200
    # Yalnızca kalibrasyon numuneleri kalsın: model seçilemez, senaryo üretilmez.
    katalog = KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")
    for nid, n in katalog.items():
        if n.rol != "kalibrasyon":
            istemci.post(f"/literatur/{nid}/sil")
    sayfa = html(istemci.post("/literatur/analiz", follow_redirects=True))
    assert "Analiz tamamlandı" in sayfa and ">senaryolar.csv<" not in sayfa
    assert istemci.get("/literatur/dosya/senaryolar.csv").status_code == 404
    assert istemci.get("/literatur/dosya/sinama_M4.png").status_code == 404
