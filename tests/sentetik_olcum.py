"""Sentetik ölçüm CSV'leri üretir (testler ve gösterim için).

Gerçek ölçüm gelene kadar web sayfalarını ve raporu denemek içindir.
Modelle "gerçek" K değeriyle α hesaplanır, numune ve tekrar gürültüsü eklenir
ve veri/olcumler/ biçiminde iki CSV dosyası yazılır.

Komut satırından:  python tests/sentetik_olcum.py <hedef_klasör>
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from talas_akustik import sabitler  # noqa: E402
from talas_akustik.akustik.tahmin import tahmin_et  # noqa: E402
from talas_akustik.girdiler import recete_olustur  # noqa: E402

RECETELER = {
    # ad: (b %, hedef ρ, ölçülen ρ, ölçülen kalınlık mm)
    "R1": (20, 400, 412, 20.3),
    "R2": (30, 400, 395, 19.8),
    "RD": (20, 500, 515, 20.1),
}


def sentetik_csv_yaz(klasor: Path, K_gercek: float = 2500, tarih: str = "2026-12-15",
                     receteler=("R1", "R2", "RD"), kosullar=(1, 2), tohum: int = 42) -> None:
    rng = np.random.default_rng(tohum)
    klasor = Path(klasor)
    klasor.mkdir(parents=True, exist_ok=True)
    numune_satirlari = ["recete,numune,kalinlik_mm,yogunluk_kgm3,olcum_tarihi,sicaklik_c"]
    alfa_satirlari = ["recete,numune,kosul,tekrar,frekans_hz,alfa"]
    for ad in receteler:
        b, rho_h, rho_o, t_o = RECETELER[ad]
        recete, _ = recete_olustur(ad, "sitrik_asit", b, rho_h, 20, 1.5, 4, 50)
        for n in (1, 2, 3):
            rho_n = rho_o + rng.normal(0, 5)
            t_n = t_o + rng.normal(0, 0.1)
            numune_satirlari.append(f"{ad},{n},{t_n:.2f},{rho_n:.1f},{tarih},21.0")
            for kosul in kosullar:
                D = 0.0 if kosul == 1 else sabitler.KOSUL2_HAVA_BOSLUGU
                a = tahmin_et(recete, K=K_gercek, olculen_yogunluk=rho_n, olculen_kalinlik=t_n / 1000,
                              hava_boslugu=D, sicaklik_c=21.0).alfa
                a_numune = a + rng.normal(0, 0.015, a.size)
                for tekrar in (1, 2):
                    a_t = np.clip(a_numune + rng.normal(0, 0.008, a.size), 0, 1)
                    for f, x in zip(sabitler.DEGERLENDIRME_BANTLARI, a_t):
                        alfa_satirlari.append(f"{ad},{n},{kosul},{tekrar},{f},{x:.4f}")
    (klasor / "numuneler.csv").write_text("\n".join(numune_satirlari) + "\n", encoding="utf-8")
    (klasor / "alfa_olcumleri.csv").write_text("\n".join(alfa_satirlari) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sentetik_csv_yaz(Path(sys.argv[1]))
    print(f"Sentetik ölçümler yazıldı: {sys.argv[1]}")