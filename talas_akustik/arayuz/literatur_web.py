"""Web arayüzü: Literatür verisi sekmesi (katalog girişi + analiz).

Ekip, Excel'e gerek kalmadan buradan numune ve ses yutma eğrisi girer.
Kaydetmeden önce bütün katalog katalog_oku() ile denetlenir; hata varsa dosyaya
hiçbir şey yazılmaz ve girilen değerler formda kalır. Dosyalar yine
veri/literatur/*.csv'dir; Excel'le de açılabilir (';' ayırıcı, ondalık virgül, BOM).

Yollar:
    GET  /literatur                 liste + giriş formu (?duzenle=<id> ile düzenleme)
    POST /literatur/kaydet          numune ekle veya güncelle
    POST /literatur/<id>/sil        numuneyi ve eğrilerini sil
    POST /literatur/analiz          python -m talas_akustik.literatur ile aynı analiz
    GET  /literatur/rapor           Rapor sekmesine yönlendirir
    GET  /literatur/dosya/<ad>      CSV veya grafik indir
"""

import csv
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from flask import abort, flash, redirect, render_template, request, send_file, url_for

from talas_akustik.literatur import katalog as KT
from talas_akustik.literatur import rapor as LR

# ---------------- grup ve rol açıklamaları ----------------
# Tek kaynak: seçim kutusundaki etiket, kutunun altındaki ipucu ve sayfadaki
# "Grup ve rol nedir?" kutusu buradan üretilir. Anahtarlar CSV'ye yazılan değerlerdir.
# değer: (seçim kutusu etiketi, kutudaki başlık, tek cümlelik ipucu, ayrıntı)
GRUP_ACIKLAMA = {
    "A": ("A — ana veri (φ, σ ölçülmüş)", "A — Ana veri",
          "Ahşap yonga veya talaş; makalede gözeneklilik (φ) ve akış direnci (σ) ölçülmüş.",
          "Program ayarını bunlarla yapar. Örnek: Lashgari 2024, Cottone 2023. "
          "Olası rolleri: kalibrasyon, ic_sinama_1, ic_sinama_2; farklı bir kaynaktan geliyorsa dis_sinama."),
    "B": ("B — sınama (yalnızca eğri)", "B — Sınama verisi",
          "Bize benzeyen bir levha (ör. sitrik asitle preslenmiş); ses yutma eğrisi var ama φ ve σ yok.",
          "Programın tahmin gücünü sınamak için. Örnek: kenevir sapı + sitrik asit, Hanifi 2026."),
    "C": ("C — yalnızca karşılaştırma", "C — Yalnızca karşılaştırma",
          "Lifli, köpüklü veya çok farklı bir malzeme; hesaplara girmez.",
          "Yalnızca raporda modelin sınırını göstermek için. Örnek: Park 2020 (lifli levha). "
          "C grubu yalnızca “destek” rolünü alabilir."),
}
ROL_ACIKLAMA = {
    "kalibrasyon": ("kalibrasyon — ayar (ders)", "kalibrasyon (ders)",
                    "Program ayarını bu numunelerle yapar.", ""),
    "ic_sinama_1": ("iç sınama 1 — aynı kaynak, yeni seri", "ic_sinama_1 (aynı kaynaktan yeni numune)",
                    "Aynı makaleden, ayarda hiç kullanılmayan bir seri; ör. bir elek sınıfının tamamı.",
                    "Sorduğu soru: benzer yeni bir numuneyi tahmin edebiliyor mu?"),
    "ic_sinama_2": ("iç sınama 2 — yeni kalınlık", "ic_sinama_2 (kalınlık sınavı)",
                    "Ayarda olmayan bir kalınlık; ör. 20–30 mm ile ayar yapıldıysa 50 mm numuneler.",
                    "Sorduğu soru: farklı kalınlığı tahmin edebiliyor mu?"),
    "dis_sinama": ("dış sınama — başka malzeme", "dis_sinama (başka malzeme sınavı)",
                   "Başka bir makaleden, bizim panelimize benzeyen ama farklı bir malzeme.",
                   "Bu sonuç model seçimine katılmaz; yalnızca hata payı olarak raporlanır."),
    "destek": ("destek — hesaba girmez", "destek",
               "Hiçbir hesaba girmez (yalnızca C grubu).", ""),
    "dogrulama": ("doğrulama — önceden kayıtlı tahmin", "dogrulama (bağımsız doğrulama)",
                  "Tahmini ölçümden önce kaydedilen bağımsız numune; hiçbir hesaba girmez.",
                  "Ölçüm eğrisi sonradan eklenir ve yalnızca kayıtlı tahminle karşılaştırılır; model bu veriye göre ayarlanmaz."),
}
assert tuple(GRUP_ACIKLAMA) == KT.GRUPLAR and tuple(ROL_ACIKLAMA) == KT.ROLLER

