"""Web arayüzü: Literatür verisi sekmesi."""

import html as htmllib
import re
import shutil
import tempfile
from pathlib import Path

import pytest

from talas_akustik.arayuz import literatur_web as LW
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
                      "MODEL_DOSYASI": tmp_path / "model.json",
                      "RECETE_DOSYASI": tmp_path / "r.json"})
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
    assert istemci.get("/literatur/dosya/senaryolar_duyarlilik.csv").status_code == 200
    assert ">senaryolar_duyarlilik.csv<" in html(istemci.get("/rapor"))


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
    assert istemci.get("/literatur/dosya/senaryolar_duyarlilik.csv").status_code == 404
    assert ">senaryolar_duyarlilik.csv<" not in html(istemci.get("/rapor"))
    assert istemci.get("/literatur/dosya/sinama_M4.png").status_code == 404


# ================= Grup ve rol açıklamaları =================

GERCEK_KATALOG = Path(__file__).resolve().parents[1] / "veri" / "literatur"


def metin(r):
    sayfa = re.sub(r"<script.*?</script>", " ", html(r), flags=re.S)
    return htmllib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", sayfa)))


def kaydet(istemci, **degisiklik):
    return istemci.post("/literatur/kaydet", data={**FORM, **degisiklik}, follow_redirects=True)


def test_aciklama_kutusu_acik_ve_etiketler_anlasilir(ortam):
    istemci, _ = ortam
    sayfa = html(istemci.get("/literatur"))
    assert '<details open class="grup-rol-aciklama">' in sayfa
    m = metin(istemci.get("/literatur"))
    assert "Neden grup ve rol seçiyoruz?" in m and "Üç kural" in m and "ders çalışır (ayar)" in m
    for deger, etiket in [("kalibrasyon", "kalibrasyon — ayar (ders)"), ("ic_sinama_1", "iç sınama 1 — aynı kaynak, yeni seri"),
                          ("ic_sinama_2", "iç sınama 2 — yeni kalınlık"), ("dis_sinama", "dış sınama — başka malzeme"),
                          ("destek", "destek — hesaba girmez"), ("A", "A — ana veri (φ, σ ölçülmüş)"),
                          ("B", "B — sınama (yalnızca eğri)"), ("C", "C — yalnızca karşılaştırma")]:
        assert re.search(rf'<option value="{deger}" data-ipucu="[^"]+"[^>]*>{re.escape(etiket)}</option>', sayfa), deger


def test_ipucu_tek_kaynaktan_ve_javascriptsiz_gorunur(ortam):
    istemci, _ = ortam
    istemci.post("/literatur/kaydet", data={**FORM, "grup": "B", "rol": "dis_sinama"})
    sayfa = html(istemci.get("/literatur?duzenle=LASH-1"))
    # sunucunun yazdığı ipucu seçili değere ait ve açıklama kutusundaki cümleyle aynı
    for ad, deger in (("grup", "B"), ("rol", "dis_sinama")):
        cumle = (LW.GRUP_ACIKLAMA if ad == "grup" else LW.ROL_ACIKLAMA)[deger][2]
        assert f'id="ipucu-{ad}">{cumle}</small>' in sayfa
        assert sayfa.count(cumle) == 3          # kutu + ipucu + seçeneğin data-ipucu özniteliği


def test_secenek_degerleri_degismez(ortam):
    istemci, klasor = ortam
    kaydet(istemci)
    ham = (klasor / "numuneler.csv").read_text(encoding="utf-8-sig")
    assert ";A;kalibrasyon;" in ham and "ayar (ders)" not in ham


def test_gercek_katalog_aynen_okunur(ortam):
    istemci, klasor = ortam
    shutil.copytree(GERCEK_KATALOG, klasor, ignore=shutil.ignore_patterns("*.yedek"))
    k = KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")
    assert k["COT-ÇAM"].grup == "A" and k["COT-ÇAM"].rol == "kalibrasyon"
    sayfa = html(istemci.get("/literatur?duzenle=COT-ÇAM"))
    assert '<option value="kalibrasyon" data-ipucu="Program ayarını bu numunelerle yapar." selected>' in sayfa
    assert 'value="Tablo 1, 2, 4, 5; Şekil 8"' in sayfa


