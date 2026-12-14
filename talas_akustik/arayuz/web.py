"""Web arayüzü — üç sekme (Şekil 1, sistem mimarisi).

Çalıştırma (proje kökünde):
    python -m talas_akustik.arayuz.web
Ardından tarayıcıda: http://127.0.0.1:5000

Sekmeler:
  Simülasyon : girdiler → ses yutma grafiği (hedef karşılandı mı?) + tartım listesi.
               Şekil 1'in sol yarısı. Kalibrasyon yapıldıysa ayarlı K kendiliğinden kullanılır.
  Doğrulama  : ① kör tahmin → ② ölçüm yükleme → ③ kalibrasyon ve doğrulama.
               Şekil 1'in sağ yarısı: modeli ölçümle gerçeğe ayarlama süreci.
  Rapor      : bütün sonuçların özeti.

İlke: Bu dosya HİÇBİR HESAP YAPMAZ. Formdan değeri alır, test edilmiş
modülleri çağırır, sonucu şablona verir.

Temel kavramlar:
  route  : @app.get("/") → bu adres istenince altındaki fonksiyon çalışır.
  GET    : sayfayı görüntüle (adresteki ?yogunluk=400 gibi parametreler).
  POST   : veri değiştir (reçete kaydet, kör tahmin kaydet, dosya yükle).
  şablon : render_template("x.html", ...) → sablonlar/x.html doldurulur (Jinja2).
  flash  : bir sonraki sayfada bir kez gösterilecek mesaj.
  PRG    : POST'tan sonra redirect → tarayıcıda "yenile" formu tekrar göndermez.
"""

import base64
import dataclasses
import io
import os
import secrets
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")   # sunucuda pencere açılmaz; grafikler bellekte PNG olarak üretilir

import markdown as md  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from flask import Flask, Response, abort, flash, redirect, render_template, request, url_for  # noqa: E402

from talas_akustik import sabitler  # noqa: E402
from talas_akustik.arayuz import literatur_web  # noqa: E402
from talas_akustik.akustik.belirsizlik import belirsizlik_analizi  # noqa: E402
from talas_akustik.akustik.tahmin import MODELLER, tahmin_et  # noqa: E402
from talas_akustik.ciktilar import rapor as rapor_modulu  # noqa: E402
from talas_akustik.ciktilar.grafik import (  # noqa: E402
    dogrulama_grafigi, kalibrasyon_grafigi, olcum_serisi, ses_yutma_grafigi, tahmin_serisi,
)
from talas_akustik.ciktilar.hedef_kontrolu import tahmin_hedef_kontrolu  # noqa: E402
from talas_akustik.ciktilar.tartim_listesi import tartim_listesi_sozluk  # noqa: E402
from talas_akustik.girdiler import birimler, recete_deposu  # noqa: E402
from talas_akustik.girdiler.dogrulayici import GecersizGirdiHatasi  # noqa: E402
from talas_akustik.girdiler.recete import baglayicilari_yukle, recete_olustur  # noqa: E402
from talas_akustik.kayit import olcum_kaydi, tahmin_kaydi  # noqa: E402
from talas_akustik.kayit.olcum_kaydi import OlcumVeriHatasi  # noqa: E402
from talas_akustik.tartim import recete_tartimi  # noqa: E402

KLASOR = Path(__file__).resolve().parent

MENU = [("simulasyon", "Simülasyon"), ("literatur", "Literatür verisi"), ("dogrulama", "Doğrulama"), ("rapor", "Rapor")]

