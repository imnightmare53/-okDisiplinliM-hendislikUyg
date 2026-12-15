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
    assert "## 4. Geçerlilik aralığı" in metin and "## 7. Bağımsız doğrulama" in metin
    assert R.GECERLILIK_NOTU in metin
    assert "Tahminler ölçüm eğrileri okunmadan önce kaydedilmiştir (commit 85067be)." in metin
    assert "Kapsam içindeki bir numunede ölçülen ᾱ, %90 tahmin aralığının içindedir." in metin
    assert "model yutmayı büyük ölçüde fazla tahmin etmiştir" in metin
    # sentetik bant MAE'si 0,10 eşiğinin tam üstünde/altında (kayan nokta); eğri yargısı burada sınanmaz
    assert "- Kapsam içi bağımsız doğrulama: tek kaynak, 1 levha (Pépin 2024, kenevir sapı); ᾱ iyi tahmin edildi" in metin
    assert "ᾱ farkı ve bant MAE'si ayrı ölçütlerdir" in metin and "### Bant bazında yanlılık (tahmin − ölçüm), a1" in metin
    assert "- Kalibrasyon kapsamına giren bağımsız dış sınama verisi yoktur" not in metin


def test_dogrulama_kaydi_yoksa_bolum_yok(tmp_path):
    n, a = sentetik_katalog_yaz(tmp_path)
    metin = R.calistir(n, a, tmp_path / "c", n_mc=20, model_dosyasi=tmp_path / "model.json").read_text(encoding="utf-8")
    assert "Bağımsız doğrulama" not in metin and "- Kalibrasyon kapsamına giren bağımsız dış sınama verisi yoktur" in metin


# ---------------- §7: gerçek Pépin verisi, sonuç dosyasıyla aynı mı ----------------

import dataclasses  # noqa: E402
import re  # noqa: E402

import numpy as np  # noqa: E402

from talas_akustik.literatur import hedef as H  # noqa: E402

GERCEK = KT.KATALOG_KLASORU / "dogrulama"


def _satirlar(metin_satirlari, ilk_sutun):
    """Markdown tablosundan ilk hücresi ilk_sutun'a uyan satırların hücreleri."""
    for s in metin_satirlari:
        h = [x.strip() for x in s.strip().strip("|").split("|")]
        if s.startswith("|") and re.fullmatch(ilk_sutun, h[0]):
            yield h


def gercek_pepin():
    return DG.kayitlari_degerlendir(KT.katalog_oku(), GERCEK)["pepin2024"]


def test_rapor_tablosu_sonuc_dosyasiyla_ayni():
    bolum = "\n".join(DG.rapor_bolumu("pepin2024", gercek_pepin())).splitlines()
    sonuc = (GERCEK / "pepin2024_sonuc.md").read_text(encoding="utf-8").splitlines()
    dosya = {h[0]: h for h in _satirlar(sonuc, r"PEP-[\d-]+") if h[1] == "a1"}   # Numune|Durum|Kapsam|MAE|Yanlılık|…|Fark
    rapor = {h[0]: h for h in _satirlar(bolum, r"PEP-[\d-]+")}                  # Numune|Kapsam|ᾱ ö|ᾱ t|Fark|MAE|Yanlılık
    assert set(rapor) == set(dosya) and len(rapor) == 6
    for nid, h in rapor.items():
        d = dosya[nid]
        assert (h[4], h[5], h[6]) == (d[7], d[3], d[4])       # ᾱ farkı, bant MAE, bant yanlılığı
    bant_dosya = list(_satirlar(sonuc[sonuc.index(next(x for x in sonuc if x.startswith("### Bant bazında"))):], r"\d+"))
    bant_rapor = list(_satirlar(bolum[bolum.index(next(x for x in bolum if x.startswith("### Bant bazında"))):], r"\d+"))
    assert bant_rapor == bant_dosya and len(bant_rapor) == len(DG.BANTLAR)


def test_egri_metni_hesaplanan_degerlerden():
    s = gercek_pepin()
    ici = DG.ana_test(s)
    m = DG.egri_metni(s)
    farklar = [r.fark for r in ici]
    assert (f"Kapsam içindeki üç levhada 500–2000 Hz ortalama yutma (ᾱ) iyi tahmin edilmiştir "
            f"(fark {DG._f(min(farklar))}–{DG._f(max(farklar))}; üçü de %90 aralığında).") in m
    assert f"Ancak bant bazında ortalama mutlak hata {DG._f(np.mean([r.mae for r in ici]))} düzeyindedir" in m
    assert "yutma tepesini ölçülenden daha yüksek frekansa yerleştirmiştir" in m
    assert m.endswith("Bu açıklama ölçüm görüldükten sonra önerilmiştir ve sınanmamıştır.")
    assert DG.sinirlilik_maddesi({"pepin2024": s}) == ("Kapsam içi bağımsız doğrulama: tek kaynak, 3 levha (Pépin 2024, "
                                                       "kenevir sapı); ᾱ iyi tahmin edildi, bant bazında eğri şekli tutmadı.")


def test_sonuc_dosyasi_yeniden_uretilince_ayni():
    assert DG.sonuc_md("pepin2024", gercek_pepin(), GERCEK) == (GERCEK / "pepin2024_sonuc.md").read_text(encoding="utf-8")


# ---------------- §4 Geçerlilik aralığı (sentetik) ----------------

