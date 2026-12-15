"""Okuma birleştirme komutu (python -m talas_akustik.literatur okuma-birlestir).

Okumalar sentetiktir; gerçek veri değildir.
"""

import pytest

from talas_akustik.literatur import katalog as KT
from talas_akustik.literatur import okuma as OK

TEMEL = {
    "kaynak": "Deneme 2024", "doi": "", "tablo_sekil": "Şekil 1", "grup": "A",
    "malzeme": "odun yongasi", "yapi": "bagli", "baglayici": "pva", "baglayici_orani_yuzde": "7,5",
    "yogunluk_kgm3": "200", "kalinlik_mm": "20", "tane_alt_mm": "1", "tane_ust_mm": "2",
    "hava_boslugu_mm": "", "gozeneklilik": "0,7", "gozeneklilik_yontem": "dolayli",
    "sigma_pa_s_m2": "5000", "sigma_yontem": "olculen", "tortuosite": "", "tortuosite_yontem": "",
    "viskoz_uzunluk_um": "", "viskoz_uzunluk_yontem": "", "isil_uzunluk_um": "", "isil_uzunluk_yontem": "",
    "olcum_turu": "dik", "veri_kaynagi": "grafik", "okuma_belirsizligi": "", "notlar": "",
}


def satir(nid, rol="kalibrasyon", seri=None, **ek):
    return {**TEMEL, "numune_id": nid, "seri": seri or nid, "rol": rol, **ek}


def katalog_kur(klasor, ana, bekleyen, alfa):
    """ana/bekleyen: numune satırları; alfa: [(nid, f, α)]."""
    OK._Dosya(klasor / "numuneler.csv", KT.NUMUNE_SUTUNLARI, ["# deneme kataloğu"], ana).yaz()
    OK._Dosya(klasor / OK.BEKLEYEN_ADI, KT.NUMUNE_SUTUNLARI, ["# bekleyenler"], bekleyen).yaz()
    OK._Dosya(klasor / "alfa.csv", KT.ALFA_SUTUNLARI, ["# alfa"],
              [{"numune_id": n, "egri": "olcum", "frekans_hz": str(f), "alfa": str(a)} for n, f, a in alfa]).yaz()
    (klasor / OK.OKUMA_KLASORU).mkdir()
    return klasor


def okuma_yaz(klasor, nid, okuyan, noktalar, bicim="wpd"):
    if bicim == "wpd":            # WebPlotDigitizer: başlıksız, ',' ayırıcı, ondalık nokta
        metin = "\n".join(f"{f},{a}" for f, a in noktalar)
    else:                         # Türkçe Excel: başlıklı, ';' ayırıcı, ondalık virgül
        metin = "Frekans;alfa\n" + "\n".join(f"{f};{a}".replace(".", ",") for f, a in noktalar)
    (klasor / OK.OKUMA_KLASORU / f"{nid}__{okuyan}.csv").write_text(metin, encoding="utf-8")


def dosyalar(klasor):
    return {d.name: d.read_bytes() for d in klasor.glob("*.csv")}


@pytest.fixture
def klasor(tmp_path):
    return katalog_kur(
        tmp_path,
        ana=[satir("ESKI-1")],
        bekleyen=[satir("YENI-1", seri="s2", rol="dis_sinama"), satir("YENI-2", seri="s3", rol="dis_sinama"),
                  satir("DES-1", grup="C", rol="destek")],
        alfa=[("ESKI-1", 500, 0.3), ("ESKI-1", 1000, 0.6)],
    )


# ---------------- bantlara indirme ----------------

def test_dosya_bicimleri(tmp_path):
    d = tmp_path / "a.csv"
    d.write_text("x,y\n1000.5,0.40\n500,0.2\n", encoding="utf-8")
    assert OK.okuma_dosyasi_oku(d) == [(500.0, 0.2), (1000.5, 0.4)]
    d.write_text("Frekans;Alfa\n503,2;0,351\n", encoding="utf-8-sig")
    assert OK.okuma_dosyasi_oku(d) == [(503.2, 0.351)]
    d.write_text("503,2,0,351\n", encoding="utf-8")       # virgül hem ayırıcı hem ondalık: belirsiz
    with pytest.raises(OK.OkumaHatasi):
        OK.okuma_dosyasi_oku(d)


