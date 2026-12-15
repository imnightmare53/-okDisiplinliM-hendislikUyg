"""Web arayüzü (Şekil 1, sistem mimarisi).

Çalıştırma (proje kökünde):
    python -m talas_akustik.arayuz.web
Ardından tarayıcıda: http://127.0.0.1:5000

Sekmeler (aracın üç işlevi):
  Simülasyon      : tasarım ve karar desteği + üretim desteği. Reçete → literatürle
                    ayarlanmış modelle α eğrisi, hata payı, hedef ve maliyet olasılığı;
                    hammadde partisine göre tartım listesi.
  Literatür verisi: katalog girişi ve analiz (arayuz/literatur_web.py) → veri/model.json.
  Teknik föy      : seçilen panelin farklı montajlarda beklenen α değerleri (yazdırılabilir).
  Rapor           : son literatür analizinin raporu.

Model: veri/model.json (analizde seçilen model). Dosya yoksa kuramsal M3
(K = 180, ρ_p = 500 kg/m³) kullanılır ve sayfada uyarı gösterilir.

İlke: Bu dosya HİÇBİR HESAP YAPMAZ. Formdan değeri alır, test edilmiş
modülleri çağırır, sonucu şablona verir.

Temel kavramlar:
  route  : @app.get("/") → bu adres istenince altındaki fonksiyon çalışır.
  GET    : sayfayı görüntüle (adresteki ?yogunluk=400 gibi parametreler).
  POST   : veri değiştir (reçete kaydet, numune kaydet, analiz çalıştır).
  şablon : render_template("x.html", ...) → sablonlar/x.html doldurulur (Jinja2).
  flash  : bir sonraki sayfada bir kez gösterilecek mesaj.
  PRG    : POST'tan sonra redirect → tarayıcıda "yenile" formu tekrar göndermez.
"""

import base64
import dataclasses
import io
import re
import secrets
import sys
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")   # sunucuda pencere açılmaz; grafikler bellekte PNG olarak üretilir

import markdown as md  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from flask import Flask, Response, flash, redirect, render_template, request, url_for  # noqa: E402

from talas_akustik import sabitler  # noqa: E402
from talas_akustik.akustik.miki import miki_gecerli_mi  # noqa: E402
from talas_akustik.arayuz import literatur_web  # noqa: E402
from talas_akustik.ciktilar.grafik import Seri, ses_yutma_grafigi  # noqa: E402
from talas_akustik.ciktilar.hedef_kontrolu import hedef_kontrolu, resmi_montaj_mi  # noqa: E402
from talas_akustik.ciktilar.tartim_listesi import tartim_listesi_sozluk  # noqa: E402
from talas_akustik.girdiler import birimler, recete_deposu  # noqa: E402
from talas_akustik.girdiler.dogrulayici import GecersizGirdiHatasi  # noqa: E402
from talas_akustik.girdiler.recete import baglayicilari_yukle, recete_olustur  # noqa: E402
from talas_akustik.literatur import hedef as H  # noqa: E402
from talas_akustik.literatur import maliyet as ML  # noqa: E402
from talas_akustik.literatur import modeller as M  # noqa: E402
from talas_akustik.tartim import recete_tartimi  # noqa: E402

KLASOR = Path(__file__).resolve().parent

MENU = [("simulasyon", "Simülasyon"), ("literatur", "Literatür verisi"), ("teknik_foy", "Teknik föy"), ("rapor", "Rapor")]

KURAMSAL_UYARI = ("Model henüz literatür verisiyle ayarlanmadı; sonuçlar yalnızca kuramsaldır. "
                  "Literatür verisi sekmesinden analizi çalıştırın.")
ESKI_MODEL_UYARISI = "Katalog son analizden sonra değişti; analizi yeniden çalıştırın."