# Kaydı engellemeyen, nazik uyarılar (engelleyici kurallar katalog denetimindedir)
TUTARLILIK_UYARILARI = {
    "a_olcumsuz": "A grubu için φ ve σ'nın ölçülmüş olması beklenir.",
    "b_kalibrasyon": "Kalibrasyon için φ ve σ gerekir; B grubu genellikle dış sınamadır.",
    "dis_ayni_kaynak": "Dış sınama başka bir kaynaktan olmalı.",
}
GECICI_KLASOR_UYARISI = ("Dikkat: Sunucu geçici bir klasörden çalışıyor; girdiğiniz veriler kalıcı "
                         "olmayabilir. Sunucuyu proje klasöründen başlatın.")


def kalibrasyon_kaynaklari(numuneler: list[dict], haric: str | None = None) -> set[str]:
    """Kalibrasyondaki kaynak adları (küçük harf, boşluksuz karşılaştırma için)."""
    return {s["kaynak"].strip().casefold() for s in numuneler
            if s.get("rol") == "kalibrasyon" and s.get("kaynak") and s.get("numune_id") != haric}


def tutarlilik_uyarilari(form: dict, numuneler: list[dict], haric: str | None = None) -> list[str]:
    """Formdaki seçimin üç tutarsızlık kuralı. `haric`: düzenlenen numunenin eski kimliği."""
    u = []
    if form.get("grup") == "A" and not (form.get("gozeneklilik") and form.get("sigma_pa_s_m2")):
        u.append(TUTARLILIK_UYARILARI["a_olcumsuz"])
    if form.get("grup") == "B" and form.get("rol") == "kalibrasyon":
        u.append(TUTARLILIK_UYARILARI["b_kalibrasyon"])
    kaynak = (form.get("kaynak") or "").strip().casefold()
    if form.get("rol") == "dis_sinama" and kaynak and kaynak in kalibrasyon_kaynaklari(numuneler, haric):
        u.append(TUTARLILIK_UYARILARI["dis_ayni_kaynak"])
    return u


def rol_ozeti(numuneler: list[dict]) -> tuple[str, list[str]]:
    """Katalog üstündeki özet satırı ve eksik durum uyarıları (ham satırlardan)."""
    say = {r: sum(1 for s in numuneler if s.get("rol") == r) for r in KT.ROLLER}
    kaynak_sayisi = len(kalibrasyon_kaynaklari(numuneler))
    satir = (f"Kalibrasyon: {say['kalibrasyon']} numune ({kaynak_sayisi} kaynak) · "
             f"İç sınama 1: {say['ic_sinama_1']} · İç sınama 2: {say['ic_sinama_2']} · "
             f"Dış sınama: {say['dis_sinama']} · Destek: {say['destek']} · Doğrulama: {say['dogrulama']}")
    eksik = []
    if not say["kalibrasyon"]:
        eksik.append("Analiz için en az bir kalibrasyon numunesi gerekli.")
    elif kaynak_sayisi == 1:
        eksik.append("Kalibrasyon tek kaynaktan; mümkünse ikinci bir A kaynağı ekleyin.")
    if not (say["ic_sinama_1"] or say["ic_sinama_2"]):
        eksik.append("İç sınama numunesi yok; model seçimi yapılamaz.")
    return satir, eksik


def gecici_klasorde_mi(klasor: Path) -> bool:
    """Klasör işletim sisteminin geçici klasörünün içinde mi? (Ör. zip'ten açılıp çalıştırılmış.)"""
    return Path(klasor).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())