@pytest.mark.parametrize("degisiklik, uyari", [
    ({"sigma_pa_s_m2": "", "sigma_yontem": ""}, "A grubu için φ ve σ'nın ölçülmüş olması beklenir."),
    ({"grup": "B"}, "Kalibrasyon için φ ve σ gerekir; B grubu genellikle dış sınamadır."),
])
def test_tutarsizlik_uyarisi_kaydi_engellemez(ortam, degisiklik, uyari):
    istemci, klasor = ortam
    r = kaydet(istemci, **degisiklik)
    assert "LASH-1 kaydedildi" in metin(r) and f"LASH-1: {uyari}" in metin(r)
    assert "LASH-1" in KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")
    # düzenleme formunda da baştan görünür
    assert uyari in metin(istemci.get("/literatur?duzenle=LASH-1"))


def test_dis_sinama_ayni_kaynak_uyarisi(ortam):
    istemci, klasor = ortam
    kaydet(istemci)
    r = kaydet(istemci, numune_id="LASH-9", seri="baska-seri", grup="B", rol="dis_sinama", kaynak=" lashgari 2024")
    assert "LASH-9 kaydedildi" in metin(r) and "LASH-9: Dış sınama başka bir kaynaktan olmalı." in metin(r)
    assert set(KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")) == {"LASH-1", "LASH-9"}
    r = kaydet(istemci, numune_id="HAN-1", seri="h", grup="B", rol="dis_sinama", kaynak="Hanifi 2026")
    assert "Dış sınama başka bir kaynaktan" not in metin(r) and "HAN-1:" not in metin(r)


def test_tutarli_kayitta_uyari_yok(ortam):
    istemci, _ = ortam
    m = metin(kaydet(istemci))
    assert "LASH-1:" not in m
    assert re.search(r'<div id="tutarlilik" class="mesaj uyari" hidden>', html(istemci.get("/literatur?duzenle=LASH-1")))


def test_rol_ozeti_ve_eksik_durumlar(ortam):
    istemci, _ = ortam
    m = metin(istemci.get("/literatur"))
    assert "Kalibrasyon:" not in m                                  # boş katalogda özet yok
    m = metin(kaydet(istemci, rol="ic_sinama_1", seri="s1"))
    assert "Kalibrasyon: 0 numune (0 kaynak) · İç sınama 1: 1 · İç sınama 2: 0 · Dış sınama: 0 · Destek: 0" in m
    assert "Analiz için en az bir kalibrasyon numunesi gerekli." in m
    assert "İç sınama numunesi yok" not in m
    m = metin(kaydet(istemci, numune_id="LASH-2", seri="s2"))
    assert "Kalibrasyon: 1 numune (1 kaynak)" in m
    assert "Kalibrasyon tek kaynaktan; mümkünse ikinci bir A kaynağı ekleyin." in m
    istemci.post("/literatur/LASH-1/sil")
    m = metin(istemci.get("/literatur"))
    assert "İç sınama numunesi yok; model seçimi yapılamaz." in m
    m = metin(kaydet(istemci, numune_id="COT-1", kaynak="Cottone 2023", seri="c"))
    assert "Kalibrasyon: 2 numune (2 kaynak)" in m and "tek kaynaktan" not in m


def test_veri_yeri_satiri(ortam):
    istemci, klasor = ortam
    m = metin(istemci.get("/literatur"))
    assert "Veriler nerede?" in m and str((klasor / "numuneler.csv").resolve()) in m and "Son kayıt: henüz yok" in m
    assert "sunucu kapansa da silinmez" in m and "git'e commit edin" in m
    m = metin(kaydet(istemci))
    assert re.search(r"Son kayıt: \d\d\.\d\d\.\d{4} \d\d:\d\d", m)


def test_gecici_klasor_uyarisi(ortam, monkeypatch, tmp_path):
    istemci, _ = ortam
    # Testlerin tmp_path'i işletim sisteminin geçici klasöründedir: uyarı çıkmalı ve en üstte olmalı
    sayfa = html(istemci.get("/literatur"))
    assert LW.GECICI_KLASOR_UYARISI in sayfa
    assert sayfa.index(LW.GECICI_KLASOR_UYARISI) < sayfa.index("<h1>Literatür verisi</h1>")
    # Geçici klasör başka bir yerdeyse uyarı çıkmaz
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path / "baska_gecici"))
    assert LW.GECICI_KLASOR_UYARISI not in html(istemci.get("/literatur"))


