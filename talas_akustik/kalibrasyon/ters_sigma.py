"""Ölçümden etkin σ bulma (ters yöntem) ve Kozeny-Carman eğilim kontrolü.

Soru: Kozeny-Carman, yoğunluk değişince σ'nın NE KADAR değiştiğini doğru
tahmin ediyor mu?

Neden önemli?
    K tek bir çarpandır; σ'nın seviyesini ayarlar ama yoğunluğa bağlı
    eğilimini değiştiremez. R1 ve R2 aynı yoğunlukta olduğu için (Rapor §4.3)
    kalibrasyon bu eğilimi hiç görmez. RD'nin yoğunluğu farklıdır; RD'de
    tahmin bozuluyorsa sebebi büyük olasılıkla bu eğilimdir.

Yöntem (Pelegrinis vd., 2016 yaklaşımı — araştırma notu, Örnek B):
    1. Her reçetenin Koşul 1 ölçümüne, yalnızca σ serbest bırakılarak model
       eğrisi uydurulur → "etkin σ". (Kalınlık, yoğunluk ölçülen değerdir.)
    2. Aynı reçeteler için ayarlı K ile Kozeny-Carman σ'sı hesaplanır.
    3. Oranlar karşılaştırılır: σ_etkin(RD)/σ_etkin(R1) ile σ_KC(RD)/σ_KC(R1).
       Bu iki oran yakınsa (ör. faktör 1,5 içinde) KC'nin yoğunluk eğilimi
       veriyle uyumludur.

Uyarı: α(σ) tek yönlü değildir; çok düşük ve çok yüksek σ benzer α verebilir.
Bu yüzden önce geniş log taraması yapılır ve birden çok vadi varsa bildirilir.
"""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize_scalar

from talas_akustik.akustik.tahmin import tahmin_et

SIGMA_ALT = 1e2
SIGMA_UST = 1e6
TARAMA_NOKTA = 241


@dataclass(frozen=True)
class EtkinSigma:
    recete_adi: str
    model: str
    sigma: float                 # en iyi uyan σ [Pa·s/m²]
    omf: float                   # bu σ ile ortalama mutlak fark
    kenarda: bool
    diger_vadiler: tuple         # ((σ, omf), ...) ikincil yerel minimumlar

    def ozet(self) -> str:
        def bin_(x):
            return f"{x:,.0f}".replace(",", ".")
        s = (f"{self.recete_adi}: etkin σ ≈ {bin_(self.sigma)} Pa·s/m² "
             f"(OMF {self.omf:.3f}, {self.model})".replace("0.", "0,"))
        if self.kenarda:
            s += " [UYARI: arama aralığının ucunda]"
        if self.diger_vadiler:
            s += " [UYARI: başka çözüm de olası: " + ", ".join(f"σ≈{bin_(x)}" for x, _ in self.diger_vadiler) + "]"
        return s


def etkin_sigma_bul(veri, model: str = "miki") -> EtkinSigma:
    """veri: KalibrasyonVerisi (Koşul 1, ölçülen yoğunluk/kalınlık/sıcaklık)."""

    def hata(log_s: float) -> float:
        a = tahmin_et(veri.recete, frekanslar=veri.frekanslar, olculen_yogunluk=veri.olculen_yogunluk,
                      olculen_kalinlik=veri.olculen_kalinlik, hava_boslugu=0.0, model=model,
                      sicaklik_c=veri.sicaklik_c, olculen_sigma=10 ** log_s).alfa
        return float(np.mean((a - veri.olcum) ** 2))

    xs = np.linspace(np.log10(SIGMA_ALT), np.log10(SIGMA_UST), TARAMA_NOKTA)
    J = np.array([hata(x) for x in xs])
    i = int(np.argmin(J))
    ince = minimize_scalar(hata, bounds=(xs[max(i - 1, 0)], xs[min(i + 1, len(xs) - 1)]),
                           method="bounded", options={"xatol": 1e-4})
    x_en_iyi = ince.x if ince.fun <= J[i] else xs[i]
    sigma = 10 ** x_en_iyi

    a = tahmin_et(veri.recete, frekanslar=veri.frekanslar, olculen_yogunluk=veri.olculen_yogunluk,
                  olculen_kalinlik=veri.olculen_kalinlik, hava_boslugu=0.0, model=model,
                  sicaklik_c=veri.sicaklik_c, olculen_sigma=sigma).alfa
    omf = float(np.mean(np.abs(a - veri.olcum)))

    yerel = [k for k in range(1, len(J) - 1) if J[k] < J[k - 1] and J[k] < J[k + 1] and k != i
             and abs(k - i) > 2 and J[k] < 4 * J[i] + 1e-4]
    diger = tuple((float(10 ** xs[k]), float(J[k])) for k in yerel)
    return EtkinSigma(veri.recete.ad, model, float(sigma), omf,
                      kenarda=i <= 1 or i >= len(xs) - 2, diger_vadiler=diger)


@dataclass(frozen=True)
class EgilimKontrolu:
    referans: str
    hedef: str
    oran_olcum: float       # σ_etkin(hedef) / σ_etkin(referans)
    oran_kc: float          # σ_KC(hedef) / σ_KC(referans)
    tolerans: float

    @property
    def uyumlu(self) -> bool:
        r = self.oran_olcum / self.oran_kc
        return 1 / self.tolerans <= r <= self.tolerans

    def ozet(self) -> str:
        durum = "UYUMLU" if self.uyumlu else "UYUMSUZ"
        s = (f"Yoğunluk eğilimi ({self.hedef}/{self.referans}): ölçümden σ oranı {self.oran_olcum:.2f}, "
             f"Kozeny-Carman oranı {self.oran_kc:.2f}".replace(".", ",") + f" → {durum}")
        if not self.uyumlu:
            s += (". Gözeneklilik modeli (toplam φ, ρ_t = 1500 kg/m³) yoğunluk etkisini doğru "
                  "temsil etmiyor olabilir; açık gözenekliliği ölçmek veya σ'yı doğrudan ölçmek önerilir.")
        return s


def egilim_kontrolu(ref_veri, hedef_veri, K: float, model: str = "miki",
                    tolerans: float = 1.5) -> tuple[EgilimKontrolu, EtkinSigma, EtkinSigma]:
    """İki farklı yoğunluktaki reçetenin etkin σ oranını KC oranıyla karşılaştırır."""
    e_ref, e_hed = etkin_sigma_bul(ref_veri, model), etkin_sigma_bul(hedef_veri, model)

    def kc(v):
        return tahmin_et(v.recete, K=K, frekanslar=v.frekanslar, olculen_yogunluk=v.olculen_yogunluk,
                         olculen_kalinlik=v.olculen_kalinlik, hava_boslugu=0.0, model=model,
                         sicaklik_c=v.sicaklik_c).sigma

    ek = EgilimKontrolu(ref_veri.recete.ad, hedef_veri.recete.ad,
                        e_hed.sigma / e_ref.sigma, kc(hedef_veri) / kc(ref_veri), tolerans)
    return ek, e_ref, e_hed
