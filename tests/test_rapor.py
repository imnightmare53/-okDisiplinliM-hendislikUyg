"""Proje durumu ve Markdown rapor testleri (sentetik ölçümlerle)."""

import shutil
from datetime import datetime, timezone
from pathlib import Path

import pytest

from talas_akustik import sabitler
from talas_akustik.akustik.tahmin import tahmin_et
from talas_akustik.ciktilar.rapor import markdown_rapor, proje_durumu
from talas_akustik.girdiler import recete_deposu
from talas_akustik.kayit import tahmin_kaydet

from tests.sentetik_olcum import sentetik_csv_yaz

GERCEK_RECETELER = Path(__file__).resolve().parents[1] / "veri" / "receteler.json"


@pytest.fixture
def ortam(tmp_path):
    r = tmp_path / "receteler.json"
    shutil.copy(GERCEK_RECETELER, r)
    o, t = tmp_path / "olcumler", tmp_path / "tahminler"
    o.mkdir(), t.mkdir()
    return r, o, t


def test_veri_yokken_notlar(ortam):
    r, o, t = ortam
    d = proje_durumu(r, o, t)
    assert set(d.receteler) == {"R1", "R2", "RD"}
    assert d.olcumler == {} and d.kalibrasyon is None and d.dogrulamalar == {}
    assert "R1 ve R2" in d.kalibrasyon_notu
    metin = markdown_rapor(d)
    assert "Henüz ölçüm verisi yok" in metin and "Henüz kör tahmin kaydı yok" in metin


def test_tam_akis_K_geri_bulunur(ortam):
    r, o, t = ortam
    sentetik_csv_yaz(o, K_gercek=2500)
    d = proje_durumu(r, o, t)
    assert len(d.olcumler) == 6
    assert d.kalibrasyon.K == pytest.approx(2500, rel=0.1)
    assert set(d.dogrulamalar) == set(sabitler.KOR_TAHMIN_K_DEGERLERI)
    assert d.dogrulama.ayarli_hata.degerlendirme == "iyi"
    assert d.dogrulama.kosul2 is not None
    # kör tahmin, ayarlı tahminden kötü olmalı
    assert d.dogrulama.kor_hata.omf > d.dogrulama.ayarli_hata.omf


def test_yalnizca_R1_olculmusse(ortam):
    r, o, t = ortam
    sentetik_csv_yaz(o, receteler=("R1",), kosullar=(1,))
    d = proje_durumu(r, o, t)
    assert d.kalibrasyon is not None
    assert "R2" in d.kalibrasyon_notu
    assert "RD" in d.dogrulama_notu


def test_resmi_hedef_yalnizca_kosul2(ortam):
    r, o, t = ortam
    sentetik_csv_yaz(o)
    d = proje_durumu(r, o, t)
    for ad, kosul, hk in d.olculen_hedefler:
        assert hk.resmi_kosul is (kosul == 2)


def test_kor_tahmin_sirasi(ortam):
    r, o, t = ortam
    recete, _ = recete_deposu.recete_getir("R1", r)
    tahmin_kaydet(tahmin_et(recete), "kor", klasor=t, zaman=datetime(2026, 12, 1, tzinfo=timezone.utc))
    sentetik_csv_yaz(o, tarih="2026-12-15")
    assert proje_durumu(r, o, t).kor_sirasi["R1"] is True

    shutil.rmtree(o); o.mkdir()
    sentetik_csv_yaz(o, tarih="2026-11-30")         # ölçüm kayıttan ÖNCE
    assert proje_durumu(r, o, t).kor_sirasi["R1"] is False


def test_bozuk_olcum_dosyasi_rapora_yansir(ortam):
    r, o, t = ortam
    sentetik_csv_yaz(o)
    (o / "numuneler.csv").write_text("recete,numune,kalinlik_mm,yogunluk_kgm3,olcum_tarihi,sicaklik_c\n",
                                     encoding="utf-8")
    d = proje_durumu(r, o, t)
    assert d.olcum_hatalari and not d.olcumler


def test_markdown_icerik(ortam):
    r, o, t = ortam
    sentetik_csv_yaz(o)
    metin = markdown_rapor(proje_durumu(r, o, t), zaman=datetime(2026, 12, 20, 10, 0))
    for baslik in ("## 1. Reçeteler", "## 3. Ölçümler", "## 4. Kalibrasyon", "## 5. Doğrulama", "## 6. Model karşılaştırması",
                   "## 7. Sınırlılıklar"):
        assert baslik in metin
    assert "20.12.2026 10:00" in metin
    assert "**resmî**" in metin and "bilgi amaçlı" in metin
    assert "Koşul 2 (ayar yok)" in metin
    assert "| R1 | sitrik_asit | %20 | 400 | 20 | 1,5 |" in metin       # Türkçe ondalık