"""python -m talas_akustik.literatur [numuneler.csv alfa.csv] [--cikti klasör] [--maliyet maliyet.json]"""

import argparse

from talas_akustik.arayuz.web import konsolu_hazirla
from talas_akustik.literatur import katalog, rapor

konsolu_hazirla()

p = argparse.ArgumentParser(description="Literatür tabanlı akustik analiz")
p.add_argument("numuneler", nargs="?", default=katalog.KATALOG_KLASORU / "numuneler.csv")
p.add_argument("alfa", nargs="?", default=katalog.KATALOG_KLASORU / "alfa.csv")
p.add_argument("--cikti", default=rapor.CIKTI)
p.add_argument("--maliyet", default=rapor.ML.MALIYET_DOSYASI)
a = p.parse_args()
print(f"Rapor yazıldı: {rapor.calistir(a.numuneler, a.alfa, a.cikti, a.maliyet)}")
