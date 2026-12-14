"""Ses yutma grafiği (Şekil 1: "Ses yutma grafiği: hedef karşılandı mı?").

Tek fonksiyon, birden çok seri: aynı grafikte
    - farklı reçeteler (R1, R2, RD),
    - aynı reçetenin farklı K'ları ya da montajları,
    - (adım 9) tahmin ile ölçüm
karşılaştırılabilir.

Okuma kolaylığı için kurallar:
    - x ekseni logaritmik, işaretler 1/3 oktav bantlarında.
    - Hedef bölgesi (500–2000 Hz, α ≥ 0,50) gri zemin ve kesikli çizgiyle.
    - Miki geçerlilik aralığı dışındaki tahmin noktaları İÇİ BOŞ işaretçi.
      (Renge değil şekle dayalı: siyah-beyaz baskıda da okunur.)
    - Her seri farklı renk + farklı işaretçi + eğri ucunda doğrudan etiket.
    - Renkler sabit sırayla atanır (seri 1 hep mavi); sıra kaydırılmaz.
"""

from dataclasses import dataclass

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter

from talas_akustik import sabitler
from talas_akustik.girdiler import birimler

# Doğrulanmış kategorik palet (renk körlüğü kontrolünden geçti), sabit sıra.
SERI_RENKLERI = ("#257de0", "#f47230", "#00b894", "#f2a600")
ISARETCILER = ("o", "s", "^", "D")
EN_FAZLA_SERI = len(SERI_RENKLERI)

# Nötr tonlar
YAZI_ANA = "#191919"
YAZI_IKINCIL = "#666666"
IZGARA = "#e7e7e7"
EKSEN = "#c2c2c2"
HEDEF_ZEMIN = "#f3f3f3"


@dataclass(frozen=True)
class Seri:
    ad: str
    frekanslar: np.ndarray
    alfa: np.ndarray
    gecerli: np.ndarray | None = None   # tahmin: Miki geçerliliği; ölçüm: None
    std: np.ndarray | None = None       # ölçüm: standart sapma (adım 9)
    olcum_mu: bool = False
    bant_alt: np.ndarray | None = None  # tahmin: belirsizlik bandı alt sınırı (%5)
    bant_ust: np.ndarray | None = None  # tahmin: belirsizlik bandı üst sınırı (%95)


def tahmin_serisi(tahmin, ad: str | None = None) -> Seri:
    """TahminSonucu → Seri. Ad verilmezse reçete, K ve montajdan üretilir."""
    if ad is None:
        montaj = ("rijit" if tahmin.hava_boslugu == 0
                  else f"{birimler.m_den_mm(tahmin.hava_boslugu):g} mm boşluk")
        ad = f"{tahmin.recete.ad} · K={tahmin.K:g} · {montaj}"
    return Seri(ad=ad, frekanslar=tahmin.frekanslar, alfa=tahmin.alfa, gecerli=tahmin.miki_gecerli)


