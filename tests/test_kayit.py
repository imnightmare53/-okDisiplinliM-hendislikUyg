"""Kayıt modülü testleri: tahmin kaydı ve ölçüm kaydı.

Bütün dosyalar pytest'in geçici klasörüne (tmp_path) yazılır;
gerçek veri/ klasörüne dokunulmaz.
"""

import json
from datetime import date, datetime, timezone

import numpy as np
import pytest

from talas_akustik.akustik.tahmin import tahmin_et
from talas_akustik.girdiler import recete_olustur
from talas_akustik.kayit import (
    KayitBozukHatasi,
    OlcumVeriHatasi,
    kayittan_recete,
    kor_tahmin_olcumden_once_mi,
    olcum_ozeti,
    tahmin_kaydet,
    tahmin_kaydi_oku,
)

ZAMAN = datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)


@pytest.fixture
def r1():
    recete, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    return recete


# =============== Tahmin kaydı ===============

def test_kaydet_ve_oku(r1, tmp_path):
    dosya = tahmin_kaydet(tahmin_et(r1), "kor", klasor=tmp_path, zaman=ZAMAN)
    assert dosya.name == "R1_kor_K1_K180_20261201T093000.json"
    kayit = tahmin_kaydi_oku(dosya)
    assert kayit["tur"] == "kor"
    assert kayit["kullanilan"]["K"] == 180
    assert kayit["ara_sonuclar"]["sigma_Pa_s_m2"] == pytest.approx(248.0, abs=0.1)
    assert len(kayit["alfa"]) == 10
    assert len(kayit["parmak_izi_sha256"]) == 64


def test_uzerine_yazilamaz(r1, tmp_path):
    tahmin_kaydet(tahmin_et(r1), "kor", klasor=tmp_path, zaman=ZAMAN)
    with pytest.raises(FileExistsError):
        tahmin_kaydet(tahmin_et(r1), "kor", klasor=tmp_path, zaman=ZAMAN)


def test_iki_K_ayni_anda_kaydedilebilir(r1, tmp_path):
    # Defter 4.1 kararı: kör tahmin hem K = 180 hem K = 720 ile kaydedilir
    from talas_akustik import sabitler
    adlar = {tahmin_kaydet(tahmin_et(r1, K=K), "kor", klasor=tmp_path, zaman=ZAMAN).name
             for K in sabitler.KOR_TAHMIN_K_DEGERLERI}
    assert adlar == {"R1_kor_K1_K180_20261201T093000.json", "R1_kor_K1_K720_20261201T093000.json"}


def test_degistirilen_kayit_fark_edilir(r1, tmp_path):
    dosya = tahmin_kaydet(tahmin_et(r1), "kor", klasor=tmp_path, zaman=ZAMAN)
    kayit = json.loads(dosya.read_text(encoding="utf-8"))
    kayit["alfa"][3] = 0.55                  # biri tahmini "düzeltmeye" çalışıyor
    dosya.write_text(json.dumps(kayit), encoding="utf-8")
    with pytest.raises(KayitBozukHatasi):
        tahmin_kaydi_oku(dosya)


def test_parmak_izi_silinirse_fark_edilir(r1, tmp_path):
    dosya = tahmin_kaydet(tahmin_et(r1), "kor", klasor=tmp_path, zaman=ZAMAN)
    kayit = json.loads(dosya.read_text(encoding="utf-8"))
    del kayit["parmak_izi_sha256"]
    dosya.write_text(json.dumps(kayit), encoding="utf-8")
    with pytest.raises(KayitBozukHatasi):
        tahmin_kaydi_oku(dosya)


def test_kor_tahmin_olculen_degerle_yapilamaz(r1, tmp_path):
    with pytest.raises(ValueError):
        tahmin_kaydet(tahmin_et(r1, olculen_yogunluk=410), "kor", klasor=tmp_path)


def test_gecersiz_tur(r1, tmp_path):
    with pytest.raises(ValueError):
        tahmin_kaydet(tahmin_et(r1), "deneme", klasor=tmp_path)


