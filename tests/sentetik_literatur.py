"""Sentetik literatür kataloğu (YALNIZCA testler ve gösterim için; gerçek veri değildir).

"Gerçek" malzeme, M4 yapısında bir JCA ile üretilir: bilinen K, ρ_p ve ilişki katsayıları.
Böylece analiz hattının bu değerleri geri bulup bulmadığı ve model seçim kuralının
doğru modeli seçip seçmediği sınanır.

Komut satırından:  python tests/sentetik_literatur.py <klasör>
"""

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from talas_akustik.akustik.jca import jca_karakteristik  # noqa: E402
from talas_akustik.akustik.miki import yutma_katsayisi  # noqa: E402
from talas_akustik.akustik.montaj import montajli_yuzey_empedansi  # noqa: E402
from talas_akustik.literatur import modeller as M  # noqa: E402
from talas_akustik.literatur.katalog import ALFA_SUTUNLARI, NUMUNE_SUTUNLARI  # noqa: E402

GERCEK = {"K": 4000.0, "rho_p": 600.0, "c_t": 1.6, "s": 0.7, "r": 2.5}
F = np.array([200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500], dtype=float)


def _gercek_egri(rho, t, d, b, baglayici, K, rho_p, D=0.0):
    g = M.PanelGirdisi(rho, t, d, D, baglayici, b)
    phi = M.gozeneklilik_hesapla(g, "parcacik", rho_p)
    sigma = M.kozeny_carman(phi, d, K)
    tort = 1 + GERCEK["c_t"] * (1 - phi) / (2 * phi)
    lam = GERCEK["s"] * math.sqrt(8 * M.ETA * tort / (sigma * phi))
    Zc, kc = jca_karakteristik(F, phi, sigma, tort, lam, GERCEK["r"] * lam)
    return yutma_katsayisi(montajli_yuzey_empedansi(F, Zc, kc, t, D)), phi, sigma, tort, lam


def sentetik_katalog_yaz(klasor: Path, tohum: int = 7, gurultu: float = 0.01, aktarim_carpani: float = 1.5):
    rng = np.random.default_rng(tohum)
    klasor = Path(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    n_sat, a_sat = [",".join(NUMUNE_SUTUNLARI)], [",".join(ALFA_SUTUNLARI)]

    def ekle(nid, kaynak, seri, grup, rol, yapi, bag, b, rho, t, lo, hi, olculen_param, K, rho_p, model_egrisi=False):
        d = math.sqrt(lo * hi) / 1000
        a, phi, sigma, tort, lam = _gercek_egri(rho, t / 1000, d, b, bag, K, rho_p)
        a = np.clip(a + rng.normal(0, gurultu, a.size), 0, 1)
        p = lambda v, y: (f"{v:.6g}", y) if olculen_param else ("", "")  # noqa: E731
        phi_s, phi_y = p(phi, "olculen")
        sig_s, sig_y = p(sigma, "olculen")
        tor_s, tor_y = p(tort, "uydurulan")
        lam_s, lam_y = p(lam * 1e6, "uydurulan")
        lp_s, lp_y = p(GERCEK["r"] * lam * 1e6, "uydurulan")
        n_sat.append(",".join(str(x) for x in [
            nid, kaynak, "", "Tablo 1", seri, grup, rol, "odun", yapi, bag, b * 100, rho, t, lo, hi, 0,
            phi_s, phi_y, sig_s, sig_y, tor_s, tor_y, lam_s, lam_y, lp_s, lp_y, "dik", "tablo", 0.01, "SENTETİK"]))
        for f, x in zip(F, a):
            a_sat.append(f"{nid},olcum,{f:g},{x:.4f}")
        if model_egrisi:
            Zc, kc = jca_karakteristik(F, phi, sigma, tort, lam, GERCEK["r"] * lam)
            for f, x in zip(F, yutma_katsayisi(montajli_yuzey_empedansi(F, Zc, kc, t / 1000, 0.0))):
                a_sat.append(f"{nid},model_jca,{f:g},{x:.5f}")

    K, rp = GERCEK["K"], GERCEK["rho_p"]
    elekler = {"e1": (0.5, 1.0), "e2": (1.0, 2.0), "e3": (2.0, 4.0), "e4": (1.0, 1.5)}
    for e, (lo, hi) in elekler.items():
        for t in (20, 30, 50):
            for rho in (160, 200, 240):
                rol = "ic_sinama_1" if e == "e4" and t < 50 else ("ic_sinama_2" if t == 50 and e != "e4" else
                                                                  "kalibrasyon" if t < 50 else None)
                if rol is None:
                    continue
                ekle(f"A-{e}-{t}-{rho}", "SentetikA", f"{e}-{t}", "A", rol, "bagli", "pva", 0.075,
                     rho, t, lo, hi, True, K, rp, model_egrisi=(e == "e1" and t == 20 and rho == 160))
    # Dış sınama: preslenmiş sitrik asitli, farklı "gerçek" (aktarım farkı), φ/σ yok
    for i, rho in enumerate((250, 320, 400)):
        ekle(f"B-{i}", "SentetikB", "b", "B", "dis_sinama", "preslenmis", "sitrik_asit", 0.20,
             rho, 20, 1.0, 2.0, False, K * aktarim_carpani, rp)
    (klasor / "numuneler.csv").write_text("\n".join(n_sat) + "\n", encoding="utf-8")
    (klasor / "alfa.csv").write_text("\n".join(a_sat) + "\n", encoding="utf-8")
    return klasor / "numuneler.csv", klasor / "alfa.csv"


if __name__ == "__main__":
    print(sentetik_katalog_yaz(Path(sys.argv[1])))