def test_ara_deger_ve_tek_yan():
    # 1000 Hz: iki yanda nokta → log-frekansta ara değer; tam merkezde aynı değer.
    b = OK.bantlara_indir([(900, 0.4), (1100, 0.6)])
    import math
    beklenen = 0.4 + 0.2 * math.log2(1000 / 900) / math.log2(1100 / 900)
    assert b[1000] == pytest.approx(beklenen)
    # Yalnızca bir yanda nokta: en yakın noktanın değeri.
    assert OK.bantlara_indir([(980, 0.5), (950, 0.1)])[1000] == pytest.approx(0.5)


def test_eksik_bant_bos_kalir():
    # 500 ve 2000 Hz okunmuş, arası boş: 630–1600 Hz bantları doldurulmaz (tepe kaçmasın).
    b = OK.bantlara_indir([(500, 0.2), (2000, 0.9)])
    assert set(b) == {500, 2000}


# ---------------- birleştirme ----------------

NOKTALAR = [(250, 0.10), (500, 0.30), (1000, 0.70), (1600, 0.85), (2000, 0.80)]


def test_iki_okuma_birlestirilir_ve_bekleyenden_tasinir(klasor):
    okuma_yaz(klasor, "YENI-1", "ayse", NOKTALAR)
    okuma_yaz(klasor, "YENI-1", "mehmet", [(f, a + 0.02) for f, a in NOKTALAR], bicim="excel")
    ozet = OK.birlestir(klasor)

    assert ozet.birlestirilen == ["YENI-1"] and ozet.tasinan == ["YENI-1"] and ozet.yazildi
    k = KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")
    n = k["YENI-1"]
    assert list(n.frekanslar) == [250, 500, 1000, 1600, 2000]
    assert n.alfa == pytest.approx([0.11, 0.31, 0.71, 0.86, 0.81])
    assert n.okuma_belirsizligi == pytest.approx(0.02)
    assert ozet.fark_medyani == pytest.approx(0.02)
    bek = OK._Dosya.oku(klasor / OK.BEKLEYEN_ADI, KT.NUMUNE_SUTUNLARI)
    assert [s["numune_id"] for s in bek.satirlar] == ["YENI-2", "DES-1"]
    assert bek.aciklama == ["# bekleyenler"]          # dosyanın kendi açıklama satırları korunur


def test_eski_olcum_egrisi_degistirilir(klasor):
    okuma_yaz(klasor, "ESKI-1", "ayse", NOKTALAR)
    okuma_yaz(klasor, "ESKI-1", "mehmet", NOKTALAR)
    OK.birlestir(klasor)
    n = KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")["ESKI-1"]
    assert list(n.frekanslar) == [250, 500, 1000, 1600, 2000]      # 500/0,3 ve 1000/0,6 artık yok
    assert n.okuma_belirsizligi == 0


def test_yalniz_bir_okumadaki_bant_yazilmaz(klasor):
    okuma_yaz(klasor, "YENI-1", "ayse", NOKTALAR)
    okuma_yaz(klasor, "YENI-1", "mehmet", NOKTALAR[:-1])           # 2000 Hz okunmamış
    ozet = OK.birlestir(klasor)
    n = KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")["YENI-1"]
    assert 2000 not in n.frekanslar
    assert ozet.tek_okumadaki_bantlar == {"YENI-1": ["2000"]}


def test_fark_005_ustu_yeniden_okunmali(klasor):
    once = dosyalar(klasor)
    okuma_yaz(klasor, "YENI-1", "ayse", NOKTALAR)
    okuma_yaz(klasor, "YENI-1", "mehmet", [(1600, 0.75) if f == 1600 else (f, a) for f, a in NOKTALAR])
    ozet = OK.birlestir(klasor)
    assert list(ozet.yeniden_okunacak) == ["YENI-1"]
    assert "1600 Hz" in ozet.yeniden_okunacak["YENI-1"][0]
    assert not ozet.birlestirilen and not ozet.yazildi
    assert dosyalar(klasor) == once
    assert "yeniden okunmalı" in ozet.metin().lower()