# (sütun, etiket, tür, seçenekler/birim, ipucu)
ALANLAR = [
    ("Kimlik", [
        ("numune_id", "Numune kimliği", "metin", "", "ör. LASH-E2-20-200; iki dosyada aynı"),
        ("kaynak", "Kaynak", "metin", "", "ör. Lashgari 2024"),
        ("doi", "DOI", "metin", "", ""),
        ("tablo_sekil", "Tablo / şekil", "metin", "", "ör. Tablo 4, Şekil 7a"),
        ("seri", "Deney serisi", "metin", "", "ör. elek2-20mm; aynı seri hem ayarda hem sınamada olamaz"),
    ]),
    ("Rol (veriye bakmadan önce)", [
        ("grup", "Grup", "aciklamali", GRUP_ACIKLAMA, ""),
        ("rol", "Rol", "aciklamali", ROL_ACIKLAMA, ""),
    ]),
    ("Malzeme", [
        ("malzeme", "Malzeme", "metin", "", "ör. odun yongası, çam talaşı"),
        ("yapi", "Yapı", "secim", KT.YAPILAR, ""),
        ("baglayici", "Bağlayıcı", "metin", "", "sitrik_asit, pva, uf, pu, yok …"),
        ("baglayici_orani_yuzde", "Bağlayıcı oranı", "sayi", "%", "kuru talaşa göre"),
    ]),
    ("Geometri", [
        ("yogunluk_kgm3", "Yoğunluk", "sayi", "kg/m³", "zorunlu"),
        ("kalinlik_mm", "Kalınlık", "sayi", "mm", "zorunlu"),
        ("tane_alt_mm", "Tane boyutu alt", "sayi", "mm", "zorunlu"),
        ("tane_ust_mm", "Tane boyutu üst", "sayi", "mm", "zorunlu"),
        ("hava_boslugu_mm", "Arka hava boşluğu", "sayi", "mm", "boş = 0 (duvara dayalı)"),
    ]),
    ("Akustik parametreler (varsa)", [
        ("gozeneklilik", "Gözeneklilik φ", "parametre", "0–1", "0,68 gibi; % değil"),
        ("sigma_pa_s_m2", "Akış direnci σ", "parametre", "Pa·s/m²", ""),
        ("tortuosite", "Tortuosite α∞", "parametre", "", "≥ 1"),
        ("viskoz_uzunluk_um", "Viskoz uzunluk Λ", "parametre", "µm", ""),
        ("isil_uzunluk_um", "Isıl uzunluk Λ'", "parametre", "µm", ""),
    ]),
    ("Ölçüm ve veri", [
        ("olcum_turu", "Ölçüm türü", "secim", ("dik",), "yalnızca empedans tüpü (dik geliş)"),
        ("veri_kaynagi", "Veri kaynağı", "secim", ("tablo", "grafik"), ""),
        ("okuma_belirsizligi", "Okuma belirsizliği", "sayi", "α", "grafikten okunduysa iki kişinin farkı"),
        ("notlar", "Notlar", "metin", "", ""),
    ]),
]
YONTEM_ETIKET = {"olculen": "ölçülen", "dolayli": "dolaylı", "uydurulan": "uydurulan"}
PARAMETRE_YONTEM = {
    "gozeneklilik": "gozeneklilik_yontem", "sigma_pa_s_m2": "sigma_yontem", "tortuosite": "tortuosite_yontem",
    "viskoz_uzunluk_um": "viskoz_uzunluk_yontem", "isil_uzunluk_um": "isil_uzunluk_yontem",
}
SAYISAL = {ad for _, grup in ALANLAR for ad, _, tur, _, _ in grup if tur in ("sayi", "parametre")}


# ---------------- dosya yardımcıları ----------------

def ham_oku(dosya: Path, sutunlar: tuple) -> list[dict]:
    """Doğrulamasız okuma (liste ve düzenleme için). Dosya yoksa boş liste."""
    if not Path(dosya).exists():
        return []
    try:
        return [{k: (v or "").strip() for k, v in s.items() if k} for s in KT._satirlar(dosya, sutunlar)]
    except KT.KatalogHatasi:
        return []


def _excel_sayi(deger: str) -> str:
    """Türkçe Excel'in sayı olarak tanıması için ondalık virgül."""
    return deger.replace(".", ",") if re.fullmatch(r"-?\d+(\.\d+)?([eE]-?\d+)?", deger or "") else deger