# Simülasyon formu: (form adı, etiket, birim, varsayılan, ipucu). Sık değişenler önce.
# İpuçları kısa tutulur: girdinin ses yutmaya (α) etkisi, değer girilirken görünsün.
ANA_ALANLAR = [
    ("b", "Bağlayıcı oranı", "%", "20", "kuru talaşa göre · modelde α'ya etkisi az"),
    ("yogunluk", "Yoğunluk", "kg/m³", "400", "çok düşük de çok yüksek de α'yı düşürür"),
    ("kalinlik", "Kalınlık", "mm", "20", "↑ α artar, özellikle kalın seslerde"),
    ("bosluk", "Arka hava boşluğu", "mm", "30", "0 = duvara dayalı · ↑ α artar, özellikle kalın seslerde"),
    ("en", "Levha eni", "mm", "300", "α'yı değiştirmez, yalnızca tartımı"),
    ("boy", "Levha boyu", "mm", "300", "α'yı değiştirmez, yalnızca tartımı"),
]
GELISMIS_ALANLAR = [
    ("tane", "Tane boyutu", "mm", "1.5", "↓ küçüldükçe hava zor geçer, σ artar"),
    ("nem", "Talaş nemi", "%", "4", "kuru esasa göre"),
    ("cozelti", "Çözelti kuru madde", "%", "50", "100 = toz bağlayıcı"),
    ("kayip", "Pres/kenar kaybı", "%", "0", "ölçülmüşse"),
    ("K", "K katsayısı", "", "", "boş = otomatik"),
]
MODEL_SECENEKLERI = MODELLER   # {"miki": "Miki (1990)", "jca": "JCA (tanecikli kapanış)"}
# Form alanı ↔ reçete dosyasındaki alan
FORM_RECETE = {
    "b": "baglayici_yuzde", "yogunluk": "hedef_yogunluk_kgm3", "kalinlik": "kalinlik_mm",
    "bosluk": "hava_boslugu_mm", "tane": "tane_boyutu_mm", "nem": "talas_nemi_yuzde", "cozelti": "cozelti_yuzde",
}

ALAN_ETIKETLERI = {
    "baglayici_orani": "Bağlayıcı oranı", "baglayici_turu": "Bağlayıcı türü",
    "hedef_yogunluk": "Yoğunluk", "kalinlik": "Kalınlık", "tane_boyutu": "Tane boyutu",
    "hava_boslugu": "Hava boşluğu", "talas_nemi": "Talaş nemi",
    "cozelti_orani": "Çözelti kuru madde", "ad": "Reçete adı",
}


# ---------- yardımcılar ----------

def sayi_oku(deger, etiket: str, hatalar: list[str]) -> float | None:
    """Formdan sayı okur; Türkçe ondalık virgülü kabul eder."""
    if deger is None or not str(deger).strip():
        hatalar.append(f"{etiket}: boş bırakılamaz")
        return None
    try:
        return float(str(deger).strip().replace(",", "."))
    except ValueError:
        hatalar.append(f"{etiket}: {deger!r} bir sayı değil")
        return None


def insan_dili(mesaj: str) -> str:
    """'hedef_yogunluk: ...' → 'Yoğunluk: ...'"""
    alan, ayirici, kalan = mesaj.partition(":")
    if ayirici and alan.strip() in ALAN_ETIKETLERI:
        return f"{ALAN_ETIKETLERI[alan.strip()]}:{kalan}"
    return mesaj


def sekil_svg(fig) -> str:
    """Matplotlib şeklini <img src="..."> içine gömülebilir SVG'ye çevirir.

    SVG vektöreldir: her ekranda ve her yakınlaştırmada keskin kalır. Yazılar
    çizgiye çevrildiği için (svg.fonttype = "path") her bilgisayarda aynı görünür.
    Rapor için indirilen grafikler ayrıca yüksek çözünürlüklü PNG'dir (/grafik/...).
    """
    tampon = io.BytesIO()
    with matplotlib.rc_context({"svg.fonttype": "path"}):
        fig.savefig(tampon, format="svg", bbox_inches="tight")
    plt.close(fig)
    return "data:image/svg+xml;base64," + base64.b64encode(tampon.getvalue()).decode("ascii")


def tr(x: float, basamak: int = 2) -> str:
    return f"{x:.{basamak}f}".replace(".", ",")


def binlik(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".")


# ---------- uygulama ----------

