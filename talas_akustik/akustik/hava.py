"""Havanın sıcaklığa bağlı özellikleri.

Neden gerekli?
    Ses hızı c₀, hava yoğunluğu ρ₀ ve viskozite η sıcaklıkla değişir.
    Empedans tüpü ölçümünde sıcaklık zaten kaydediliyor (Rapor §4.4,
    numuneler.csv → sicaklik_c). Tahmin aynı sıcaklıkta yapılırsa,
    ölçüm ile model arasındaki farkın bir kısmı ortadan kalkar.
    Örnek: 20 °C → 26 °C arasında c₀ ≈ %1, ρ₀ ≈ %2 değişir.

Formüller (kuru hava, 1 atm):
    ρ₀ = P₀ / (R·T)                      ideal gaz,  R = 287,05 J/(kg·K)
    c₀ = √(γ·R·T)                        γ = 1,4
    η  = 1,458e-6 · T^1,5 / (T + 110,4)  Sutherland bağıntısı

sicaklik_c = None verilirse sabitler.py'deki 20 °C değerleri aynen
kullanılır; böylece eski sonuçlar birebir korunur.
"""

import math
from dataclasses import dataclass

from talas_akustik import sabitler

ATMOSFER_BASINCI = 101325.0     # P₀ [Pa]
HAVA_GAZ_SABITI = 287.05        # R  [J/(kg·K)]
OZGUL_ISI_ORANI = 1.4           # γ
PRANDTL_SAYISI = 0.71           # Pr (JCA ısıl kayıplar için)


@dataclass(frozen=True)
class Hava:
    sicaklik_c: float | None
    yogunluk: float      # ρ₀ [kg/m³]
    ses_hizi: float      # c₀ [m/s]
    viskozite: float     # η  [Pa·s]

    @property
    def empedans(self) -> float:
        """Z₀ = ρ₀·c₀ [Pa·s/m]"""
        return self.yogunluk * self.ses_hizi


VARSAYILAN_HAVA = Hava(None, sabitler.HAVA_YOGUNLUGU, sabitler.SES_HIZI, sabitler.HAVA_VISKOZITESI)


def hava_ozellikleri(sicaklik_c: float | None = None) -> Hava:
    if sicaklik_c is None:
        return VARSAYILAN_HAVA
    if not -30.0 <= sicaklik_c <= 60.0:
        raise ValueError(f"sıcaklık {sicaklik_c} °C makul aralıkta değil (−30…60 °C)")
    T = sicaklik_c + 273.15
    return Hava(
        sicaklik_c=float(sicaklik_c),
        yogunluk=ATMOSFER_BASINCI / (HAVA_GAZ_SABITI * T),
        ses_hizi=math.sqrt(OZGUL_ISI_ORANI * HAVA_GAZ_SABITI * T),
        viskozite=1.458e-6 * T ** 1.5 / (T + 110.4),
    )