def test_receteyi_kayittan_geri_kur(r1, tmp_path):
    dosya = tahmin_kaydet(tahmin_et(r1), "kor", klasor=tmp_path, zaman=ZAMAN)
    assert kayittan_recete(tahmin_kaydi_oku(dosya)) == r1


def test_kosul2_dosya_adi(r1, tmp_path):
    dosya = tahmin_kaydet(tahmin_et(r1, hava_boslugu=0.03), "kor", klasor=tmp_path, zaman=ZAMAN)
    assert "_K2_" in dosya.name


# =============== Ölçüm kaydı ===============

FREK = [250, 500, 1000, 2000]


def _csv_yaz(tmp_path, numune_satirlari, alfa_satirlari):
    n = tmp_path / "numuneler.csv"
    a = tmp_path / "alfa_olcumleri.csv"
    n.write_text("recete,numune,kalinlik_mm,yogunluk_kgm3,olcum_tarihi,sicaklik_c\n"
                 + "\n".join(numune_satirlari) + "\n", encoding="utf-8")
    a.write_text("# yorum satırı\nrecete,numune,kosul,tekrar,frekans_hz,alfa\n"
                 + "\n".join(alfa_satirlari) + "\n", encoding="utf-8")
    return n, a


def _standart_veri(tmp_path):
    """3 numune × 2 tekrar × 4 frekans, Koşul 1.
    Numune n'nin α'sı: 0,1·n + 0,1·(frekans sırası); tekrarlar ±0,01."""
    numuneler = [f"R1,{n},{20 + 0.1 * n},{400 + 10 * n},2026-12-15,21.0" for n in (1, 2, 3)]
    alfa = []
    for n in (1, 2, 3):
        for i, f in enumerate(FREK):
            taban = 0.1 * n + 0.1 * i
            alfa.append(f"R1,{n},1,1,{f},{taban - 0.01:.3f}")
            alfa.append(f"R1,{n},1,2,{f},{taban + 0.01:.3f}")
    return _csv_yaz(tmp_path, numuneler, alfa)


def test_ozet_ortalama_ve_std(tmp_path):
    n, a = _standart_veri(tmp_path)
    oz = olcum_ozeti("R1", 1, n, a)
    assert list(oz.frekanslar) == FREK
    assert oz.numune_sayisi == 3
    # Numune ortalamaları (tekrarlar ±0,01 birbirini götürür): 0,1·n + 0,1·i, n = 1, 2, 3
    assert oz.ortalama == pytest.approx([0.2, 0.3, 0.4, 0.5])
    # 0,1 / 0,2 / 0,3 → örneklem std = 0,1
    assert oz.std == pytest.approx([0.1] * 4)
    assert oz.olculen_yogunluk == pytest.approx(420)
    assert oz.olculen_kalinlik == pytest.approx(0.0202)
    assert oz.ilk_olcum_tarihi == date(2026, 12, 15)
    assert oz.uyarilar == ()


def test_turkce_ondalik_virgul_kabul_edilir(tmp_path):
    n, a = _csv_yaz(tmp_path,
                    ['R1,1,"20,1",400,2026-12-15,21'],
                    [f'R1,1,1,{t},{f},"0,3"' for t in (1, 2) for f in FREK])
    oz = olcum_ozeti("R1", 1, n, a)
    assert oz.ortalama == pytest.approx([0.3] * 4)
    assert oz.olculen_kalinlik == pytest.approx(0.0201)


def test_turkce_excel_noktali_virgul_ve_bom(tmp_path):
    # Türkçe Excel "CSV (noktalı virgülle ayrılmış)": ';' ayırıcı, ondalık virgül, BOM
    n = tmp_path / "n.csv"
    a = tmp_path / "a.csv"
    n.write_text("﻿recete;numune;kalinlik_mm;yogunluk_kgm3;olcum_tarihi;sicaklik_c\n"
                 "R1;1;20,3;412;2026-12-15;21,5\n", encoding="utf-8")
    a.write_text("﻿recete;numune;kosul;tekrar;frekans_hz;alfa\n"
                 + "\n".join(f"R1;1;1;{t};{f};0,25" for t in (1, 2) for f in FREK) + "\n",
                 encoding="utf-8")
    oz = olcum_ozeti("R1", 1, n, a)
    assert oz.ortalama == pytest.approx([0.25] * 4)
    assert oz.olculen_kalinlik == pytest.approx(0.0203)