N_DENEME = 300          # Monte Carlo deneme sayısı (sayfa başına)
FOY_MONTAJLARI_MM = (0, 30, 50, 100)     # teknik föydeki arka hava boşlukları
FOY_NOTU = ("Bu değerler ölçüm değil, literatür verisiyle kalibre edilmiş modellerden elde edilen "
            "mühendislik tahminleridir. Dik gelişli ses yutma katsayısıdır; NRC değildir.")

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
# Hammadde partisinden partiye değişen ölçümler: her partide yeniden girilir.
PARTI_ALANLAR = [
    ("nem", "Talaş nemi", "%", "4", "etüvde ölçülen, kuru esasa göre · tartımı değiştirir"),
    ("tane", "Tane boyutu", "mm", "1.5", "elek analizi · ↓ küçüldükçe hava zor geçer, α değişir"),
]
GELISMIS_ALANLAR = [
    ("cozelti", "Çözelti kuru madde", "%", "50", "100 = toz bağlayıcı"),
    ("kayip", "Pres/kenar kaybı", "%", "0", "ölçülmüşse"),
    ("K", "K katsayısı", "", "", "boş = analizde ayarlanan"),
]
TUM_ALANLAR = ANA_ALANLAR + PARTI_ALANLAR + GELISMIS_ALANLAR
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


def sayi(x: float) -> str:
    """1.25 → '1,25' (gereksiz sıfır yazılmaz)."""
    return f"{x:g}".replace(".", ",")


def yuzde(p: float) -> str:
    return f"%{100 * p:.0f}"


def montaj_adi(bosluk_mm: float) -> str:
    return "duvara dayalı" if bosluk_mm == 0 else f"{bosluk_mm:g} mm boşluk"


def model_secenekleri(model: H.KayitliModel) -> dict:
    """Elle seçilebilecek fiziksel modeller. M4 yalnızca analizden ilişkiler geldiyse."""
    return {k: f"{k} · {m.ad}" for k, m in M.MODELLER.items()
            if k != "M0" and (k != "M4" or model.iliskiler is not None)}


def hata_ayrimi_metni(model: H.KayitliModel) -> str:
    """α aralığının hangi model hatasına dayandığı; dış sınama hatası ondan büyükse ayrıca söylenir."""
    kip = model.hata_kipi(model.ana_hata_kipi)
    if kip["kaynak"] == "ic_sinama":
        seri = len({o["seri"] for o in kip["ornekler"]})
        metin = (f"α aralığı ve olasılık iç sınama hatasına dayanır (MAE {tr(model.ic_mae, 3)}; {seri} seri)."
                 if model.ic_mae is not None else f"α aralığı ve olasılık iç sınama hatasına dayanır ({seri} seri).")
        if model.dis_mae is None:
            return metin + " Dış sınama verisi yok."
        if model.ic_mae is None or model.dis_mae > model.ic_mae:
            return metin + f" Dış sınamada hata daha büyüktür (MAE {tr(model.dis_mae, 3)}); bu aralık onu kapsamaz."
        return metin + f" Dış sınama MAE {tr(model.dis_mae, 3)}."
    if kip["kaynak"] == "dis_sinama":
        return (f"α aralığı ve olasılık dış sınama hatasına dayanır"
                f"{f' (MAE {tr(model.dis_mae, 3)})' if model.dis_mae is not None else ''}.")
    return f"α aralığına model hatası eklenmedi: {kip['kaynak']}."


def kapsam_disi_mi(kapsam: dict | None) -> bool:
    return bool(kapsam) and kapsam["durum"] != "kapsam_ici"


def kapsam_etiketi(kapsam: dict | None) -> str | None:
    """Hedef kutusundaki etiket; kapsam içindeyse veya kapsam kaydı yoksa None."""
    if not kapsam_disi_mi(kapsam):
        return None
    return f"Kapsam dışı — ekstrapolasyon: {', '.join(kapsam['disarida'])}"


def kapsam_aciklamasi(kapsam: dict | None, model: H.KayitliModel) -> str | None:
    """Uyarı listesine giden açıklama: hangi aralıklar, bu reçetede hangi değerler."""
    if not kapsam_disi_mi(kapsam):
        return None
    r = model.kapsam["recete"]
    metin = (f"Kapsam dışı ({H.KAPSAM_ADLARI[kapsam['durum']]}; dışarıda: {', '.join(kapsam['disarida'])}). "
             f"Tahmin, modelin ayarlandığı aralığın dışına taşınmış bir ekstrapolasyondur. Reçete kapsamı "
             f"(kalibrasyon numuneleri): yoğunluk {binlik(r['yogunluk'][0])}–{binlik(r['yogunluk'][1])} kg/m³, "
             f"kalınlık {r['kalinlik'][0]*1000:g}–{r['kalinlik'][1]*1000:g} mm, "
             f"tane boyu {tr(r['tane_boyutu'][0]*1000)}–{tr(r['tane_boyutu'][1]*1000)} mm, "
             f"hava boşluğu {r['hava_boslugu'][0]*1000:g}–{r['hava_boslugu'][1]*1000:g} mm.")
    m = model.kapsam.get("model")
    if m and model.kod in H.MODEL_KAPSAMLI:
        metin += (f" Model kapsamı ({model.kod}): φ {tr(m['phi'][0], 3)}–{tr(m['phi'][1], 3)}, "
                  f"σ {binlik(m['sigma'][0])}–{binlik(m['sigma'][1])} Pa·s/m²; bu reçetede "
                  f"φ = {tr(kapsam['phi'], 3)}, σ = {binlik(kapsam['sigma'])} Pa·s/m².")
    return metin