def ses_yutma_grafigi(seriler: list[Seri], baslik: str = "Ses yutma eğrisi", dosya=None):
    """Grafiği çizer; dosya verilirse PNG/PDF olarak kaydeder. Figure döndürür."""
    if not seriler:
        raise ValueError("en az bir seri gerekli")
    if len(seriler) > EN_FAZLA_SERI:
        raise ValueError(
            f"En fazla {EN_FAZLA_SERI} seri çizilir; daha fazlası okunmaz. Grafikleri bölün."
        )

    fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
    fig.patch.set_facecolor("white")

    # --- Hedef bölgesi ---
    ax.axvspan(sabitler.HEDEF_BANT_ALT, sabitler.HEDEF_BANT_UST, color=HEDEF_ZEMIN, zorder=0)
    ax.axhline(sabitler.HEDEF_ALFA, color=YAZI_IKINCIL, linestyle="--", linewidth=1, zorder=1)
    # Etiket sol uçta: emme eğrileri düşük frekansta düşük olduğundan burada çakışma olmaz.
    ax.text(sabitler.DEGERLENDIRME_BANTLARI[0], sabitler.HEDEF_ALFA + 0.015,
            f"Hedef: {sabitler.HEDEF_BANT_ALT}–{sabitler.HEDEF_BANT_UST} Hz ort. α ≥ "
            f"{sabitler.HEDEF_ALFA:.2f}".replace(".", ","),
            color=YAZI_IKINCIL, fontsize=8, va="bottom")

    gecersiz_var = False
    uc_etiketleri = []          # (metin, x, y): döngüden sonra çakışmasız yerleştirilir
    for i, seri in enumerate(seriler):
        renk, isaret = SERI_RENKLERI[i], ISARETCILER[i]
        f, a = np.asarray(seri.frekanslar, float), np.asarray(seri.alfa, float)

        if seri.bant_alt is not None and seri.bant_ust is not None:
            ax.fill_between(f, seri.bant_alt, seri.bant_ust, color=renk, alpha=0.15, linewidth=0, zorder=2,
                            label="Üretim toleransı bandı (%5–95)")

        cizgi = "--" if seri.olcum_mu else "-"
        ax.plot(f, a, cizgi, color=renk, linewidth=1.75, zorder=3, label=seri.ad)

        if seri.std is not None:
            ax.errorbar(f, a, yerr=seri.std, fmt="none", ecolor=renk, elinewidth=1, capsize=2, zorder=3)

        gecerli = np.ones_like(f, bool) if seri.gecerli is None else np.asarray(seri.gecerli, bool)
        ax.plot(f[gecerli], a[gecerli], isaret, color=renk, markersize=6,
                markeredgecolor="white", markeredgewidth=1, zorder=4)
        if np.any(~gecerli):
            gecersiz_var = True
            ax.plot(f[~gecerli], a[~gecerli], isaret, markerfacecolor="white",
                    markeredgecolor=renk, markeredgewidth=1.5, markersize=6, zorder=4)

        uc_etiketleri.append((seri.ad.split(" · ")[0] if len(seriler) == 1 else _kisa_ad(seri.ad, seriler),
                              f[-1], a[-1]))

    # Doğrudan etiketler: eğri uçlarında, yazı nötr renkte, üst üste binmeyecek şekilde
    for metin, x, y in _etiket_yerlestir(uc_etiketleri, ara=0.045):
        ax.annotate(metin, xy=(x, y), xytext=(6, 0), textcoords="offset points",
                    color=YAZI_ANA, fontsize=8, va="center")

    # --- Eksenler ---
    ax.set_xscale("log")
    bantlar = sabitler.DEGERLENDIRME_BANTLARI
    ax.set_xticks(bantlar)
    ax.set_xticklabels([str(b) for b in bantlar])
    ax.minorticks_off()
    ax.set_xlim(bantlar[0] * 0.9, bantlar[-1] * 1.45)   # sağda etiket payı
    ax.set_ylim(0, 1.0)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.1f}".replace(".", ",")))   # 0,6
    ax.set_xlabel("Frekans (Hz, 1/3 oktav)", color=YAZI_IKINCIL)
    ax.set_ylabel("Dik gelişli ses yutma katsayısı α", color=YAZI_IKINCIL)
    ax.grid(True, axis="y", color=IZGARA, linewidth=0.75)
    ax.set_axisbelow(True)
    for kenar in ("top", "right"):
        ax.spines[kenar].set_visible(False)
    for kenar in ("left", "bottom"):
        ax.spines[kenar].set_color(EKSEN)
    ax.tick_params(colors=YAZI_IKINCIL, labelsize=8)

    ax.set_title(baslik, loc="left", color=YAZI_ANA, fontsize=11, pad=18)
    ax.text(0, 1.02, "Empedans tüpü koşulu (ISO 10534-2) · NRC değildir",
            transform=ax.transAxes, color=YAZI_IKINCIL, fontsize=8)

    # --- Gösterge ---
    tutamaclar, etiketler = ax.get_legend_handles_labels()
    if gecersiz_var:
        tutamaclar.append(plt.Line2D([], [], marker="o", linestyle="none", markerfacecolor="white",
                                     markeredgecolor=YAZI_IKINCIL, markersize=6))
        etiketler.append("İçi boş: Miki geçerlilik aralığı dışı")
    if len(seriler) > 1 or gecersiz_var or any(s.bant_alt is not None for s in seriler):
        ax.legend(tutamaclar, etiketler, loc="upper left", fontsize=8, frameon=False,
                  labelcolor=YAZI_ANA)

    fig.tight_layout()
    if dosya is not None:
        fig.savefig(dosya, bbox_inches="tight")
    return fig


def _binlik(x: float) -> str:
    """1024411 → '1.024.411' (Türkçe binlik ayırıcı)."""
    return f"{x:,.0f}".replace(",", ".")


def _etiket_yerlestir(etiketler, ara: float):
    """Uç etiketlerini dikeyde en az `ara` (α birimi) aralıkla dağıtır.

    Alttan yukarı sıralar; çakışan etiketi yukarı iter. Eğrinin kendisi
    yerinde kalır, yalnızca yazının yüksekliği değişir.
    """
    sirali = sorted(etiketler, key=lambda e: e[2])
    sonuc, onceki = [], -np.inf
    for metin, x, y in sirali:
        y_yeni = max(y, onceki + ara)
        sonuc.append((metin, x, y_yeni))
        onceki = y_yeni
    return sonuc


def _kisa_ad(ad: str, seriler: list[Seri]) -> str:
    """Doğrudan etiket için ayırt edici en kısa parça.

    Seri adları "R1 · K=180 · rijit" biçimindeyse, bütün serilerde aynı
    olan parçalar atılır; geriye ayırt edici kısım kalır.
    """
    parcalar = [s.ad.split(" · ") for s in seriler]
    if len({len(p) for p in parcalar}) != 1:
        return ad.split(" · ")[0]          # yapı farklıysa yalnızca ilk parça
    kendi = ad.split(" · ")
    farkli = [kendi[i] for i in range(len(kendi)) if len({p[i] for p in parcalar}) > 1]
    return " · ".join(farkli) if farkli else ad


