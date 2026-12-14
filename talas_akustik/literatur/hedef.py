"""Hedef panel tahmini: iki katmanlı Monte Carlo + maliyet (iş akışı Aşama 8–10).

Katman 1 — parametre belirsizliği (fiziksel tutarlı):
    (K, ρ_p) LOSO çiftlerinden BİRLİKTE çekilir (birbirine bağlıdırlar).
    Yoğunluk ±%10, kalınlık ±%5 (proje toleransları), tane boyutu 1–2 mm log-düzgün.
    Gözeneklilik rastgele çekilmez; her denemede yoğunluk ve ρ_p'den HESAPLANIR.
    Aynı yoğunluk/kalınlık çekilişi maliyet hesabına da girer.

Katman 2 — model belirsizliği:
    Seçilen modelin sınama numunelerindeki 500–2000 Hz ortalama hatası (tahmin − ölçüm)
    örneklenir ve tahminden çıkarılır. Öncelik dış sınamadadır (aktarım hatası);
    yoksa iç sınama kullanılır ve bu durum raporda belirtilir.

Hata türleri AYRI raporlanır:
    iç sınama hatası | aktarım (dış sınama) hatası | parametre belirsizliği | toplam aralık

Ortalama α tanımı (maliyet raporu §5.1 ve sabitler.py): 500, 630, 800, 1000, 1250,
1600, 2000 Hz'deki değerlerin eşit ağırlıklı aritmetik ortalaması.
"""

import itertools
from dataclasses import dataclass

import numpy as np

from talas_akustik import sabitler
from talas_akustik.literatur import maliyet as ML
from talas_akustik.literatur import modeller as M

HEDEF_FREKANSLAR = np.array([500, 630, 800, 1000, 1250, 1600, 2000], dtype=float)

SENARYO_IZGARASI = {
    "yogunluk": (240.0, 320.0, 400.0),
    "kalinlik": (0.020, 0.030),
    "tane_boyutu": (0.0010, 0.0015, 0.0020),
    "hava_boslugu": (0.0, 0.030),             # montaj koşulu (panel özelliği değil)
    "baglayici_orani": (0.20, 0.25, 0.30),    # üretim seçeneği: akustik etkisi modelde zayıf
}


def _bant_hatalari(secim, model_kodu):
    """(hata dizisi, kaynak rolü). Hata = 500–2000 Hz ort. (tahmin − ölçüm)."""
    ms = secim.sonuclar[model_kodu]
    for roller, ad in ((("dis_sinama",), "dış sınama (aktarım)"), (("ic_sinama_1", "ic_sinama_2"), "iç sınama")):
        hatalar = []
        for h in ms.hatalar:
            if h.rol in roller and np.isfinite(h.mae):
                s = (h.frekanslar >= 500) & (h.frekanslar <= 2000)
                if np.any(s):
                    hatalar.append(float(np.mean(h.tahmin[s] - h.olcum[s])))
        if hatalar:
            return np.array(hatalar), ad
    return np.array([0.0]), "yok (model hatası eklenmedi)"


@dataclass(frozen=True)
class HedefSonucu:
    girdi: M.PanelGirdisi
    model: str
    alfa_medyan: np.ndarray
    alfa_p5: np.ndarray
    alfa_p95: np.ndarray
    ort_p5_p50_p95_parametre: tuple      # yalnızca katman 1
    ort_p5_p50_p95_toplam: tuple         # katman 1 + 2
    p_akustik: float                     # P(ᾱ ≥ 0,50), toplam belirsizlikle
    maliyet_p5_p50_p95: tuple | None
    p_maliyet: float | None              # P(C ≤ hedef)
    p_birlikte: float | None             # P(ᾱ ≥ 0,50 ve C ≤ hedef)
    indeks: float | None                 # 0,01 α başına medyan maliyet
    model_hatasi_kaynagi: str
    n: int


