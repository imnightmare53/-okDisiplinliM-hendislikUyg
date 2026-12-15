"""python -m talas_akustik.literatur [numuneler.csv alfa.csv] [--cikti klasör] [--maliyet maliyet.json] [--model model.json]
python -m talas_akustik.literatur okuma-birlestir [--klasor veri/literatur]   (grafik okumalarını kataloğa yazar; analiz ÇALIŞMAZ)"""

import argparse
import sys

from talas_akustik.arayuz.web import konsolu_hazirla
from talas_akustik.literatur import hedef, katalog, rapor

konsolu_hazirla()

if len(sys.argv) > 1 and sys.argv[1] == "okuma-birlestir":
    from talas_akustik.literatur import okuma
    sys.exit(okuma.main(sys.argv[2:]))

p = argparse.ArgumentParser(description="Literatür tabanlı akustik analiz")
p.add_argument("numuneler", nargs="?", default=katalog.KATALOG_KLASORU / "numuneler.csv")
p.add_argument("alfa", nargs="?", default=katalog.KATALOG_KLASORU / "alfa.csv")
p.add_argument("--cikti", default=rapor.CIKTI)
p.add_argument("--maliyet", default=rapor.ML.MALIYET_DOSYASI)
p.add_argument("--model", default=hedef.MODEL_DOSYASI, help="seçilen modelin yazılacağı dosya (varsayılan veri/model.json)")
a = p.parse_args()
print(f"Rapor yazıldı: {rapor.calistir(a.numuneler, a.alfa, a.cikti, a.maliyet, model_dosyasi=a.model)}")
print(f"Model dosyası: {a.model}" if hedef.Path(a.model).exists() else "Model seçilemedi; model dosyası yazılmadı.")