# ---------- Adım 9: ölçüm, doğrulama ve kalibrasyon grafikleri ----------

def olcum_serisi(frekanslar, ortalama, std=None, ad: str = "Ölçüm") -> Seri:
    """Ölçüm ortalaması ± std → kesikli çizgili, hata çubuklu seri."""
    return Seri(ad=ad, frekanslar=np.asarray(frekanslar, float), alfa=np.asarray(ortalama, float),
                std=None if std is None else np.asarray(std, float), olcum_mu=True)


def dogrulama_grafigi(dogrulama, dosya=None):
    """Ölçüm + kör tahmin + ayarlı tahmin aynı grafikte (Geliştirme planı öncelik 6)."""
    seriler = [
        olcum_serisi(dogrulama.frekanslar, dogrulama.olcum, dogrulama.olcum_std,
                     ad=f"{dogrulama.recete_adi} ölçüm (ort. ± std)"),
        tahmin_serisi(dogrulama.kor_tahmin, ad=f"Kör tahmin (K={dogrulama.kor_tahmin.K:g}) · "
                                                 f"OMF {dogrulama.kor_hata.omf:.2f}".replace(".", ",")),
        tahmin_serisi(dogrulama.ayarli_tahmin, ad=f"Ayarlı tahmin (K={dogrulama.ayarli_tahmin.K:.0f}) · "
                                                    f"OMF {dogrulama.ayarli_hata.omf:.2f}".replace(".", ",")),
    ]
    return ses_yutma_grafigi(seriler, baslik=f"{dogrulama.recete_adi} doğrulama: tahmin ve ölçüm (Koşul 1)",
                             dosya=dosya)


def kalibrasyon_grafigi(kalibrasyon, dosya=None):
    """J(K) eğrisi: seçilen K ve diğer yerel minimumlar işaretli.

    Raporun kenar kontrolünü (minimum aralığın ucunda değil) ve
    defter 9.1'deki iki vadi durumunu görünür kılar.
    """
    from talas_akustik.kalibrasyon.k_ayari import yerel_minimumlar

    fig, ax = plt.subplots(figsize=(8, 4), dpi=150)
    ax.plot(kalibrasyon.tarama_K, kalibrasyon.tarama_J, color=SERI_RENKLERI[0], linewidth=1.75)
    ax.plot([kalibrasyon.K], [kalibrasyon.J], "o", color=SERI_RENKLERI[0], markersize=8,
            markeredgecolor="white", markeredgewidth=1.5, zorder=4)
    ax.annotate(f"Seçilen K = {_binlik(kalibrasyon.K)}", xy=(kalibrasyon.K, kalibrasyon.J),
                xytext=(8, 10), textcoords="offset points", color=YAZI_ANA, fontsize=8)
    for k, j in yerel_minimumlar(kalibrasyon.tarama_K, kalibrasyon.tarama_J)[1:]:
        ax.plot([k], [j], "o", markerfacecolor="white", markeredgecolor=SERI_RENKLERI[0],
                markeredgewidth=1.5, markersize=8, zorder=4)
        ax.annotate(f"diğer yerel minimum K ≈ {_binlik(float(f'{k:.3g}'))}", xy=(k, j), xytext=(-10, -4),
                    textcoords="offset points", color=YAZI_IKINCIL, fontsize=8, ha="right", va="top")
    ax.axvline(sabitler.K_BASLANGIC, color=YAZI_IKINCIL, linestyle="--", linewidth=1)
    ax.annotate(f"başlangıç K = {sabitler.K_BASLANGIC:g}", xy=(sabitler.K_BASLANGIC, 1), xycoords=("data", "axes fraction"),
                xytext=(4, -12), textcoords="offset points", color=YAZI_IKINCIL, fontsize=8)

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("K (Kozeny-Carman katsayısı)", color=YAZI_IKINCIL)
    ax.set_ylabel("J(K): ortalama kare hata", color=YAZI_IKINCIL)
    ax.grid(True, which="major", color=IZGARA, linewidth=0.75)
    ax.set_axisbelow(True)
    for kenar in ("top", "right"):
        ax.spines[kenar].set_visible(False)
    for kenar in ("left", "bottom"):
        ax.spines[kenar].set_color(EKSEN)
    ax.tick_params(colors=YAZI_IKINCIL, labelsize=8)
    adlar = ", ".join(kalibrasyon.recete_hatalari)
    ax.set_title(f"Kalibrasyon: K taraması ({adlar}, Koşul 1)", loc="left", color=YAZI_ANA, fontsize=11)
    fig.tight_layout()
    if dosya is not None:
        fig.savefig(dosya, bbox_inches="tight")
    return fig