def hedef_tahmini(girdi: M.PanelGirdisi, secim, model_kodu: str | None = None, n: int = 400,
                  tohum: int = 2026, maliyet_girdileri: ML.MaliyetGirdileri | None = None,
                  yogunluk_tol=0.10, kalinlik_tol=0.05, tane_araligi=(0.001, 0.002)) -> HedefSonucu:
    kod = model_kodu or secim.secilen
    if kod is None or kod == "M0":
        raise ValueError("hedef tahmini için seçilmiş fiziksel bir model gerekli")
    ms = secim.sonuclar[kod]
    kal = ms.kalibrasyon
    rng = np.random.default_rng(tohum)

    ciftler = ms.loso or [kal.params]
    secilen_cift = [ciftler[i] for i in rng.integers(0, len(ciftler), n)]
    rho = girdi.yogunluk * rng.uniform(1 - yogunluk_tol, 1 + yogunluk_tol, n)
    t = girdi.kalinlik * rng.uniform(1 - kalinlik_tol, 1 + kalinlik_tol, n)
    d = np.exp(rng.uniform(np.log(tane_araligi[0]), np.log(tane_araligi[1]), n)) * (girdi.tane_boyutu / 0.0015)

    egriler, gecerli = [], []
    for i in range(n):
        g = M.PanelGirdisi(float(rho[i]), float(t[i]), float(d[i]), girdi.hava_boslugu,
                           girdi.baglayici, girdi.baglayici_orani)
        params = {k: v for k, v in secilen_cift[i].items() if k in ("K", "rho_p")}
        a = M.tahmin(g, kod, params, HEDEF_FREKANSLAR, kal.iliskiler)
        if np.all(np.isfinite(a)):
            egriler.append(a)
            gecerli.append(i)
    if len(egriler) < n // 2:
        raise ValueError(f"{girdi}: denemelerin çoğu fiziksel olarak geçersiz (φ ≈ 0); yoğunluk çok yüksek olabilir")
    A = np.array(egriler)
    gecerli = np.array(gecerli)
    ort_param = A.mean(axis=1)

    hata, kaynak = _bant_hatalari(secim, kod)
    ort_toplam = np.clip(ort_param - hata[rng.integers(0, len(hata), len(ort_param))], 0, 1)
    p_ak = float(np.mean(ort_toplam >= sabitler.HEDEF_ALFA))

    c_q = p_m = p_b = indeks = None
    if maliyet_girdileri is not None:
        C = ML.maliyet_ornekle(maliyet_girdileri, girdi.baglayici, rho[gecerli], t[gecerli],
                               girdi.baglayici_orani, rng)
        c_q = tuple(float(x) for x in np.percentile(C, [5, 50, 95]))
        p_m = float(np.mean(C <= maliyet_girdileri.hedef_tl_m2))
        p_b = float(np.mean((ort_toplam >= sabitler.HEDEF_ALFA) & (C <= maliyet_girdileri.hedef_tl_m2)))
        med_a = float(np.median(ort_toplam))
        indeks = 0.01 * c_q[1] / med_a if med_a > 0 else None

    q = lambda x: tuple(float(v) for v in np.percentile(x, [5, 50, 95]))  # noqa: E731
    return HedefSonucu(girdi, kod, np.median(A, axis=0), np.percentile(A, 5, axis=0), np.percentile(A, 95, axis=0),
                       q(ort_param), q(ort_toplam), p_ak, c_q, p_m, p_b, indeks, kaynak, len(A))


def senaryolar(secim, model_kodu=None, baglayici="sitrik_asit", n=300, maliyet_girdileri=None,
               izgara=SENARYO_IZGARASI) -> list[HedefSonucu]:
    sonuc = []
    for rho, t, dd, D, b in itertools.product(*izgara.values()):
        try:
            sonuc.append(hedef_tahmini(M.PanelGirdisi(rho, t, dd, D, baglayici, b), secim, model_kodu, n,
                                       maliyet_girdileri=maliyet_girdileri))
        except ValueError:
            continue
    return sonuc


def sirala(sonuclar: list[HedefSonucu], kabul_orani: float = 0.90) -> list[HedefSonucu]:
    """Maliyet raporu §5.1, belirsizlikle: önce birlikte sağlama olasılığı, sonra indeks."""
    def anahtar(s):
        return (-(s.p_birlikte if s.p_birlikte is not None else s.p_akustik),
                s.indeks if s.indeks is not None else float("inf"))
    return sorted(sonuclar, key=anahtar)