EGRI_NOTU = "Eğrinin şekli bağımsız doğrulamada tutmamıştır; güvenilir sonuç 500–2000 Hz ortalamasıdır (ᾱ)."


def gecerlilik_metni(model: H.KayitliModel) -> str | None:
    """"Ne zaman güvenilir?" paragrafının sayısal kısmı; sınırlar model.json → kapsam. Kayıt yoksa None."""
    k = getattr(model, "kapsam", None)
    if model.kuramsal or not k or not k.get("recete"):
        return None
    r = k["recete"]
    metin = (f"yoğunluk {binlik(r['yogunluk'][0])}–{binlik(r['yogunluk'][1])} kg/m³, "
             f"kalınlık {r['kalinlik'][0]*1000:g}–{r['kalinlik'][1]*1000:g} mm, "
             f"tane boyu {tr(r['tane_boyutu'][0]*1000)}–{tr(r['tane_boyutu'][1]*1000)} mm, "
             f"hava boşluğu {r['hava_boslugu'][0]*1000:g}–{r['hava_boslugu'][1]*1000:g} mm")
    m = k.get("model")
    if m and model.kod in H.MODEL_KAPSAMLI:
        metin += (f"; φ {tr(m['phi'][0], 3)}–{tr(m['phi'][1], 3)}, "
                  f"σ {binlik(m['sigma'][0])}–{binlik(m['sigma'][1])} Pa·s/m² ({model.kod})")
    return metin


def temkinli_var(model: H.KayitliModel) -> bool:
    """Temkinli kip yalnızca analizde dış sınama hatalarıyla kurulduysa gösterilir."""
    k = model.hata_kipleri.get("temkinli") if model.hata_kipleri else None
    return bool(k) and k.get("kaynak") == "dis_sinama" and k.get("uygulama") == "simetrik"


def elle_ayarla(model: H.KayitliModel, kod: str, K: float | None) -> H.KayitliModel:
    """Gelişmiş ayarlar: model veya K elle değiştirildiyse. LOSO ve model hatası
    yalnızca analizde ayarlanan modele ait olduğu için bırakılır."""
    if kod == model.kod and K is None:
        return model
    params = {"K": K if K is not None else (model.params["K"] if kod == model.kod else sabitler.K_BASLANGIC),
              "rho_p": model.params.get("rho_p", H.KURAMSAL_PARAMETRELER["rho_p"])}
    # Model kapsamı (φ, σ) ana parametrelerle hesaplandığı için elle değişen modelde yalnızca reçete kapsamı kalır.
    kapsam = {**model.kapsam, "model": None} if model.kapsam else {}
    return dataclasses.replace(model, kod=kod, params=params, loso=[], hata_ornekleri=[0.0],
                               hata_kaynagi="yok (model veya K elle değiştirildi)", kuramsal=False,
                               hata_kipleri={}, kapsam=kapsam)


def gecerlilik(girdi: M.PanelGirdisi, model: H.KayitliModel, frekanslar) -> tuple[float, float, np.ndarray | None]:
    """Nominal panel için (φ, σ) ve Miki modellerinde 0,01 ≤ f/σ ≤ 1 geçerliliği."""
    tanim = M.MODELLER[model.kod]
    phi, sigma = M.ara_degerler(girdi, tanim, model.params)
    gecerli = None
    if tanim.akustik == "miki" and np.isfinite(sigma) and sigma > 0:
        gecerli = miki_gecerli_mi(frekanslar, sigma)
    return phi, sigma, gecerli


# ---------- uygulama ----------

