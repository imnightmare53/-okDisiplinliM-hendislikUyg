"""kalibre_et: ince ayar (Nelder-Mead) da arama aralığının içinde kalmalı.

15.12.2026'dan önce ince ayar sınırsızdı; gerçek kalibrasyon setinde M2 ρ_p = 32 452,
M3 ρ_p = 440 580 kg/m³ buluyordu (aralık 300–1200).
"""

import math

import pytest

from talas_akustik.literatur import analiz as A
from talas_akustik.literatur import katalog as KT
from tests.sentetik_literatur import sentetik_katalog_yaz


def aralikta(kal):
    lk = math.log10(kal.params["K"])
    assert A.LOG_K_ARALIGI[0] <= lk <= A.LOG_K_ARALIGI[1], f"{kal.model}: log10 K = {lk}"
    if "rho_p" in kal.params:
        r = kal.params["rho_p"]
        assert A.RHO_P_ARALIGI[0] <= r <= A.RHO_P_ARALIGI[1], f"{kal.model}: ρ_p = {r}"


def test_gercek_kalibrasyon_seti_araligin_disina_cikmaz():
    kal_n = KT.role_gore(KT.katalog_oku(), "kalibrasyon")
    if not kal_n:
        pytest.skip("gerçek katalogda kalibrasyon numunesi yok")
    for kod in ("M1", "M2", "M3"):
        aralikta(A.kalibre_et(kal_n, kod))


@pytest.mark.parametrize("kod", ["M1", "M2", "M3", "M4"])
def test_sentetik_katalog_araligin_disina_cikmaz(tmp_path, kod):
    kal_n = KT.role_gore(KT.katalog_oku(*sentetik_katalog_yaz(tmp_path)), "kalibrasyon")
    aralikta(A.kalibre_et(kal_n, kod))


def test_ucta_kalan_deger_aralik_icinde_ve_kenarda_isaretli():
    """Veri aralık dışını istese bile sonuç sınırda kalır ve 'kenarda' olarak işaretlenir."""
    kal_n = KT.role_gore(KT.katalog_oku(), "kalibrasyon")
    if not kal_n:
        pytest.skip("gerçek katalogda kalibrasyon numunesi yok")
    kal = A.kalibre_et(kal_n, "M2")
    aralikta(kal)
    if kal.kenarda:
        assert kal.uyarilar


def test_sabit_rho_p_ile_tek_boyutlu_sinir(tmp_path):
    kal_n = KT.role_gore(KT.katalog_oku(*sentetik_katalog_yaz(tmp_path)), "kalibrasyon")
    kal = A.kalibre_et(kal_n, "M2", rho_p_sabit=600.0)
    aralikta(kal)
    assert kal.params["rho_p"] == 600.0
