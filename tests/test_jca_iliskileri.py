"""M4 JCA ilişkileri: seri başına bir değer, seriler geometrik ortalamayla birleştirilir.

Sayılar sentetiktir. Değerler eski yöntemle (numune değerlerinin medyanı) farklı sonuç
verecek şekilde seçildi; bu testler eski kodda başarısız olur.
"""

import math
from types import SimpleNamespace

import pytest

from talas_akustik.literatur import modeller as M
from talas_akustik.literatur.katalog import Parametre

PHI, SIGMA = 0.7, 6000.0


def numune(seri, c_t, s, r, kaynak="Deneme", numune_id=None):
    """İstenen c_t, s, r katsayılarını verecek α∞, Λ, Λ' değerleriyle bir numune."""
    a = 1 + c_t * (1 - PHI) / (2 * PHI)
    lam = s * math.sqrt(8 * M.ETA * a / (SIGMA * PHI))
    p = lambda x: Parametre(x, "uydurulan")  # noqa: E731
    return SimpleNamespace(
        numune_id=numune_id or f"{seri}-{c_t}-{s}", kaynak=kaynak, seri=seri,
        gozeneklilik=Parametre(PHI, "olculen"), sigma=Parametre(SIGMA, "olculen"),
        tortuosite=p(a), viskoz_uzunluk=p(lam), isil_uzunluk=p(r * lam))


def geo(*x):
    return math.exp(sum(math.log(v) for v in x) / len(x))


UC_SERI = [numune("A", 1.0, 0.1, 1.0), numune("B", 2.0, 0.2, 2.0), numune("C", 8.0, 0.8, 8.0)]


def test_seri_degerlerinin_geometrik_ortalamasi():
    il = M.jca_iliskilerini_cikar(UC_SERI)
    assert il.c_t == pytest.approx(geo(1, 2, 8))     # 2,52 (medyan 2 olurdu)
    assert il.s == pytest.approx(geo(0.1, 0.2, 0.8))  # 0,252 (medyan 0,2 olurdu)
    assert il.r == pytest.approx(geo(1, 2, 8))


def test_ayni_serinin_kopyalari_katsayilari_degistirmez():
    once = M.jca_iliskilerini_cikar(UC_SERI)
    # A serisinin iki kopyası daha (ör. hava boşluklu satırlar): aynı α∞, Λ, Λ'.
    kopyali = UC_SERI + [numune("A", 1.0, 0.1, 1.0, numune_id="A-H10"), numune("A", 1.0, 0.1, 1.0, numune_id="A-H30")]
    sonra = M.jca_iliskilerini_cikar(kopyali)
    assert (sonra.c_t, sonra.s, sonra.r) == pytest.approx((once.c_t, once.s, once.r))


def test_seri_icinde_farkli_degerler_once_kendi_icinde_birlestirilir():
    # B serisinde iki farklı numune: seri değeri geo(0,1; 0,4) = 0,2 → sonuç UC_SERI ile aynı.
    numuneler = [UC_SERI[0], numune("B", 1.0, 0.1, 1.0), numune("B", 4.0, 0.4, 4.0), UC_SERI[2]]
    il = M.jca_iliskilerini_cikar(numuneler)
    assert il.s == pytest.approx(geo(0.1, 0.2, 0.8))
    assert il.c_t == pytest.approx(geo(1, 2, 8))


def test_farkli_kaynaktaki_ayni_seri_adi_ayri_seridir():
    numuneler = [numune("X", 1.0, 0.1, 1.0, kaynak="K1"), numune("X", 8.0, 0.8, 8.0, kaynak="K2")]
    assert M.jca_iliskilerini_cikar(numuneler).s == pytest.approx(geo(0.1, 0.8))


def test_en_az_iki_seri_gerekir_tek_serinin_kopyalari_esigi_gecmez():
    tek = [numune("A", 1.0, 0.1, 1.0, numune_id=f"A-{i}") for i in range(4)]   # 4 numune, 1 seri
    assert M.jca_iliskilerini_cikar(tek) is None
    assert M.jca_iliskilerini_cikar(tek + [numune("B", 2.0, 0.2, 2.0)]) is not None   # 2 seri
