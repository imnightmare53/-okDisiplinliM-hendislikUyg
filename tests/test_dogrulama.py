"""Rol "dogrulama": önceden kayıtlı tahmin için; hiçbir hesaba girmez (sentetik katalog)."""

import json

import pytest

from talas_akustik.literatur import analiz as A
from talas_akustik.literatur import katalog as KT
from talas_akustik.literatur import okuma as OK
from talas_akustik.literatur import rapor as R
from tests.sentetik_literatur import sentetik_katalog_yaz


def dogrulama_ekle(numune_dosyasi, kaynak_id, yeni_id, seri=None, rol="dogrulama"):
    """Var olan bir satırı kopyalayıp yeni kimlikle ekler (ölçüm eğrisi EKLENMEZ)."""
    d = OK._Dosya.oku(numune_dosyasi, KT.NUMUNE_SUTUNLARI)
    kaynak = next(s for s in d.satirlar if s["numune_id"] == kaynak_id)
    d.satirlar.append({**kaynak, "numune_id": yeni_id, "rol": rol, "seri": seri or yeni_id, "grup": "B"})
    d.yaz()


def model_json(tmp_path, ad, dogrulama: bool) -> dict:
    n, a = sentetik_katalog_yaz(tmp_path / ad)
    if dogrulama:
        kal = next(x for x in KT.katalog_oku(n, a).values() if x.rol == "kalibrasyon")
        dogrulama_ekle(n, kal.numune_id, "DOG-1")
        dogrulama_ekle(n, kal.numune_id, "DOG-2", seri=kal.seri)          # kalibrasyonla aynı seri adı
    R.calistir(n, a, tmp_path / ad / "c", n_mc=20, model_dosyasi=tmp_path / ad / "model.json")
    veri = json.loads((tmp_path / ad / "model.json").read_text(encoding="utf-8"))
    veri.pop("tarih")
    return veri


def test_dogrulama_numunesi_model_jsonu_degistirmez(tmp_path):
    assert model_json(tmp_path, "once", False) == model_json(tmp_path, "sonra", True)


def test_dogrulama_olcumsuz_okunur_ve_hesaba_girmez(tmp_path):
    n, a = sentetik_katalog_yaz(tmp_path)
    kal = next(x for x in KT.katalog_oku(n, a).values() if x.rol == "kalibrasyon")
    dogrulama_ekle(n, kal.numune_id, "DOG-1", seri=kal.seri)
    k = KT.katalog_oku(n, a)
    assert k["DOG-1"].rol == "dogrulama" and len(k["DOG-1"].frekanslar) == 0
    secim = A.tum_modelleri_calistir(k)
    assert "DOG-1" not in {x.numune_id for x in secim.kalibrasyon_numuneleri}
    assert all(h.numune_id != "DOG-1" for ms in secim.sonuclar.values() for h in ms.hatalar)


def test_olcumsuz_numune_yalnizca_dogrulama_rolunde(tmp_path):
    n, a = sentetik_katalog_yaz(tmp_path)
    kal = next(x for x in KT.katalog_oku(n, a).values() if x.rol == "kalibrasyon")
    dogrulama_ekle(n, kal.numune_id, "YENI-1", rol="dis_sinama")
    with pytest.raises(KT.KatalogHatasi, match="ölçüm eğrisi yok"):
        KT.katalog_oku(n, a)


def test_rapor_katalog_tablosunda_dogrulama(tmp_path):
    n, a = sentetik_katalog_yaz(tmp_path)
    kal = next(x for x in KT.katalog_oku(n, a).values() if x.rol == "kalibrasyon")
    dogrulama_ekle(n, kal.numune_id, "DOG-1")
    metin = R.calistir(n, a, tmp_path / "c", n_mc=20, model_dosyasi=tmp_path / "model.json").read_text(encoding="utf-8")
    assert "| dogrulama | 1 |" in metin