def create_app(ayarlar: dict | None = None) -> Flask:
    app = Flask(__name__, template_folder=str(KLASOR / "sablonlar"), static_folder=str(KLASOR / "statik"))
    app.config.update(
        SECRET_KEY=secrets.token_hex(16),
        RECETE_DOSYASI=recete_deposu.RECETE_DOSYASI,
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
    )
    if ayarlar:
        app.config.update(ayarlar)

    app.jinja_env.filters.update(tr=tr, binlik=binlik, insan_dili=insan_dili, yuzde=yuzde, sayi=sayi)
    app.jinja_env.globals["egri_notu"] = EGRI_NOTU
    literatur_web.kaydet(app)       # LITERATUR_*, MALIYET_DOSYASI, MODEL_DOSYASI varsayılanları

    @app.context_processor
    def ortak():
        veri = {"menu": MENU, "aktif": request.endpoint}
        if request.endpoint in ("rapor", "literatur"):        # "Model nasıl çalışıyor?" kutusu bu sayfalarda
            veri["gecerlilik"] = gecerlilik_metni(H.model_yukle(Path(app.config["MODEL_DOSYASI"])))
        return veri

    @app.errorhandler(500)
    def sunucu_hatasi(hata):
        """Beklenmeyen hatayı tarayıcıda açıklar (uygulama yalnızca yerelde çalışır)."""
        import traceback
        asil = getattr(hata, "original_exception", None) or hata
        proje = str(KLASOR.parents[1])
        satirlar = [f"{Path(c.filename).relative_to(proje)} · satır {c.lineno} · {c.name}()"
                    for c in traceback.extract_tb(asil.__traceback__) if proje in c.filename]
        return render_template("hata.html", tur=type(asil).__name__, mesaj=str(asil), satirlar=satirlar[-4:]), 500

    def model_ve_uyarilar() -> tuple[H.KayitliModel, list[str]]:
        """model.json (yoksa kuramsal model) ve modelle ilgili sayfa uyarıları."""
        dosya = Path(app.config["MODEL_DOSYASI"])
        model = H.model_yukle(dosya)
        if model.kuramsal:
            return model, [KURAMSAL_UYARI]
        klasor = Path(app.config["LITERATUR_KLASORU"])
        zaman = dosya.stat().st_mtime
        if any(p.exists() and p.stat().st_mtime > zaman for p in (klasor / "numuneler.csv", klasor / "alfa.csv")):
            return model, [ESKI_MODEL_UYARISI]
        return model, []

    def maliyet_girdileri():
        dosya = Path(app.config["MALIYET_DOSYASI"])
        return ML.maliyet_girdilerini_oku(dosya) if dosya.exists() else None

    def form_oku(args) -> dict:
        """Simülasyon ve teknik föyün ortak girişi: varsayılanlar ← kayıtlı reçete ← adres.

        Döndürür: degerler (form için metin), sayilar, recete (SI, doğrulanmış),
        hatalar, uyarilar, yuklenen (reçete adı).
        """
        receteler = recete_deposu.ham_receteler(app.config["RECETE_DOSYASI"])
        degerler = {ad: v for ad, _, _, v, _ in TUM_ALANLAR}
        degerler.update(baglayici="sitrik_asit", model="", ref_tane=degerler["tane"])
        yuklenen = args.get("recete")
        if yuklenen in receteler:
            ham = receteler[yuklenen]
            degerler["baglayici"] = ham["baglayici_turu"]
            for form_adi, dosya_adi in FORM_RECETE.items():
                degerler[form_adi] = str(ham[dosya_adi])
            degerler["ref_tane"] = degerler["tane"]       # partiyle karşılaştırma için reçete değeri
        for anahtar in degerler:
            if anahtar in args:
                degerler[anahtar] = args[anahtar]

        hatalar, uyarilar, recete = [], [], None
        sayilar = {ad: sayi_oku(degerler[ad], etiket, hatalar) for ad, etiket, _, _, _ in TUM_ALANLAR if ad != "K"}
        ref = degerler["ref_tane"].strip() if isinstance(degerler["ref_tane"], str) else ""
        sayilar["ref_tane"] = sayi_oku(ref, "Reçetedeki tane boyutu", hatalar) if ref else sayilar["tane"]
        sayilar["K"] = None
        if degerler["K"].strip():
            sayilar["K"] = sayi_oku(degerler["K"], "K katsayısı", hatalar)
            if sayilar["K"] is not None and sayilar["K"] <= 0:
                hatalar.append("K katsayısı pozitif olmalı")
        for ad, etiket in (("en", "Levha eni"), ("boy", "Levha boyu")):
            if sayilar[ad] is not None and sayilar[ad] <= 0:
                hatalar.append(f"{etiket} pozitif olmalı")
        if sayilar["kayip"] is not None and not 0 <= sayilar["kayip"] < 100:
            hatalar.append("Pres/kenar kaybı %0 ile %100 arasında olmalı")
        if not hatalar:
            try:
                recete, uyarilar = recete_olustur(
                    yuklenen if yuklenen in receteler else "Simulasyon", degerler["baglayici"], sayilar["b"],
                    sayilar["yogunluk"], sayilar["kalinlik"], sayilar["tane"], sayilar["nem"], sayilar["cozelti"],
                    hava_boslugu_mm=sayilar["bosluk"])
                uyarilar = [insan_dili(u) for u in uyarilar]
            except GecersizGirdiHatasi as e:
                hatalar.extend(insan_dili(h) for h in e.hatalar)
        return {"degerler": degerler, "sayilar": sayilar, "recete": recete, "hatalar": hatalar,
                "uyarilar": uyarilar, "yuklenen": yuklenen if yuklenen in receteler else None,
                "receteler": receteler}

    def panel(recete, hava_boslugu: float | None = None, tane: float | None = None) -> M.PanelGirdisi:
        return M.PanelGirdisi(recete.hedef_yogunluk, recete.kalinlik,
                              recete.tane_boyutu if tane is None else tane,
                              recete.hava_boslugu if hava_boslugu is None else hava_boslugu,
                              recete.baglayici_turu, recete.baglayici_orani)

    # ================= 1. SİMÜLASYON =================
    @app.get("/")
    def simulasyon():
        f = form_oku(request.args)
        degerler, sayilar, hatalar = f["degerler"], f["sayilar"], f["hatalar"]
        model, model_uyarilari = model_ve_uyarilar()
        secenekler = model_secenekleri(model)
        if degerler["model"] and degerler["model"] not in secenekler:
            hatalar.append(f"Model: {degerler['model']!r} bilinmiyor")
        hesapla = "hesapla" in request.args or f["yuklenen"] or not request.args
        sonuc, uyarilar = None, list(f["uyarilar"])

        if hesapla and not hatalar:
            kullanilan = elle_ayarla(model, degerler["model"] or model.kod, sayilar["K"])
            recete = f["recete"]
            mg = maliyet_girdileri()
            bantlar = np.array(sabitler.DEGERLENDIRME_BANTLARI, dtype=float)
            girdi = panel(recete)
            try:
                kipler = (kullanilan.ana_hata_kipi, "temkinli") if temkinli_var(kullanilan) else (kullanilan.ana_hata_kipi,)
                hk = H.hedef_tahminleri(girdi, kullanilan, n=N_DENEME, maliyet_girdileri=mg, frekanslar=bantlar, kipler=kipler)
                h, h_temkinli = hk[kullanilan.ana_hata_kipi], hk.get("temkinli")
                parti_farki = None
                ref = birimler.mm_den_m(sayilar["ref_tane"])
                if not np.isclose(ref, recete.tane_boyutu):
                    h_ref = H.hedef_tahmini(panel(recete, tane=ref), kullanilan, n=N_DENEME, frekanslar=bantlar)
                    parti_farki = {"tane_mm": sayilar["tane"], "ref_tane_mm": sayilar["ref_tane"],
                                   "ref_ort": h_ref.ort_p5_p50_p95_toplam[1],
                                   "fark": h.ort_p5_p50_p95_toplam[1] - h_ref.ort_p5_p50_p95_toplam[1]}
            except (ValueError, KeyError) as e:
                hatalar.append(f"Hesaplanamadı: {e}")
            else:
                phi, sigma, gecerli = gecerlilik(girdi, kullanilan, bantlar)
                if gecerli is not None and not np.all(gecerli):
                    uyarilar.append(f"Miki geçerlilik aralığı (0,01 ≤ f/σ ≤ 1, σ = {sigma:.0f}) dışındaki bantlar: "
                                    f"{bantlar[~gecerli].astype(int).tolist()} Hz")
                if aciklama := kapsam_aciklamasi(h.kapsam, kullanilan):
                    uyarilar.append(aciklama)
                montaj = montaj_adi(sayilar["bosluk"])
                seri = Seri(f"Tahmin · {montaj}", h.frekanslar, h.alfa_medyan, gecerli=gecerli,
                            bant_alt=h.alfa_p5, bant_ust=h.alfa_p95)
                tartim = recete_tartimi(recete, en=birimler.mm_den_m(sayilar["en"]),
                                        boy=birimler.mm_den_m(sayilar["boy"]),
                                        kayip_payi=birimler.yuzde_den_oran(sayilar["kayip"]))
                liste = tartim_listesi_sozluk(recete, tartim)
                liste["karisim_nemi_yuzde"] = round(
                    100 * (tartim.talastaki_su + tartim.cozeltideki_su)
                    / (tartim.toplam_kuru_kati * (1 + tartim.kayip_payi)), 1)
                sonuc = {
                    "hedef": h, "temkinli": h_temkinli, "hata_ayrimi": hata_ayrimi_metni(kullanilan),
                    "bantlar": hedef_kontrolu(h.frekanslar, h.alfa_medyan),
                    "gecti": h.ort_p5_p50_p95_toplam[1] >= sabitler.HEDEF_ALFA,
                    "kapsam_disi": kapsam_disi_mi(h.kapsam), "kapsam_etiketi": kapsam_etiketi(h.kapsam),
                    "resmi": resmi_montaj_mi(recete.hava_boslugu), "montaj": montaj,
                    "maliyet_hedefi": mg.hedef_tl_m2 if mg else None,
                    "grafik": sekil_svg(ses_yutma_grafigi([seri], "Ses yutma tahmini")),
                    "model": kullanilan, "phi": phi, "sigma": sigma, "parti_farki": parti_farki,
                    "liste": liste, "nem": sayilar["nem"], "tane": sayilar["tane"], "olcu": f"{sayilar['en']:g} × {sayilar['boy']:g} × {sayilar['kalinlik']:g} mm",
                }

        return render_template(
            "simulasyon.html", degerler=degerler, ana_alanlar=ANA_ALANLAR, parti_alanlari=PARTI_ALANLAR,
            gelismis_alanlar=GELISMIS_ALANLAR, baglayicilar=baglayicilari_yukle(), receteler=f["receteler"],
            yuklenen=f["yuklenen"], modeller=secenekler, model=model, model_uyarilari=model_uyarilari,
            sonuc=sonuc, hatalar=hatalar, uyarilar=uyarilar,
            foy_adresi=url_for("teknik_foy", **{k: v for k, v in degerler.items() if k not in ("model", "K")},
                               **({"recete": f["yuklenen"]} if f["yuklenen"] else {})),
            gelismis_acik=bool(degerler["K"].strip()) or bool(degerler["model"]) or any(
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
            recete_deposu.recete_kaydet(ad, ham, app.config["RECETE_DOSYASI"], yeni_mi=not var_mi)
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
            recete_deposu.recete_sil(ad, app.config["RECETE_DOSYASI"])
            flash(f"{ad} silindi.", "basari")
        except recete_deposu.ReceteDepoHatasi as e:
            flash(str(e), "hata")
        return redirect(url_for("simulasyon"))

    # ================= TEKNİK FÖY =================
    def teknik_foy_verisi():
        """Tek reçete için ürün bilgi sayfasının içeriği (HTML ve Markdown aynı veriden)."""
        f = form_oku(request.args)
        model, model_uyarilari = model_ve_uyarilar()
        veri = {"f": f, "model": model, "model_uyarilari": model_uyarilari, "montajlar": [],
                "bantlar": [int(b) for b in sabitler.DEGERLENDIRME_BANTLARI],
                "tarih": datetime.now().strftime("%d.%m.%Y"), "foy_notu": FOY_NOTU}
        veri["hata_payi"] = (hata_ayrimi_metni(model) if not model.kuramsal
                             else "Tahmin hata payı: bilinmiyor (model henüz literatür verisiyle ayarlanmadı).")
        if f["hatalar"]:
            return veri
        recete, mg = f["recete"], maliyet_girdileri()
        bantlar = np.array(sabitler.DEGERLENDIRME_BANTLARI, dtype=float)
        seriler = []
        try:
            for D in FOY_MONTAJLARI_MM:
                h = H.hedef_tahmini(panel(recete, hava_boslugu=birimler.mm_den_m(D)), model, n=N_DENEME,
                                    maliyet_girdileri=mg, frekanslar=bantlar)
                veri["montajlar"].append({"ad": montaj_adi(D), "D": D, "h": h, "resmi": resmi_montaj_mi(D / 1000),
                                          "kapsam": H.kapsam_metni(h.kapsam), "kapsam_disi": kapsam_disi_mi(h.kapsam)})
                seriler.append(Seri(montaj_adi(D), h.frekanslar, h.alfa_medyan))
        except (ValueError, KeyError) as e:
            f["hatalar"].append(f"Hesaplanamadı: {e}")
            return veri
        veri["grafik"] = sekil_svg(ses_yutma_grafigi(seriler, "Montaja göre beklenen ses yutma (medyan)"))
        m2 = recete_tartimi(recete, en=1.0, boy=1.0)
        veri["m2"] = {"kuru_talas": m2.kuru_talas, "kuru_baglayici": m2.kuru_baglayici,
                      "talas": m2.tartilacak_talas, "cozelti": m2.tartilacak_cozelti}
        veri["maliyet"] = veri["montajlar"][1]["h"].maliyet_p5_p50_p95       # maliyet montajdan bağımsız
        resmi = next((m for m in veri["montajlar"] if m["resmi"]), veri["montajlar"][0])
        veri["kapsam"] = {"metin": resmi["kapsam"], "montaj": resmi["ad"],
                          "aciklama": kapsam_aciklamasi(resmi["h"].kapsam, model)}
        return veri

    def foy_adresi_parametreleri():
        """Teknik föy her zaman model.json'daki modelle hesaplanır; elle model/K taşınmaz."""
        return {k: v for k, v in request.args.items() if k not in ("model", "K", "hesapla")}

    @app.get("/teknik-foy")
    def teknik_foy():
        veri = teknik_foy_verisi()
        return render_template("teknik_foy.html", **veri, md_adresi=url_for("teknik_foy_md", **foy_adresi_parametreleri())), \
            (400 if veri["f"]["hatalar"] else 200)

    @app.get("/teknik-foy.md")
    def teknik_foy_md():
        veri = teknik_foy_verisi()
        if veri["f"]["hatalar"]:
            return Response("; ".join(veri["f"]["hatalar"]), status=400, mimetype="text/plain; charset=utf-8")
        ad = veri["f"]["yuklenen"] or "panel"
        return Response(render_template("teknik_foy.md", **veri), mimetype="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename=teknik_foy_{ad}.md"})

    # ================= RAPOR =================
    @app.get("/rapor")
    def rapor():
        """Son literatür analizinin raporu (python -m talas_akustik.literatur ile aynı)."""
        cikti = Path(app.config["LITERATUR_CIKTI"])
        yol = cikti / "rapor.md"
        if not yol.exists():
            return render_template("rapor.html", rapor_html=None, senaryo_var=False, duyarlilik_var=False)
        metin = yol.read_text(encoding="utf-8")
        metin = re.sub(r"!\[(.*?)\]\((sinama_M\d\.png)\)",
                       lambda m: f"![{m.group(1)}]({url_for('literatur_dosya', ad=m.group(2))})", metin)
        rapor_html = md.markdown(metin, extensions=["tables"])
        # "Ne zaman güvenilir?" bağlantısının hedefi
        rapor_html = re.sub(r"<h2>(\d+\. Geçerlilik aralığı)</h2>", r'<h2 id="gecerlilik">\1</h2>', rapor_html, count=1)
        # "Model nasıl çalışıyor?" kutusu §3'ün başlığından hemen sonra, model tablosunun üstüne girer.
        bolum3 = re.search(r"<h2>3\. Kalibrasyon[^<]*</h2>\s*", rapor_html)
        bolme = bolum3.end() if bolum3 else 0
        # Ölçülen kip sonuçları raporda model tablosunda değil, seçilen model için "Tanı" alt bölümünde verilir.
        kip_notu = ("Bu raporda iki kipin hataları, seçilen model için aşağıdaki \"Tanı\" bölümünde yan yana verilmiştir."
                    if "Tanı: φ ve σ ölçülmüş" in metin else None)
        return render_template("rapor.html", rapor_html=rapor_html, rapor_once=rapor_html[:bolme],
                               rapor_sonra=rapor_html[bolme:], kip_notu=kip_notu,
                               senaryo_var=(cikti / "senaryolar.csv").exists(),
                               duyarlilik_var=(cikti / "senaryolar_duyarlilik.csv").exists())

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
