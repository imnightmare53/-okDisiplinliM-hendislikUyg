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


# ---------------- kayıtlı tahminin ölçümle karşılaştırılması ----------------

from talas_akustik.literatur import dogrulama as DG  # noqa: E402

KURAL = """| numune | durum | kapsam | dışarıda | φ | σ (Pa·s/m²) |
|---|---|---|---|---|---|
| DOG-1 | a1 | kapsam_ici | — | 0,700 | 5000 |
| DOG-2 | a1 | ikisi_disi | yoğunluk | 0,650 | 9000 |

| numune | a1 (ANA) | a2 | b1 | b2 | a1 Monte Carlo P50 (P5–P95) |
|---|---|---|---|---|---|
| DOG-1 | 0,500 | 0,4 | 0,3 | 0,2 | 0,480 (0,400–0,600) |
| DOG-2 | 0,700 | 0,4 | 0,3 | 0,2 | 0,650 (0,600–0,720) |
"""


def olculu_dogrulama(tmp_path, ad="pepin2024"):
    """Sentetik katalog + iki ölçümlü doğrulama numunesi + kayıtlı tahmin ve kural dosyası."""
    n, a = sentetik_katalog_yaz(tmp_path)
    kal = next(x for x in KT.katalog_oku(n, a).values() if x.rol == "kalibrasyon")
    dogrulama_ekle(n, kal.numune_id, "DOG-1")
    dogrulama_ekle(n, kal.numune_id, "DOG-2")
    d = OK._Dosya.oku(a, KT.ALFA_SUTUNLARI)
    for f in DG.BANTLAR:
        d.satirlar += [{"numune_id": "DOG-1", "egri": "olcum", "frekans_hz": str(f), "alfa": "0.5"},
                       {"numune_id": "DOG-2", "egri": "olcum", "frekans_hz": str(f), "alfa": "0.3"}]
    d.yaz()
    k = tmp_path / "dogrulama"
    k.mkdir()
    satir = ["numune_id,durum,frekans,alfa_tahmin"]
    for f in DG.BANTLAR:
        satir += [f"DOG-1,a1,{f},{0.6 if f < 1000 else 0.4}", f"DOG-2,a1,{f},0.7"]
    (k / f"{ad}_tahmin.csv").write_text("\n".join(satir) + "\n", encoding="utf-8")
    (k / f"{ad}_kural.md").write_text(KURAL, encoding="utf-8")
    return n, a, k


def test_degerlendirme_mae_yanlilik_ve_aralik(tmp_path):
    n, a, k = olculu_dogrulama(tmp_path)
    s = {r.numune_id: r for r in DG.degerlendir(KT.katalog_oku(n, a), k / "pepin2024_tahmin.csv", k / "pepin2024_kural.md")}
    assert s["DOG-1"].mae == pytest.approx(0.1) and s["DOG-1"].yanlilik == pytest.approx((6 - 4) / 10 * 0.1)   # 6 bant +0,1, 4 bant −0,1
    assert s["DOG-1"].ort_tahmin == pytest.approx((0.6 * 3 + 0.4 * 4) / 7)       # 500–2000 Hz: 7 bant
    assert s["DOG-1"].mc == (0.4, 0.48, 0.6) and s["DOG-1"].aralikta
    assert s["DOG-2"].yanlilik == pytest.approx(0.4) and s["DOG-2"].aralikta is False
    oz = DG.grup_ozeti(list(s.values()))
    assert oz["kapsam içi (ana test)"]["n"] == 1 and oz["kapsam dışı (ek test)"]["yanlilik"] == pytest.approx(0.4)


def test_rapor_bagimsiz_dogrulama_bolumu(tmp_path):
    n, a, _ = olculu_dogrulama(tmp_path)
    metin = R.calistir(n, a, tmp_path / "c", n_mc=20, model_dosyasi=tmp_path / "model.json").read_text(encoding="utf-8")
    assert "## 6. Bağımsız doğrulama" in metin
    assert "Tahminler ölçüm eğrileri okunmadan önce kaydedilmiştir (commit 85067be)." in metin
    assert "Kapsam içindeki bir numunede ölçülen ᾱ, %90 tahmin aralığının içindedir." in metin
    assert "model yutmayı büyük ölçüde fazla tahmin etmiştir" in metin
    assert "- Kapsam içi bağımsız doğrulama: tek kaynak, 1 numune (Pépin 2024, kenevir sapı); " in metin
    assert "- Kalibrasyon kapsamına giren bağımsız dış sınama verisi yoktur" not in metin


def test_dogrulama_kaydi_yoksa_bolum_yok(tmp_path):
    n, a = sentetik_katalog_yaz(tmp_path)
    metin = R.calistir(n, a, tmp_path / "c", n_mc=20, model_dosyasi=tmp_path / "model.json").read_text(encoding="utf-8")
    assert "Bağımsız doğrulama" not in metin and "- Kalibrasyon kapsamına giren bağımsız dış sınama verisi yoktur" in metin