@pytest.fixture(scope="module")
def gecerlilik(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("gecerlilik")
    n, a, k = olculu_dogrulama(tmp)
    katalog = KT.katalog_oku(n, a)
    secim = A.tum_modelleri_calistir(katalog)
    H.KayitliModel.secimden(secim, numune_sayisi=len(katalog)).json_yaz(tmp / "model.json")
    model = H.KayitliModel.json_oku(tmp / "model.json")
    dog = DG.kayitlari_degerlendir(katalog, k)
    return katalog, secim, model, dog, R._gecerlilik_bolumu(katalog, secim, model, dog)


def _hucre(bolum, ilk):
    return next(_satirlar(bolum, re.escape(ilk)))


def test_gecerlilik_sinirlari_model_jsonla_ayni(gecerlilik):
    katalog, _, model, _, bolum = gecerlilik
    r, m = model.kapsam["recete"], model.kapsam["model"]
    assert bolum[0] == "\n## 4. Geçerlilik aralığı\n"
    for ilk, a, c, b in (("Yoğunluk (kg/m³)", "yogunluk", 1, 1), ("Kalınlık (mm)", "kalinlik", 1000, 0),
                         ("Tane boyu (mm)", "tane_boyutu", 1000, 2), ("Hava boşluğu (mm)", "hava_boslugu", 1000, 0)):
        h = _hucre(bolum, ilk)
        assert (h[1], h[3]) == (R._f(r[a][0] * c, b), R._f(r[a][1] * c, b))
        kal = [katalog[i] for i in model.kapsam["numuneler"]]
        enk = {x.numune_id for x in kal if np.isclose(getattr(x, a), r[a][0])}
        assert set(h[2].split(" ve ")[0].split(", ")) <= enk
    h = _hucre(bolum, f"φ ({model.kod}, tariften)")
    assert (h[1], h[3]) == (R._f(m["phi"][0]), R._f(m["phi"][1]))
    h = _hucre(bolum, "σ (Pa·s/m², tariften)")
    assert (h[1], h[3]) == (f"{m['sigma'][0]:.0f}", f"{m['sigma'][1]:.0f}")
    assert all(f"- {x}" in bolum for x in R.MALZEME_KOSULLARI)


def test_beklenen_hata_kaynaklariyla_ayni(gecerlilik):
    _, secim, model, dog, bolum = gecerlilik
    eg = _hucre(bolum, "Bant bazında eğri (250–2000 Hz MAE)")
    assert eg[1] == R._f(model.ic_mae) and eg[-1] == R._f(model.dis_mae)
    assert eg[2] == R._f(DG.grup_ozeti(dog["pepin2024"])[DG.GRUPLAR[0]]["mae"])
    ort = _hucre(bolum, "ᾱ (500–2000 Hz ortalaması)")
    hat = secim.sonuclar[model.kod].hatalar
    ic = []
    for h in hat:
        if h.rol in ("ic_sinama_1", "ic_sinama_2"):
            s = (h.frekanslar >= 500) & (h.frekanslar <= 2000)
            ic.append(h.tahmin[s].mean() - h.olcum[s].mean())
    assert ort[1] == R._fark_ozeti(ic) and f"(n = {len(ic)})" in ort[1]
    assert ort[2] == R._fark_ozeti([r.fark for r in DG.ana_test(dog["pepin2024"])])
    assert R.GECERLILIK_NOTU in "\n".join(bolum)


def test_m0_istisna_listesi(gecerlilik):
    katalog, secim, model, dog, bolum = gecerlilik
    m0 = {h.numune_id: h.mae for h in secim.sonuclar["M0"].hatalar if h.rol in R.IC_ROLLER}
    beklenen = {h.numune_id for h in secim.sonuclar[model.kod].hatalar
                if h.rol in R.IC_ROLLER and h.mae > m0[h.numune_id]}
    listede = {h[0] for h in _satirlar(bolum[bolum.index("\n### Bilinen istisnalar\n"):], r"[A-Z][\w-]*") if h[0] != "Numune"}
    assert listede == beklenen
    # M0 her numunede daha iyiyse hepsi listelenir
    sifir = dataclasses.replace(secim.sonuclar["M0"], hatalar=[dataclasses.replace(h, mae=0.0) for h in secim.sonuclar["M0"].hatalar])
    secim2 = dataclasses.replace(secim, sonuclar={**secim.sonuclar, "M0": sifir})
    b2 = R._gecerlilik_bolumu(katalog, secim2, model, dog)
    ic = {h.numune_id for h in secim.sonuclar[model.kod].hatalar if h.rol in R.IC_ROLLER and np.isfinite(h.mae)}
    assert {h[0] for h in _satirlar(b2[b2.index("\n### Bilinen istisnalar\n"):], r"[A-Z][\w-]*") if h[0] != "Numune"} == ic
    # hiçbiri değilse "yok" cümlesi
    bin_ = dataclasses.replace(secim.sonuclar["M0"], hatalar=[dataclasses.replace(h, mae=9.0) for h in secim.sonuclar["M0"].hatalar])
    b3 = R._gecerlilik_bolumu(katalog, dataclasses.replace(secim, sonuclar={**secim.sonuclar, "M0": bin_}), model, dog)
    assert f"İç sınamada seçilen modelin ({model.kod}) ortalama eğriden (M0) kötü olduğu numune yok." in b3
