"""Tahmin belirsizliği (Monte Carlo).

Neden?
    Tek bir α eğrisi "kesin" gibi görünür, ama üretimde kalınlık ±%5,
    yoğunluk ±%10 sapabilir (Rapor §4.1 kabul ölçütleri) ve talaş 1–2 mm
    elek fraksiyonundadır (Rapor §4.1); tek bir "d" yoktur. K da ölçümle
    ayarlanana kadar belirsizdir. Bu bölüm, girdilerdeki bu oynamaların
    α eğrisini ne kadar oynattığını gösterir.

Yöntem:
    Her girdi belirtilen aralıkta rastgele seçilir (yoğunluk ve kalınlık
    düzgün dağılımlı; tane boyutu ve K logaritmik düzgün), model n kez
    çalıştırılır. Her frekansta %5 ve %95 değerleri bir "senaryo bandı"
    verir; ayrıca 500–2000 Hz ortalama hedefinin kaç denemede tuttuğu
    oranlanır.

Bu bir istatistiksel güven aralığı DEĞİLDİR (araştırma notu §5):
aralıklar ölçülmüş dağılımlardan değil, proje toleranslarından gelir.
Sonuç sabit tohumla üretilir; aynı girdi her seferinde aynı bandı verir.
"""

from dataclasses import dataclass, replace

import numpy as np

from talas_akustik import sabitler
from talas_akustik.akustik.gozeneklilik import GozeneklilikHatasi
from talas_akustik.akustik.tahmin import tahmin_et

YOGUNLUK_TOLERANSI = 0.10      # ±%10 (Rapor §4.1)
KALINLIK_TOLERANSI = 0.05      # ±%5  (Rapor §4.1)
TANE_ARALIGI = (0.001, 0.002)  # 1–2 mm fraksiyon (Rapor §4.1)


@dataclass(frozen=True)
class BelirsizlikSonucu:
    frekanslar: np.ndarray
    alt: np.ndarray            # %5
    medyan: np.ndarray
    ust: np.ndarray            # %95
    hedef_olasiligi: float     # 500–2000 Hz ortalama α ≥ hedef olan denemelerin oranı
    bant_ortalamasi_aralik: tuple   # (%5, %95) 500–2000 Hz ortalama α
    n: int
    girdi_araliklari: dict

    def ozet(self) -> str:
        a, b = self.bant_ortalamasi_aralik
        return (f"Üretim toleransları ve tane boyutu dağılımıyla 500–2000 Hz ortalama α "
                f"%90 senaryo aralığı {a:.2f}–{b:.2f}; hedefi tutma oranı %{100 * self.hedef_olasiligi:.0f} "
                f"({self.n} deneme)").replace(".", ",")


def belirsizlik_analizi(recete, K: float = sabitler.K_BASLANGIC, K_araligi: tuple | None = None,
                        n: int = 300, tohum: int = 2026, model: str = "miki",
                        frekanslar=sabitler.DEGERLENDIRME_BANTLARI,
                        yogunluk_tol: float = YOGUNLUK_TOLERANSI,
                        kalinlik_tol: float = KALINLIK_TOLERANSI,
                        tane_araligi: tuple = TANE_ARALIGI,
                        hava_boslugu: float | None = None) -> BelirsizlikSonucu:
    """K_araligi verilirse K da (log-düzgün) oynatılır; verilmezse K sabit."""
    if n < 20:
        raise ValueError("en az 20 deneme gerekli")
    rng = np.random.default_rng(tohum)
    f = np.asarray(frekanslar, dtype=float)

    rho = recete.hedef_yogunluk * rng.uniform(1 - yogunluk_tol, 1 + yogunluk_tol, n)
    t = recete.kalinlik * rng.uniform(1 - kalinlik_tol, 1 + kalinlik_tol, n)
    d = np.exp(rng.uniform(np.log(tane_araligi[0]), np.log(tane_araligi[1]), n))
    Ks = (np.exp(rng.uniform(np.log(K_araligi[0]), np.log(K_araligi[1]), n))
          if K_araligi else np.full(n, float(K)))

    egriler = []
    for i in range(n):
        r = replace(recete, tane_boyutu=float(d[i]))
        try:
            egriler.append(tahmin_et(r, K=float(Ks[i]), frekanslar=f, olculen_yogunluk=float(rho[i]),
                                     olculen_kalinlik=float(t[i]), hava_boslugu=hava_boslugu,
                                     model=model).alfa)
        except GozeneklilikHatasi:
            continue           # fiziksel olarak imkânsız örnek (çok yüksek yoğunluk) atlanır
    A = np.array(egriler)
    if len(A) < n // 2:
        raise ValueError("denemelerin çoğu fiziksel olarak geçersiz; yoğunluğu kontrol edin")

    bant = (f >= sabitler.HEDEF_BANT_ALT) & (f <= sabitler.HEDEF_BANT_UST)
    ort = A[:, bant].mean(axis=1) if np.any(bant) else np.full(len(A), np.nan)
    return BelirsizlikSonucu(
        frekanslar=f,
        alt=np.percentile(A, 5, axis=0), medyan=np.median(A, axis=0), ust=np.percentile(A, 95, axis=0),
        hedef_olasiligi=float(np.mean(ort >= sabitler.HEDEF_ALFA)),
        bant_ortalamasi_aralik=(float(np.percentile(ort, 5)), float(np.percentile(ort, 95))),
        n=len(A),
        girdi_araliklari={"yogunluk": (rho.min(), rho.max()), "kalinlik": (t.min(), t.max()),
                          "tane_boyutu": tane_araligi, "K": (Ks.min(), Ks.max())},
    )