def create_app(ayarlar: dict | None = None) -> Flask:
    app = Flask(__name__, template_folder=str(KLASOR / "sablonlar"), static_folder=str(KLASOR / "statik"))
    app.config.update(
        SECRET_KEY=secrets.token_hex(16),
        RECETE_DOSYASI=recete_deposu.RECETE_DOSYASI,
        TAHMIN_KLASORU=recete_deposu.TAHMIN_KLASORU,
        OLCUM_KLASORU=olcum_kaydi.OLCUM_KLASORU,
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
    )
    if ayarlar:
        app.config.update(ayarlar)

    app.jinja_env.filters.update(tr=tr, binlik=binlik, insan_dili=insan_dili)
    literatur_web.kaydet(app)

    @app.context_processor
    def ortak():
        return {"menu": MENU, "aktif": request.endpoint}

    def depo():
        return {"dosya": app.config["RECETE_DOSYASI"], "tahmin_klasoru": app.config["TAHMIN_KLASORU"]}

    def durum():
        return rapor_modulu.proje_durumu(app.config["RECETE_DOSYASI"], app.config["OLCUM_KLASORU"],
                                         app.config["TAHMIN_KLASORU"])

    @app.errorhandler(500)
    def sunucu_hatasi(hata):
        """Beklenmeyen hatayı tarayıcıda açıklar (uygulama yalnızca yerelde çalışır)."""
        import traceback
        asil = getattr(hata, "original_exception", None) or hata
        proje = str(KLASOR.parents[1])
        satirlar = [f"{Path(c.filename).relative_to(proje)} · satır {c.lineno} · {c.name}()"
                    for c in traceback.extract_tb(asil.__traceback__) if proje in c.filename]
        return render_template("hata.html", tur=type(asil).__name__, mesaj=str(asil), satirlar=satirlar[-4:]), 500

    # ================= 1. SİMÜLASYON =================
    @app.get("/")
    def simulasyon():
        receteler = recete_deposu.ham_receteler(app.config["RECETE_DOSYASI"])
        baglayicilar = baglayicilari_yukle()

        # Değerler: önce varsayılanlar, varsa kayıtlı reçete, en son adresteki parametreler
        degerler = {ad: v for ad, _, _, v, _ in ANA_ALANLAR + GELISMIS_ALANLAR}
        degerler["baglayici"] = "sitrik_asit"
        degerler["model"] = "miki"
        yuklenen = request.args.get("recete")
        if yuklenen in receteler:
            ham = receteler[yuklenen]
            degerler["baglayici"] = ham["baglayici_turu"]
            for form_adi, dosya_adi in FORM_RECETE.items():
                degerler[form_adi] = str(ham[dosya_adi])
        for anahtar in degerler:
            if anahtar in request.args:
                degerler[anahtar] = request.args[anahtar]

        hesapla = "hesapla" in request.args or yuklenen in receteler or not request.args
        sonuc, hatalar, uyarilar = None, [], []

        # K: kullanıcı girdiyse o; yoksa kalibrasyon varsa ayarlı K; yoksa teorik başlangıç K
        d = durum()
        if degerler["model"] not in MODEL_SECENEKLERI:
            hatalar.append(f"Model: {degerler['model']!r} bilinmiyor")
            degerler["model"] = "miki"
        model = degerler["model"]
        kal = (d.model_karsilastirmasi.get(model, {}).get("kalibrasyon")
               if model != "miki" else d.kalibrasyon)
        if degerler["K"].strip():
            K = sayi_oku(degerler["K"], "K katsayısı", hatalar)
            if K is not None and K <= 0:
                hatalar.append("K katsayısı pozitif olmalı")
            K_kaynagi = "elle girildi"
        elif kal is not None:
            K, K_kaynagi = kal.K, "ölçümlerle ayarlandı"
        else:
            K, K_kaynagi = sabitler.K_BASLANGIC, "teorik"

        if hesapla:
            sayilar = {ad: sayi_oku(degerler[ad], etiket, hatalar)
                       for ad, etiket, _, _, _ in ANA_ALANLAR + GELISMIS_ALANLAR if ad != "K"}
            for ad, etiket in (("en", "Levha eni"), ("boy", "Levha boyu")):
                if sayilar[ad] is not None and sayilar[ad] <= 0:
                    hatalar.append(f"{etiket} pozitif olmalı")
            if sayilar["kayip"] is not None and not 0 <= sayilar["kayip"] < 100:
                hatalar.append("Pres/kenar kaybı %0 ile %100 arasında olmalı")

            if not hatalar:
                try:
                    recete, uyarilar = recete_olustur(
                        "Simulasyon", degerler["baglayici"], sayilar["b"], sayilar["yogunluk"],
                        sayilar["kalinlik"], sayilar["tane"], sayilar["nem"], sayilar["cozelti"],
                        hava_boslugu_mm=sayilar["bosluk"])
                    uyarilar = [insan_dili(u) for u in uyarilar]
                except GecersizGirdiHatasi as e:
                    hatalar.extend(insan_dili(h) for h in e.hatalar)
                else:
                    t = tahmin_et(recete, K=K, model=model)
                    hk = tahmin_hedef_kontrolu(t)
                    uyarilar = uyarilar + list(t.uyarilar)
                    try:
                        bel = belirsizlik_analizi(recete, K=K, model=model, n=200)
                    except ValueError:
                        bel = None
                    tartim = recete_tartimi(recete, en=birimler.mm_den_m(sayilar["en"]),
                                            boy=birimler.mm_den_m(sayilar["boy"]),
                                            kayip_payi=birimler.yuzde_den_oran(sayilar["kayip"]))
                    liste = tartim_listesi_sozluk(recete, tartim)
                    liste["karisim_nemi_yuzde"] = round(
                        100 * (tartim.talastaki_su + tartim.cozeltideki_su)
                        / (tartim.toplam_kuru_kati * (1 + tartim.kayip_payi)), 1)
                    montaj = ("duvara dayalı" if sayilar["bosluk"] == 0 else f"{sayilar['bosluk']:g} mm boşluk")
                    seri = tahmin_serisi(t, ad=f"Tahmin · {montaj}")
                    if bel is not None:
                        seri = dataclasses.replace(seri, bant_alt=bel.alt, bant_ust=bel.ust)
                    grafik = sekil_svg(ses_yutma_grafigi([seri], "Ses yutma tahmini"))
                    sonuc = {"tahmin": t, "hedef": hk, "liste": liste, "grafik": grafik, "montaj": montaj,
                             "belirsizlik": bel,
                             "olcu": f"{sayilar['en']:g} × {sayilar['boy']:g} × {sayilar['kalinlik']:g} mm"}

        return render_template(
            "simulasyon.html", degerler=degerler, ana_alanlar=ANA_ALANLAR, gelismis_alanlar=GELISMIS_ALANLAR,
            baglayicilar=baglayicilar, receteler=receteler, yuklenen=yuklenen, modeller=MODEL_SECENEKLERI,
            kilitliler={a for a in receteler if recete_deposu.kor_tahmini_var_mi(a, app.config["TAHMIN_KLASORU"])},
            sonuc=sonuc, hatalar=hatalar, uyarilar=uyarilar, K=K, K_kaynagi=K_kaynagi,
            gelismis_acik=bool(degerler["K"].strip()) or degerler["model"] != "miki" or any(
                degerler[a] != v for a, _, _, v, _ in GELISMIS_ALANLAR if a != "K"),
            tarih=datetime.now().strftime("%d.%m.%Y"),
        ), (400 if hatalar else 200)

    @app.post("/recete/kaydet")
    def recete_kaydet():
        form = request.form
        ad = form.get("ad", "").strip()
        hatalar: list[str] = []
        ham = {"baglayici_turu": form.get("baglayici", "")}
        for form_adi, dosya_adi in FORM_RECETE.items():
            ham[dosya_adi] = sayi_oku(form.get(form_adi), form_adi, hatalar)
        # Hata olursa forma girilen değerlerle simülasyona geri dön (girdiler kaybolmasın)
        geri = redirect(url_for("simulasyon", **{k: v for k, v in form.items() if k not in ("ad", "hesapla")},
                                hesapla=1))
        if hatalar:
            flash("Reçete kaydedilmedi: " + "; ".join(hatalar), "hata")
            return geri
        var_mi = ad in recete_deposu.ham_receteler(app.config["RECETE_DOSYASI"])
        try:
            recete_deposu.recete_kaydet(ad, ham, yeni_mi=not var_mi, **depo())
        except GecersizGirdiHatasi as e:
            flash("Reçete kaydedilmedi: " + "; ".join(insan_dili(h) for h in e.hatalar), "hata")
            return geri
        except recete_deposu.ReceteDepoHatasi as e:
            flash(f"Reçete kaydedilmedi: {e}", "hata")
            return geri
        flash(f"{ad} {'güncellendi' if var_mi else 'kaydedildi'}.", "basari")
        return redirect(url_for("simulasyon", recete=ad))

    @app.post("/recete/<ad>/sil")
    def recete_sil(ad):
        try:
            recete_deposu.recete_sil(ad, **depo())
            flash(f"{ad} silindi.", "basari")
        except recete_deposu.ReceteDepoHatasi as e:
            flash(str(e), "hata")
        return redirect(url_for("simulasyon"))

    # ================= 2. DOĞRULAMA =================
    OLCUM_DOSYALARI = {
        "numuneler": ("numuneler.csv", olcum_kaydi.NUMUNE_SUTUNLARI, olcum_kaydi.numuneleri_oku),
        "alfa": ("alfa_olcumleri.csv", olcum_kaydi.ALFA_SUTUNLARI, olcum_kaydi.alfa_olcumlerini_oku),
    }
    MONTAJ_ADI = {"K1": "Koşul 1 · duvara dayalı", "K2": "Koşul 2 · 30 mm boşluk"}

    @app.get("/dogrulama")
    def dogrulama():
        d = durum()

        # --- ① Kör tahmin ---
        kayitlar = d.kor_kayitlari
        kor_satirlari = []
        for ad in recete_deposu.ham_receteler(app.config["RECETE_DOSYASI"]):
            n = sum(1 for k in kayitlar if k["kayit"] and k["kayit"]["recete"]["ad"] == ad)
            kor_satirlari.append({"ad": ad, "kayit_sayisi": n, "gecerli": ad in d.receteler,
                                  "rol": ("kalibrasyon" if ad in sabitler.KALIBRASYON_RECETELERI
                                          else "doğrulama" if ad == sabitler.DOGRULAMA_RECETESI else "")})
        gecerli = [k for k in kayitlar if k["kayit"]]
        eposta = None
        if gecerli:
            satirlar = [
                f"{k['kayit']['recete']['ad']} · {MONTAJ_ADI['K1' if k['kayit']['kullanilan']['hava_boslugu_m'] == 0 else 'K2']}"
                f" · K = {k['kayit']['kullanilan']['K']:.0f} · {k['kayit']['kayit_zamani_utc']} UTC\n"
                f"    SHA-256: {k['kayit']['parmak_izi_sha256']}" for k in gecerli]
            eposta = ("Konu: MHN 4001 Grup 2 — kör tahmin ön kaydı\n\nHocam merhaba,\n\n"
                      "Akustik simülasyon aracının kör tahminleri levha üretiminden ve ölçümden önce kaydedilmiştir. "
                      "Kayıtların sonradan değiştirilmediğini gösterebilmek için parmak izlerini (SHA-256) aşağıda iletiyoruz:\n\n"
                      + "\n".join(satirlar) + "\n\nSaygılarımızla,\nMHN 4001 Grup 2 — Bilgisayar Mühendisliği ekibi")

        # --- ② Ölçümler ---
        klasor = Path(app.config["OLCUM_KLASORU"])
        dosyalar = []
        for anahtar, (ad, _, _) in OLCUM_DOSYALARI.items():
            yol = klasor / ad
            satir = 0
            if yol.exists():
                satir = max(sum(1 for x in yol.read_text(encoding="utf-8-sig").splitlines()
                                if x.strip() and not x.lstrip().startswith("#")) - 1, 0)
            dosyalar.append({"anahtar": anahtar, "ad": ad, "var": yol.exists(), "satir": satir})
        olculen_adlar = sorted({a for a, _ in d.olcumler})
        secili = request.args.get("olcum") or (olculen_adlar[0] if olculen_adlar else None)
        olcum_grafik = None
        if secili in olculen_adlar:
            seriler = [olcum_serisi(oz.frekanslar, oz.ortalama, oz.std,
                                    ad=f"Koşul {k} · {'duvara dayalı' if k == 1 else '30 mm boşluk'}")
                       for (a, k), oz in sorted(d.olcumler.items()) if a == secili]
            olcum_grafik = sekil_svg(ses_yutma_grafigi(seriler, f"{secili} ölçümleri (ortalama ± std)"))

        # --- ③ Kalibrasyon ve doğrulama ---
        kal_grafik = sekil_svg(kalibrasyon_grafigi(d.kalibrasyon)) if d.kalibrasyon else None
        dog_grafik = sekil_svg(dogrulama_grafigi(d.dogrulama)) if d.dogrulama else None
        k2_grafik = None
        if d.dogrulama and d.dogrulama.kosul2:
            k2 = d.dogrulama.kosul2
            k2_grafik = sekil_svg(ses_yutma_grafigi(
                [olcum_serisi(k2["frekanslar"], k2["olcum"], k2["olcum_std"], ad=f"{d.dogrulama.recete_adi} ölçüm"),
                 tahmin_serisi(k2["tahmin"], ad=f"Tahmin (K={k2['tahmin'].K:.0f}, ayar yok)")],
                f"{d.dogrulama.recete_adi} · Koşul 2 (30 mm boşluk): bağımsız sınama"))

        return render_template(
            "dogrulama.html", d=d, kor_satirlari=kor_satirlari, kayitlar=kayitlar, eposta=eposta,
            montaj_adi=MONTAJ_ADI, K_degerleri=sabitler.KOR_TAHMIN_K_DEGERLERI,
            dosyalar=dosyalar, olculen_adlar=olculen_adlar, secili=secili, olcum_grafik=olcum_grafik,
            kal_grafik=kal_grafik, dog_grafik=dog_grafik, k2_grafik=k2_grafik, K_baslangic=sabitler.K_BASLANGIC,
        )

    @app.post("/kor-tahmin/<ad>")
    def kor_tahmin_kaydet(ad):
        if ad not in recete_deposu.ham_receteler(app.config["RECETE_DOSYASI"]):
            abort(404)
        if recete_deposu.kor_tahmini_var_mi(ad, app.config["TAHMIN_KLASORU"]):
            flash(f"{ad} için kör tahmin zaten kaydedilmiş; ikinci kez kaydedilemez.", "hata")
            return redirect(url_for("dogrulama"))
        try:
            recete, _ = recete_deposu.recete_getir(ad, app.config["RECETE_DOSYASI"])
        except (GecersizGirdiHatasi, recete_deposu.ReceteDepoHatasi) as e:
            flash(f"{ad} geçersiz, kör tahmin yapılamaz: {e}", "hata")
            return redirect(url_for("dogrulama"))
        # 2 model × 2 K × 2 montaj, aynı zaman damgasıyla (defter kararları 4.1 ve 6.2).
        # JCA kör tahmini de ölçümden ÖNCE kaydedilir; böylece iki model RD'de adil karşılaştırılır.
        zaman = datetime.now(timezone.utc)
        n = 0
        for model in MODELLER:
            for K in sabitler.KOR_TAHMIN_K_DEGERLERI:
                for D in (sabitler.KOSUL1_HAVA_BOSLUGU, sabitler.KOSUL2_HAVA_BOSLUGU):
                    tahmin_kaydi.tahmin_kaydet(tahmin_et(recete, K=K, hava_boslugu=D, model=model), "kor",
                                               klasor=app.config["TAHMIN_KLASORU"], zaman=zaman)
                    n += 1
        flash(f"{ad}: {n} kör tahmin kaydedildi, reçete kilitlendi. E-posta metnini hocaya gönderin.", "basari")
        return redirect(url_for("dogrulama"))

    @app.post("/olcumler/yukle")
    def olcum_yukle():
        tur = request.form.get("tur")
        dosya = request.files.get("dosya")
        geri = redirect(url_for("dogrulama") + "#olcumler")
        if tur not in OLCUM_DOSYALARI or dosya is None or not dosya.filename:
            flash("Dosya türü seçin ve bir CSV dosyası ekleyin.", "hata")
            return geri
        if not dosya.filename.lower().endswith(".csv"):
            flash("Yalnızca .csv dosyası yüklenebilir (Excel'de: Farklı Kaydet → CSV).", "hata")
            return geri
        ad, _, okuyucu = OLCUM_DOSYALARI[tur]
        klasor = Path(app.config["OLCUM_KLASORU"])
        klasor.mkdir(parents=True, exist_ok=True)
        hedef = klasor / ad
        fd, gecici = tempfile.mkstemp(dir=klasor, suffix=".csv")
        try:
            with os.fdopen(fd, "wb") as f:
                dosya.save(f)
            try:
                okuyucu(Path(gecici))           # önce doğrula; hatalıysa eski dosyaya dokunma
            except (OlcumVeriHatasi, UnicodeDecodeError) as e:
                flash(f"{dosya.filename} yüklenmedi: {e}", "hata")
                return geri
            if hedef.exists():                    # eski dosyanın tarihli yedeği
                shutil.copy2(hedef, klasor / f"{hedef.stem}.yedek-{datetime.now():%Y%m%d-%H%M%S}.csv")
            os.replace(gecici, hedef)
            gecici = None
            flash(f"{dosya.filename} → {ad} olarak yüklendi.", "basari")
        finally:
            if gecici:
                Path(gecici).unlink(missing_ok=True)
        return geri

    @app.get("/olcumler/sablon/<tur>")
    def olcum_sablonu(tur):
        if tur not in OLCUM_DOSYALARI:
            abort(404)
        ad, sutunlar, _ = OLCUM_DOSYALARI[tur]
        return Response(",".join(sutunlar) + "\n", mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename={ad}"})

    # ================= 3. RAPOR =================
    @app.get("/rapor")
    def rapor():
        html = md.markdown(rapor_modulu.markdown_rapor(durum()), extensions=["tables"])
        return render_template("rapor.html", rapor_html=html)

    @app.get("/rapor.md")
    def rapor_indir():
        return Response(rapor_modulu.markdown_rapor(durum()), mimetype="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename=akustik_rapor_{datetime.now():%Y%m%d}.md"})

    @app.get("/grafik/<ad>.png")
    def grafik_indir(ad):
        d = durum()
        if ad == "kalibrasyon" and d.kalibrasyon:
            fig = kalibrasyon_grafigi(d.kalibrasyon)
        elif ad == "dogrulama" and d.dogrulama:
            fig = dogrulama_grafigi(d.dogrulama)
        else:
            abort(404)
        tampon = io.BytesIO()
        fig.savefig(tampon, format="png", bbox_inches="tight", dpi=200)
        plt.close(fig)
        return Response(tampon.getvalue(), mimetype="image/png",
                        headers={"Content-Disposition": f"attachment; filename={ad}.png"})

    return app


def konsolu_hazirla():
    """Windows konsolu (ör. Türkçe cp1254) bazı karakterleri yazamaz; çökmek yerine '?' yazılsın."""
    for akim in (sys.stdout, sys.stderr):
        try:
            akim.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def main():
    konsolu_hazirla()
    app = create_app()
    print("Talaş Akustik Simülasyon Aracı -> http://127.0.0.1:5000  (durdurmak için Ctrl+C)")
    app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()