# Dosyanın başına yazılan kural satırları: dosyayı doğrudan Excel'de dolduran da görsün.
# Okuyucu '#' ile başlayan satırları atlar. Excel bölmesin diye ';' kullanılmaz.
ACIKLAMALAR = {
    KT.NUMUNE_SUTUNLARI: (
        "# Literatür numune kataloğu. Her numune bir satır. Kurallar: talas_akustik/literatur/katalog.py "
        "ve docs/literatur_is_akisi.md",
        "# gozeneklilik 0-1 (% değil). *_yontem: olculen | dolayli | uydurulan | yok. grup: A|B|C. "
        "rol: kalibrasyon|ic_sinama_1|ic_sinama_2|dis_sinama|destek|dogrulama",
        "# yapi: gevsek|bagli|preslenmis. olcum_turu yalnızca 'dik'. veri_kaynagi: tablo|grafik. "
        "Eksik değer BOŞ bırakılır, 0 yazılmaz.",
    ),
    KT.ALFA_SUTUNLARI: (
        "# Her (numune, eğri, frekans) bir satır. egri: olcum (ölçülen α) | model_jca "
        "(makaledeki JCA model eğrisi, kod testi için)",
    ),
}


def ham_yaz(dosya: Path, sutunlar: tuple, satirlar: list[dict]) -> None:
    with open(dosya, "w", encoding="utf-8-sig", newline="") as f:
        for satir in ACIKLAMALAR.get(sutunlar, ()):
            f.write(satir + "\r\n")
        w = csv.DictWriter(f, fieldnames=sutunlar, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for s in satirlar:
            w.writerow({k: _excel_sayi(s.get(k, "")) for k in sutunlar})


def egri_coz(metin: str, egri: str, numune_id: str) -> tuple[list[dict], list[str]]:
    """Yapıştırılan 'frekans α' satırları. Ayırıcı: sekme, ';', boşluk veya ','
    (WebPlotDigitizer CSV'si '503.2,0.351' biçimindedir)."""
    satirlar, hatalar = [], []
    for i, satir in enumerate((metin or "").splitlines(), start=1):
        satir = satir.strip()
        if not satir or satir.startswith("#"):
            continue
        parcalar = [p for p in re.split(r"[\t; ]+", satir) if p]
        if len(parcalar) == 1:
            parcalar = parcalar[0].split(",")
        if len(parcalar) != 2:
            hatalar.append(f"{egri} eğrisi satır {i}: '{satir}' iki sayı olmalı (frekans ve α)")
            continue
        try:
            f, a = (float(p.replace(",", ".")) for p in parcalar)
        except ValueError:
            hatalar.append(f"{egri} eğrisi satır {i}: '{satir}' sayı değil")
            continue
        if f <= 0:
            hatalar.append(f"{egri} eğrisi satır {i}: frekans pozitif olmalı")
            continue
        satirlar.append({"numune_id": numune_id, "egri": egri, "frekans_hz": f"{f:g}", "alfa": f"{a:.4g}"})
    return satirlar, hatalar


def egri_metni(alfa_satirlari: list[dict], numune_id: str, egri: str) -> str:
    s = [r for r in alfa_satirlari if r["numune_id"] == numune_id and r["egri"] == egri]
    s.sort(key=lambda r: float(r["frekans_hz"].replace(",", ".")))
    return "\n".join(f"{r['frekans_hz']}\t{r['alfa']}" for r in s)


# ---------------- yollar ----------------

def kaydet(app):
    app.config.setdefault("LITERATUR_KLASORU", KT.KATALOG_KLASORU)
    app.config.setdefault("LITERATUR_CIKTI", LR.CIKTI)
    app.config.setdefault("MALIYET_DOSYASI", LR.ML.MALIYET_DOSYASI)
    app.config.setdefault("MODEL_DOSYASI", LR.H.MODEL_DOSYASI)

    def yollar():
        k = Path(app.config["LITERATUR_KLASORU"])
        return k / "numuneler.csv", k / "alfa.csv"

    def katalog_durumu():
        n, a = yollar()
        try:
            return KT.katalog_oku(n, a), None
        except KT.KatalogHatasi as e:
            return None, str(e)
        except FileNotFoundError:
            return None, "Katalog dosyaları yok; ilk numune kaydedilince oluşturulur."

    def sayfa(form=None, alfa_metni="", model_metni="", duzenlenen=None, hatalar=(), kod=200):
        n, a = yollar()
        numuneler, alfalar = ham_oku(n, KT.NUMUNE_SUTUNLARI), ham_oku(a, KT.ALFA_SUTUNLARI)
        nokta = {}
        for r in alfalar:
            if r["egri"] == "olcum":
                nokta[r["numune_id"]] = nokta.get(r["numune_id"], 0) + 1
        _, katalog_hatasi = katalog_durumu() if numuneler else (None, None)
        rapor_var = (Path(app.config["LITERATUR_CIKTI"]) / "rapor.md").exists()
        varsayilan = {"grup": "A", "rol": "kalibrasyon", "yapi": "bagli", "olcum_turu": "dik", "veri_kaynagi": "tablo"}
        form = form or varsayilan
        ozet, eksikler = rol_ozeti(numuneler)
        var_olan = [d for d in (n, a) if d.exists()]
        son_kayit = (datetime.fromtimestamp(max(d.stat().st_mtime for d in var_olan)).strftime("%d.%m.%Y %H:%M")
                     if var_olan else None)
        klasor = Path(app.config["LITERATUR_KLASORU"]).resolve()
        return render_template(
            "literatur.html", numuneler=numuneler, nokta=nokta, alanlar=ALANLAR, yontemler=YONTEM_ETIKET,
            parametre_yontem=PARAMETRE_YONTEM, form=form, alfa_metni=alfa_metni,
            model_metni=model_metni, duzenlenen=duzenlenen, hatalar=hatalar, katalog_hatasi=katalog_hatasi,
            rapor_var=rapor_var, grup_aciklama=GRUP_ACIKLAMA, rol_aciklama=ROL_ACIKLAMA,
            tutarlilik=tutarlilik_uyarilari(form, numuneler, duzenlenen) if (duzenlenen or hatalar) else [],
            tutarlilik_metinleri=TUTARLILIK_UYARILARI,
            kalibrasyon_kaynaklari=sorted(kalibrasyon_kaynaklari(numuneler, duzenlenen)),
            ozet=ozet, eksikler=eksikler, klasor=klasor, dosyalar=[klasor / "numuneler.csv", klasor / "alfa.csv"],
            son_kayit=son_kayit, gecici_uyari=GECICI_KLASOR_UYARISI if gecici_klasorde_mi(klasor) else None,
        ), kod

    @app.get("/literatur")
    def literatur():
        duzenle = request.args.get("duzenle")
        if duzenle:
            n, a = yollar()
            satir = next((s for s in ham_oku(n, KT.NUMUNE_SUTUNLARI) if s["numune_id"] == duzenle), None)
            if satir is None:
                abort(404)
            alfalar = ham_oku(a, KT.ALFA_SUTUNLARI)
            return sayfa(satir, egri_metni(alfalar, duzenle, "olcum"), egri_metni(alfalar, duzenle, "model_jca"),
                         duzenlenen=duzenle)
        return sayfa()

    @app.post("/literatur/kaydet")
    def literatur_kaydet():
        form = {k: (request.form.get(k) or "").strip() for k in KT.NUMUNE_SUTUNLARI}
        eski = (request.form.get("eski_id") or "").strip() or None
        nid = form["numune_id"]
        alfa_metni, model_metni = request.form.get("alfa_metni", ""), request.form.get("model_metni", "")
        hatalar = []
        if not nid:
            hatalar.append("Numune kimliği boş olamaz")
        elif re.search(r"[;,\"\n]", nid):
            hatalar.append("Numune kimliğinde ; , \" karakterleri olamaz")
        for ad in SAYISAL:                     # virgüllü sayıları kabul et, yanlış yazımı yakala
            if form[ad]:
                try:
                    float(form[ad].replace(",", "."))
                except ValueError:
                    hatalar.append(f"{ad}: '{form[ad]}' sayı değil")
        olcum, h1 = egri_coz(alfa_metni, "olcum", nid)
        model, h2 = egri_coz(model_metni, "model_jca", nid)
        hatalar += h1 + h2
        if not olcum and not h1:
            hatalar.append("Ses yutma eğrisi (frekans ve α) girilmedi")

        n, a = yollar()
        numuneler, alfalar = ham_oku(n, KT.NUMUNE_SUTUNLARI), ham_oku(a, KT.ALFA_SUTUNLARI)
        if nid and nid != eski and any(s["numune_id"] == nid for s in numuneler):
            hatalar.append(f"{nid} zaten var; düzenlemek için listeden 'Düzenle'yi kullanın")
        if hatalar:
            return sayfa(form, alfa_metni, model_metni, eski, hatalar, 400)

        silinecek = {nid, eski}
        numuneler = [s for s in numuneler if s["numune_id"] not in silinecek] + [form]
        alfalar = [r for r in alfalar if r["numune_id"] not in silinecek] + olcum + model

        # Önce geçici kopyada bütün katalog denetlenir; ancak geçerliyse asıl dosyalar değişir.
        with tempfile.TemporaryDirectory() as gecici:
            gn, ga = Path(gecici) / "numuneler.csv", Path(gecici) / "alfa.csv"
            ham_yaz(gn, KT.NUMUNE_SUTUNLARI, numuneler)
            ham_yaz(ga, KT.ALFA_SUTUNLARI, alfalar)
            try:
                KT.katalog_oku(gn, ga)
            except KT.KatalogHatasi as e:
                return sayfa(form, alfa_metni, model_metni, eski, [str(e)], 400)
            n.parent.mkdir(parents=True, exist_ok=True)
            for kaynak, hedef in ((gn, n), (ga, a)):
                if hedef.exists():
                    shutil.copy(hedef, hedef.with_suffix(".csv.yedek"))
                shutil.copy(kaynak, hedef)
        flash(f"{nid} kaydedildi ({len(olcum)} frekans noktası).", "basari")
        for uyari in tutarlilik_uyarilari(form, numuneler, nid):
            flash(f"{nid}: {uyari}", "uyari")
        return redirect(url_for("literatur"))

    @app.post("/literatur/<nid>/sil")
    def literatur_sil(nid):
        n, a = yollar()
        numuneler = ham_oku(n, KT.NUMUNE_SUTUNLARI)
        if not any(s["numune_id"] == nid for s in numuneler):
            abort(404)
        for dosya, sutun, satirlar in ((n, KT.NUMUNE_SUTUNLARI, numuneler), (a, KT.ALFA_SUTUNLARI, ham_oku(a, KT.ALFA_SUTUNLARI))):
            shutil.copy(dosya, dosya.with_suffix(".csv.yedek"))
            ham_yaz(dosya, sutun, [s for s in satirlar if s["numune_id"] != nid])
        flash(f"{nid} silindi (önceki hâlin yedeği .csv.yedek dosyasında).", "basari")
        return redirect(url_for("literatur"))

    @app.post("/literatur/analiz")
    def literatur_analiz():
        n, a = yollar()
        katalog, _ = katalog_durumu()
        if katalog is not None and not katalog:
            flash("Katalog boş: analiz için önce numune girin.", "hata")
            return redirect(url_for("literatur"))
        try:
            LR.calistir(n, a, app.config["LITERATUR_CIKTI"], app.config["MALIYET_DOSYASI"],
                        model_dosyasi=app.config["MODEL_DOSYASI"])
        except (KT.KatalogHatasi, ValueError, FileNotFoundError) as e:
            flash(f"Analiz çalıştırılamadı: {e}", "hata")
            return redirect(url_for("literatur"))
        flash("Analiz tamamlandı.", "basari")
        return redirect(url_for("rapor"))

    @app.get("/literatur/rapor")
    def literatur_rapor():
        """Eski adres: rapor artık Rapor sekmesinde."""
        return redirect(url_for("rapor"))

    @app.get("/literatur/dosya/<ad>")
    def literatur_dosya(ad):
        izinli = {"numuneler.csv": Path(app.config["LITERATUR_KLASORU"]),
                  "alfa.csv": Path(app.config["LITERATUR_KLASORU"]),
                  "senaryolar.csv": Path(app.config["LITERATUR_CIKTI"]),
                  "senaryolar_duyarlilik.csv": Path(app.config["LITERATUR_CIKTI"]),
                  "rapor.md": Path(app.config["LITERATUR_CIKTI"])}
        if re.fullmatch(r"sinama_M\d\.png", ad):
            izinli[ad] = Path(app.config["LITERATUR_CIKTI"])
        if ad not in izinli or not (izinli[ad] / ad).exists():
            abort(404)
        return send_file(izinli[ad] / ad, as_attachment=not ad.endswith(".png"), download_name=ad)
