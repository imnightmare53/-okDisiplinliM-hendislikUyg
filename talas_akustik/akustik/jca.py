"""Johnson-Champoux-Allard (JCA) modeli — Miki'ye alternatif.

Neden ikinci bir model?
    Miki (1990) yüksek gözenekli (φ ≈ 1) LİFLİ malzemeler için ölçümden
    türetilmiş bir formüldür ve yalnızca 0,01 ≤ f/σ ≤ 1 aralığında
    güvenilirdir. Preslenmiş talaş ise TANECİKLİ bir yapıdır ve φ belirgin
    biçimde 1'den küçüktür. Literatürde odun yongası ve lif–granül
    kompozitlerinde JCA'nın ölçümle daha iyi uyuştuğu bildirilmiştir
    (Lashgari vd., 2024; Samaei vd., 2021 — Rapor §1).

    JCA fizik tabanlıdır: gözeneklerdeki havanın sürtünmesini (viskoz)
    ve ısı alışverişini (ısıl) ayrı ayrı hesaplar; frekans aralığı sınırı
    yoktur.

Girdiler:
    φ   : açık gözeneklilik
    σ   : hava akış direnci [Pa·s/m²]
    α∞  : tortuosite (gözenek yolunun dolambaçlılığı, ≥ 1)
    Λ   : viskoz karakteristik uzunluk [m]
    Λ'  : ısıl karakteristik uzunluk [m]

α∞, Λ ve Λ' bu projede ÖLÇÜLMÜYOR. Bu yüzden tanecikli yığınlar için
yaygın kapanış bağıntılarıyla φ ve σ'dan tahmin edilir (varsayım,
docs/varsayimlar.md §4):
    α∞ = 1 + (1 − φ) / (2φ)               Berryman (1980), küresel taneler
    Λ  = √(8·η·α∞ / (σ·φ))                Johnson vd. (1987), s = 1
    Λ' = 2·Λ                              Allard & Atalla (2009) tipik oran
Böylece JCA da Miki gibi yalnızca φ ve σ ile çalışır; K kalibrasyonu
aynen kullanılabilir.

Zaman kuralı e^{+jωt}; Im(kc) < 0 (miki.py ile aynı).
"""

import numpy as np

from talas_akustik.akustik.hava import (ATMOSFER_BASINCI, OZGUL_ISI_ORANI, PRANDTL_SAYISI,
                                        VARSAYILAN_HAVA, Hava)


def kapanis_parametreleri(gozeneklilik: float, sigma: float,
                          hava: Hava = VARSAYILAN_HAVA) -> tuple[float, float, float]:
    """(α∞, Λ, Λ') — tanecikli yığın kabulüyle."""
    if not 0.0 < gozeneklilik < 1.0:
        raise ValueError("gözeneklilik 0 ile 1 arasında olmalı")
    if sigma <= 0:
        raise ValueError("σ pozitif olmalı")
    tort = 1.0 + (1.0 - gozeneklilik) / (2.0 * gozeneklilik)
    lam = np.sqrt(8.0 * hava.viskozite * tort / (sigma * gozeneklilik))
    return tort, float(lam), float(2.0 * lam)


def jca_karakteristik(frekans, gozeneklilik: float, sigma: float,
                      tortuosite: float | None = None,
                      viskoz_uzunluk: float | None = None,
                      isil_uzunluk: float | None = None,
                      hava: Hava = VARSAYILAN_HAVA) -> tuple[np.ndarray, np.ndarray]:
    """JCA eşdeğer akışkanı: (Zc [Pa·s/m], kc [1/m]), karmaşık diziler.

    Zc ve kc gözenekliliği içerir; bu yüzden miki.py/montaj.py'deki
    yüzey empedansı formülleri doğrudan kullanılabilir.
    """
    f = np.asarray(frekans, dtype=float)
    if np.any(f <= 0):
        raise ValueError("frekanslar pozitif olmalı")
    t0, l0, lp0 = kapanis_parametreleri(gozeneklilik, sigma, hava)
    a_inf = t0 if tortuosite is None else tortuosite
    lam = l0 if viskoz_uzunluk is None else viskoz_uzunluk
    lamp = lp0 if isil_uzunluk is None else isil_uzunluk

    w = 2 * np.pi * f
    rho0, eta, phi = hava.yogunluk, hava.viskozite, gozeneklilik
    g, pr = OZGUL_ISI_ORANI, PRANDTL_SAYISI

    # Dinamik yoğunluk (viskoz kayıplar)
    G = np.sqrt(1 + 4j * a_inf ** 2 * eta * rho0 * w / (sigma ** 2 * lam ** 2 * phi ** 2))
    rho_eq = (a_inf * rho0 / phi) * (1 + sigma * phi * G / (1j * w * rho0 * a_inf))

    # Dinamik sıkışabilirlik modülü (ısıl kayıplar)
    Gp = np.sqrt(1 + 1j * rho0 * w * pr * lamp ** 2 / (16 * eta))
    K_eq = (g * ATMOSFER_BASINCI / phi) / (g - (g - 1) / (1 + 8 * eta * Gp / (1j * lamp ** 2 * pr * w * rho0)))

    Zc = np.sqrt(rho_eq * K_eq)
    kc = w * np.sqrt(rho_eq / K_eq)
    # Dal seçimi: ileri giden ve sönümlenen dalga (Re k > 0, Im k < 0)
    kc = np.where(kc.real < 0, -kc, kc)
    Zc = np.where(Zc.real < 0, -Zc, Zc)
    return Zc, kc