def test_tek_okuma_ikinci_okumayi_bekler_destek_beklemez(klasor):
    okuma_yaz(klasor, "YENI-1", "ayse", NOKTALAR)
    okuma_yaz(klasor, "DES-1", "ayse", NOKTALAR)
    ozet = OK.birlestir(klasor)
    assert ozet.ikinci_okuma_bekleyen == ["YENI-1"]
    assert ozet.birlestirilen == ["DES-1"]
    n = KT.katalog_oku(klasor / "numuneler.csv", klasor / "alfa.csv")["DES-1"]
    assert n.okuma_belirsizligi is None


def test_ayni_okuyan_iki_kez_sayilmaz(klasor):
    okuma_yaz(klasor, "YENI-1", "ayse", NOKTALAR)
    okuma_yaz(klasor, "YENI-1", "AYSE", NOKTALAR)
    assert OK.birlestir(klasor).ikinci_okuma_bekleyen == ["YENI-1"]


def test_denetim_hatasinda_hicbir_dosya_degismez(klasor):
    # YENI-2 kalibrasyondaki ESKI-1 ile aynı seriye alınır: taşınınca seri kuralı bozulur.
    bek = OK._Dosya.oku(klasor / OK.BEKLEYEN_ADI, KT.NUMUNE_SUTUNLARI)
    bek.satirlar[1]["seri"] = "ESKI-1"
    bek.yaz()
    okuma_yaz(klasor, "YENI-1", "ayse", NOKTALAR)        # geçerli olan da yazılmamalı
    okuma_yaz(klasor, "YENI-1", "mehmet", NOKTALAR)
    okuma_yaz(klasor, "YENI-2", "ayse", NOKTALAR)
    okuma_yaz(klasor, "YENI-2", "mehmet", NOKTALAR)
    once = dosyalar(klasor)
    with pytest.raises(KT.KatalogHatasi, match="seri"):
        OK.birlestir(klasor)
    assert dosyalar(klasor) == once


def test_yazarken_hata_olursa_eski_hale_doner(klasor, monkeypatch):
    okuma_yaz(klasor, "YENI-1", "ayse", NOKTALAR)
    okuma_yaz(klasor, "YENI-1", "mehmet", NOKTALAR)
    once = dosyalar(klasor)
    gercek_oku = KT.katalog_oku

    def bozuk(n, a):          # geçici kopyadaki denetim geçer, asıl dosyalardaki denetim düşer
        if n.parent == klasor:
            raise KT.KatalogHatasi("deneme")
        return gercek_oku(n, a)
    monkeypatch.setattr(KT, "katalog_oku", bozuk)
    with pytest.raises(KT.KatalogHatasi):
        OK.birlestir(klasor)
    assert dosyalar(klasor) == once


def test_bilinmeyen_numune_ve_hatali_ad(klasor):
    okuma_yaz(klasor, "YOK-9", "ayse", NOKTALAR)
    (klasor / OK.OKUMA_KLASORU / "adsiz.csv").write_text("500,0.2", encoding="utf-8")
    ozet = OK.birlestir(klasor)
    assert set(ozet.sorunlu) == {"YOK-9", "adsiz.csv"}


def test_komut_satiri(klasor, capsys):
    okuma_yaz(klasor, "YENI-1", "ayse", NOKTALAR)
    okuma_yaz(klasor, "YENI-1", "mehmet", NOKTALAR)
    assert OK.main(["--klasor", str(klasor)]) == 0
    cikti = capsys.readouterr().out
    assert "Birleştirilen (1): YENI-1" in cikti and "ESITLIK_TOLERANSI" in cikti


def test_gercek_katalog_degismeden_yeniden_yazilir(tmp_path):
    """Okuma/yazma gerçek katalog dosyalarını bayt bayt aynı üretir (diff'te gereksiz değişiklik olmaz)."""
    for ad, sutun in (("numuneler.csv", KT.NUMUNE_SUTUNLARI), ("alfa.csv", KT.ALFA_SUTUNLARI),
                      (OK.BEKLEYEN_ADI, KT.NUMUNE_SUTUNLARI)):
        kaynak = KT.KATALOG_KLASORU / ad
        OK._Dosya.oku(kaynak, sutun).yaz(tmp_path / ad)
        assert (tmp_path / ad).read_bytes() == kaynak.read_bytes(), ad