# ---------------- "Model nasıl çalışıyor?" bilgilendirme kutusu ----------------

RAPOR_MD = """# Literatür raporu

## 1. Katalog

Deneme.

## 3. Kalibrasyon ve sınama

| Model | K | ρ_p (kg/m³) | Kalibrasyon MAE |
|---|---|---|---|
| M1 Miki | 180 | 500 | 0,05 |
{tani}
## 5. Sınırlılıklar
"""
TANI = "\n### Tanı: φ ve σ ölçülmüş değerlerle verilseydi (akustik model hatası ↔ Kozeny-Carman hatası)\n\n- kalibrasyon: MAE 0,03\n"
KIP_NOTU = "Bu raporda iki kipin hataları"


def test_model_kutusu_literatur_sayfasinda(ortam):
    istemci, _ = ortam
    istemci.post("/literatur/kaydet", data=FORM)
    sayfa = html(istemci.get("/literatur"))
    assert sayfa.count("Model nasıl çalışıyor?") == 1
    assert sayfa.index("Model nasıl çalışıyor?") < sayfa.index("Analizi çalıştır")
    assert "<details open" in sayfa and "1. halka" in sayfa and "2. halka" in sayfa
    assert KIP_NOTU not in sayfa


@pytest.mark.parametrize("tani", [TANI, ""])
def test_model_kutusu_rapor_sayfasinda_tablonun_ustunde(ortam, tani):
    istemci, klasor = ortam
    cikti = klasor.parent / "cikti"
    cikti.mkdir()
    (cikti / "rapor.md").write_text(RAPOR_MD.format(tani=tani), encoding="utf-8")
    r = istemci.get("/rapor")
    assert r.status_code == 200
    sayfa = html(r)
    assert sayfa.count("Model nasıl çalışıyor?") == 1
    kutu = sayfa.index("Model nasıl çalışıyor?")
    assert sayfa.index("3. Kalibrasyon ve sınama") < kutu < sayfa.index("<table>", sayfa.index("3. Kalibrasyon"))
    assert (KIP_NOTU in sayfa) == bool(tani)


def test_model_kutusunda_ne_zaman_guvenilir(ortam):
    """Literatür sayfasındaki kutu: sınırlar model.json'dan, rapordaki Geçerlilik bölümüne bağlantı."""
    from talas_akustik.arayuz.web import gecerlilik_metni
    from talas_akustik.literatur import analiz as A
    from talas_akustik.literatur import hedef as H
    from talas_akustik.literatur import katalog as KT
    from tests.sentetik_literatur import sentetik_katalog_yaz
    istemci, klasor = ortam
    istemci.post("/literatur/kaydet", data=FORM)
    sayfa = html(istemci.get("/literatur"))
    assert "Ne zaman güvenilir?" in sayfa and "Analiz çalıştırılınca sınırlar burada gösterilir." in sayfa
    n, a = sentetik_katalog_yaz(klasor.parent / "sentetik")
    model = H.KayitliModel.secimden(A.tum_modelleri_calistir(KT.katalog_oku(n, a)), numune_sayisi=1)
    model.json_yaz(klasor.parent / "model.json")
    sayfa = html(istemci.get("/literatur"))
    beklenen = gecerlilik_metni(H.model_yukle(klasor.parent / "model.json"))
    assert beklenen and beklenen in sayfa and 'href="/rapor#gecerlilik"' in sayfa