def test_az_numune_ve_eksik_tekrar_uyarisi(tmp_path):
    n, a = _csv_yaz(tmp_path, ["R1,1,20,400,2026-12-15,21"],
                    [f"R1,1,1,1,{f},0.3" for f in FREK])
    oz = olcum_ozeti("R1", 1, n, a)
    assert any("numune var" in u for u in oz.uyarilar)
    assert any("tekrar" in u for u in oz.uyarilar)
    assert oz.std == pytest.approx([0.0] * 4)


def test_kosul_secimi(tmp_path):
    n, a = _standart_veri(tmp_path)
    with pytest.raises(OlcumVeriHatasi, match="Koşul 2"):
        olcum_ozeti("R1", 2, n, a)


@pytest.mark.parametrize("numune_satiri, alfa_satiri, mesaj", [
    (["R1,1,20,400,2026-12-15,21"], ["R1,9,1,1,250,0.3"], "bulunmayan"),     # numune tanımsız
    (["R1,1,20,400,15.12.2026,21"], ["R1,1,1,1,250,0.3"], "tarih"),          # tarih biçimi
    (["R1,1,20,400,2026-12-15,21"], ["R1,1,3,1,250,0.3"], "kosul"),          # koşul 3 yok
    (["R1,1,20,400,2026-12-15,21"], ["R1,1,1,1,250,abc"], "sayı değil"),
    (["R1,1,20,400,2026-12-15,21"], ["R1,1,1,1,250,0.3", "R1,1,1,1,250,0.4"], "iki kez"),
    (["R1,1,0,400,2026-12-15,21"], ["R1,1,1,1,250,0.3"], "pozitif"),
])
def test_bozuk_veri_reddedilir(tmp_path, numune_satiri, alfa_satiri, mesaj):
    n, a = _csv_yaz(tmp_path, numune_satiri, alfa_satiri)
    with pytest.raises(OlcumVeriHatasi, match=mesaj):
        olcum_ozeti("R1", 1, n, a)


def test_farkli_frekans_listeleri_reddedilir(tmp_path):
    n, a = _csv_yaz(tmp_path,
                    ["R1,1,20,400,2026-12-15,21", "R1,2,20,400,2026-12-15,21"],
                    ["R1,1,1,1,250,0.3", "R1,1,1,1,500,0.3", "R1,2,1,1,250,0.3"])
    with pytest.raises(OlcumVeriHatasi, match="frekans"):
        olcum_ozeti("R1", 1, n, a)


def test_eksik_sutun(tmp_path):
    (tmp_path / "n.csv").write_text("recete,numune\nR1,1\n", encoding="utf-8")
    (tmp_path / "a.csv").write_text("recete,numune,kosul,tekrar,frekans_hz,alfa\n", encoding="utf-8")
    with pytest.raises(OlcumVeriHatasi, match="eksik sütun"):
        olcum_ozeti("R1", 1, tmp_path / "n.csv", tmp_path / "a.csv")


def test_aralik_disi_alfa_uyarisi(tmp_path):
    n, a = _csv_yaz(tmp_path, ["R1,1,20,400,2026-12-15,21"],
                    [f"R1,1,1,{t},{f},1.04" for t in (1, 2) for f in FREK])
    assert any("0–1" in u for u in olcum_ozeti("R1", 1, n, a).uyarilar)


# =============== Kör tahmin ölçümden önce mi? ===============

def test_kor_tahmin_sirasi(r1, tmp_path):
    n, a = _standart_veri(tmp_path)          # ölçüm: 2026-12-15
    oz = olcum_ozeti("R1", 1, n, a)

    once = tahmin_kaydi_oku(tahmin_kaydet(tahmin_et(r1), "kor", tmp_path / "t1", zaman=ZAMAN))
    assert kor_tahmin_olcumden_once_mi(once, oz)

    ayni_gun = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)
    ayni = tahmin_kaydi_oku(tahmin_kaydet(tahmin_et(r1), "kor", tmp_path / "t2", zaman=ayni_gun))
    assert not kor_tahmin_olcumden_once_mi(ayni, oz)