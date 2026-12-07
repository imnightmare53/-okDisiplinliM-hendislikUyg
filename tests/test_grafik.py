"""Grafik testleri: çiziliyor mu, kurallar uygulanıyor mu?

Görsel kalite (etiket çakışması vb.) testle değil, gözle kontrol edilir.
"""

import matplotlib.pyplot as plt
import numpy as np
import pytest

from talas_akustik.akustik.tahmin import tahmin_et
from talas_akustik.ciktilar.grafik import (
    EN_FAZLA_SERI,
    SERI_RENKLERI,
    Seri,
    _kisa_ad,
    ses_yutma_grafigi,
    tahmin_serisi,
)
from talas_akustik.girdiler import recete_olustur


@pytest.fixture
def r1():
    recete, _ = recete_olustur("R1", "sitrik_asit", 20, 400, 20, 1.5, 4, 50)
    return recete


def test_png_dosyasi_uretilir(r1, tmp_path):
    dosya = tmp_path / "r1.png"
    fig = ses_yutma_grafigi([tahmin_serisi(tahmin_et(r1))], dosya=dosya)
    assert dosya.exists() and dosya.stat().st_size > 10_000
    plt.close(fig)


def test_seri_adi_otomatik(r1):
    assert tahmin_serisi(tahmin_et(r1)).ad == "R1 · K=180 · rijit"
    assert tahmin_serisi(tahmin_et(r1, K=5000, hava_boslugu=0.03)).ad == "R1 · K=5000 · 30 mm boşluk"


def test_renkler_sabit_sirada(r1):
    seriler = [tahmin_serisi(tahmin_et(r1, K=k)) for k in (180, 1800, 5000)]
    fig = ses_yutma_grafigi(seriler)
    cizgiler = [c for c in fig.axes[0].get_lines() if c.get_linestyle() == "-"]
    assert [c.get_color() for c in cizgiler] == list(SERI_RENKLERI[:3])
    plt.close(fig)


def test_gecersiz_noktalar_ici_bos(r1):
    # K = 180: bütün noktalar Miki aralığı dışında → içi beyaz işaretçiler + gösterge notu
    fig = ses_yutma_grafigi([tahmin_serisi(tahmin_et(r1))])
    ax = fig.axes[0]
    ici_bos = [c for c in ax.get_lines() if c.get_markerfacecolor() == "white"]
    assert len(ici_bos) == 1 and len(ici_bos[0].get_xdata()) == 10
    assert any("geçerlilik" in t.get_text() for t in ax.get_legend().get_texts())
    plt.close(fig)


def test_fazla_seri_reddedilir(r1):
    seri = tahmin_serisi(tahmin_et(r1))
    with pytest.raises(ValueError):
        ses_yutma_grafigi([seri] * (EN_FAZLA_SERI + 1))


def test_bos_liste_reddedilir():
    with pytest.raises(ValueError):
        ses_yutma_grafigi([])


def test_olcum_serisi_hata_cubuguyla(tmp_path):
    f = np.array([250, 500, 1000, 2000], float)
    olcum = Seri("R1 ölçüm", f, np.array([0.1, 0.3, 0.5, 0.7]), std=np.full(4, 0.03), olcum_mu=True)
    fig = ses_yutma_grafigi([olcum], dosya=tmp_path / "o.png")
    assert (tmp_path / "o.png").exists()
    plt.close(fig)


def test_kisa_ad_ortak_parcalari_atar():
    s = [Seri("R1 · K=180 · rijit", np.ones(1), np.ones(1)),
         Seri("R1 · K=5000 · rijit", np.ones(1), np.ones(1))]
    assert _kisa_ad(s[0].ad, s) == "K=180"