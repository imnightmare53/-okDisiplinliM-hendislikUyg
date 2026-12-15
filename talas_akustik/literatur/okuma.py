"""Grafikten okunan α eğrilerini birleştirip kataloğa yazar (iş akışı Aşama 1).

    python -m talas_akustik.literatur okuma-birlestir [--klasor veri/literatur]

Okuyucular WebPlotDigitizer CSV'sini şu adla kaydeder:

    <klasor>/okumalar/<numune_id>__<okuyan>.csv      ör. LASH2024-01__ayse.csv

Dosyada iki sütun vardır: frekans ve α. Başlık satırı olabilir. Ayırıcı ',' ';' veya sekme;
ayırıcı ';' ya da sekmeyse ondalık virgül de kabul edilir ("503,2;0,351").

Her okuma standart (nominal) 1/3 oktav merkezlerine indirilir:
  - Merkezin ±1/6 oktav penceresinde nokta yoksa bant BOŞ kalır. Bantlar arasındaki
    boşluk düz çizgiyle doldurulmaz; doldurulsaydı okunmamış bir tepe kaçabilirdi.
  - Merkezin iki yanında da pencere içinde nokta varsa log-frekansta doğrusal ara değer alınır.
  - Yalnızca bir yanda nokta varsa merkeze en yakın noktanın değeri kullanılır.

İki farklı okuyucunun dosyası olan numunede:
  - İki okumada da bulunan bantlarda fark > FARK_SINIRI ise numune birleştirilmez
    ("yeniden okunmalı"); kataloğa dokunulmaz.
  - Değilse iki okumanın ortalaması alfa.csv'ye egri=olcum olarak yazılır (o numunenin
    eski olcum satırlarının yerine); okuma_belirsizligi = bantlardaki ortalama mutlak fark.
destek rolündeki numunede tek okuma yeterlidir; okuma_belirsizligi boş kalır.

Numune numuneler_bekleyen.csv'deyse numuneler.csv'ye taşınır. Bütün değişiklikler önce
geçici bir kopyada katalog_oku() ile denetlenir; hata varsa hiçbir dosya değişmez.
"""

from __future__ import annotations

import csv
import math
import re
import shutil
import statistics
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from talas_akustik.literatur import katalog as KT

FARK_SINIRI = 0.05          # iki okuma arasında bir banttaki en büyük kabul edilen fark
PENCERE_OKTAV = 1 / 6       # merkezin iki yanındaki arama penceresi

# Standart (nominal) 1/3 oktav merkezleri; kesin merkez 1000·2^(n/3).
NOMINAL_MERKEZLER = (
    25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800,
    1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000,
)
_KESIN = {f: 1000 * 2 ** (n / 3) for f, n in zip(NOMINAL_MERKEZLER, range(-16, 14))}

BEKLEYEN_ADI = "numuneler_bekleyen.csv"
OKUMA_KLASORU = "okumalar"


class OkumaHatasi(ValueError):
    """Okuma dosyası çözülemedi."""


# ---------------- okuma dosyası ----------------

def okuma_dosyasi_oku(dosya: Path) -> list[tuple[float, float]]:
    """WebPlotDigitizer CSV'si → frekansa göre sıralı (frekans, α) listesi."""
    noktalar = []
    with open(dosya, encoding="utf-8-sig") as f:
        for i, satir in enumerate(f, start=1):
            satir = satir.strip()
            if not satir or satir.startswith("#"):
                continue
            if ";" in satir or "\t" in satir:
                parcalar = [p.strip().replace(",", ".") for p in re.split(r"[;\t]", satir)]
            else:
                parcalar = [p.strip() for p in satir.split(",")]
            parcalar = [p for p in parcalar if p]
            try:
                fr, a = (float(p) for p in parcalar) if len(parcalar) == 2 else (None, None)
            except ValueError:
                fr = a = None
            if fr is None:
                if not noktalar and re.search(r"[^\W\d_]", satir):
                    continue          # başlık satırı (harf içeren, verilerden önceki satır)
                raise OkumaHatasi(f"{dosya.name} satır {i}: '{satir}' iki sayı olmalı (frekans ve α)")
            if not (math.isfinite(fr) and fr > 0):
                raise OkumaHatasi(f"{dosya.name} satır {i}: frekans pozitif olmalı")
            if not -0.05 <= a <= 1.05:
                raise OkumaHatasi(f"{dosya.name} satır {i}: α={a} 0–1 aralığında değil")
            noktalar.append((fr, a))
    if not noktalar:
        raise OkumaHatasi(f"{dosya.name}: hiç nokta yok")
    return sorted(noktalar)


def bantlara_indir(noktalar: list[tuple[float, float]]) -> dict[float, float]:
    """Okunan noktalar → {nominal merkez: α}. Penceresinde nokta olmayan bant yazılmaz."""
    sonuc = {}
    for nominal, merkez in _KESIN.items():
        pencere = [(math.log2(f / merkez), a) for f, a in noktalar
                   if abs(math.log2(f / merkez)) <= PENCERE_OKTAV + 1e-9]
        if not pencere:
            continue
        alt = [p for p in pencere if p[0] <= 0]
        ust = [p for p in pencere if p[0] >= 0]
        if alt and ust:
            (x0, y0), (x1, y1) = max(alt), min(ust)
            sonuc[nominal] = y0 if x1 == x0 else y0 + (y1 - y0) * (0 - x0) / (x1 - x0)
        else:
            sonuc[nominal] = min(pencere, key=lambda p: abs(p[0]))[1]
    return sonuc


# ---------------- katalog dosyaları ----------------

def _excel_sayi(deger: str) -> str:
    """Türkçe Excel'in sayı olarak tanıması için ondalık virgül (literatur_web.ham_yaz ile aynı)."""
    return deger.replace(".", ",") if re.fullmatch(r"-?\d+(\.\d+)?([eE]-?\d+)?", deger or "") else deger


def _bicim(x: float, basamak: int = 3) -> str:
    return f"{round(x, basamak):.{basamak}f}".rstrip("0").rstrip(".").replace(".", ",")


@dataclass
class _Dosya:
    yol: Path
    sutunlar: tuple
    aciklama: list[str]
    satirlar: list[dict]

    @classmethod
    def oku(cls, yol: Path, sutunlar: tuple) -> "_Dosya":
        if not yol.exists():
            return cls(yol, sutunlar, [], [])
        with open(yol, encoding="utf-8-sig", newline="") as f:
            aciklama = []
            for s in f:
                if s.lstrip().lstrip('"').startswith("#"):
                    aciklama.append(s.rstrip("\r\n"))
                elif s.strip():
                    break
        satirlar = [{k: (v or "").strip() for k, v in s.items() if k} for s in KT._satirlar(yol, sutunlar)]
        return cls(yol, sutunlar, aciklama, satirlar)

    def yaz(self, yol: Path | None = None) -> None:
        with open(yol or self.yol, "w", encoding="utf-8-sig", newline="") as f:
            for s in self.aciklama:
                f.write(s + "\r\n")
            w = csv.DictWriter(f, fieldnames=self.sutunlar, delimiter=";", extrasaction="ignore")
            w.writeheader()
            for s in self.satirlar:
                w.writerow({k: _excel_sayi(s.get(k, "")) for k in self.sutunlar})


# ---------------- birleştirme ----------------

@dataclass
class Ozet:
    birlestirilen: list[str] = field(default_factory=list)
    ikinci_okuma_bekleyen: list[str] = field(default_factory=list)
    yeniden_okunacak: dict[str, list[str]] = field(default_factory=dict)
    sorunlu: dict[str, str] = field(default_factory=dict)        # dosya/numune → neden
    tasinan: list[str] = field(default_factory=list)
    farklar: list[float] = field(default_factory=list)            # birleştirilen bantların |fark|'ları
    tek_okumadaki_bantlar: dict[str, list[str]] = field(default_factory=dict)
    yazildi: bool = False

    @property
    def fark_medyani(self) -> float | None:
        return statistics.median(self.farklar) if self.farklar else None

    def metin(self, esitlik_toleransi: float | None = None) -> str:
        s = []
        s.append(f"Birleştirilen ({len(self.birlestirilen)}): {', '.join(self.birlestirilen) or '—'}")
        if self.tasinan:
            s.append(f"  bekleyenden numuneler.csv'ye taşınan: {', '.join(self.tasinan)}")
        for nid, bantlar in self.tek_okumadaki_bantlar.items():
            s.append(f"  {nid}: yalnızca bir okumada olan bantlar yazılmadı: {', '.join(bantlar)} Hz")
        s.append(f"İkinci okuma bekleyen ({len(self.ikinci_okuma_bekleyen)}): "
                 f"{', '.join(self.ikinci_okuma_bekleyen) or '—'}")
        s.append(f"Yeniden okunmalı ({len(self.yeniden_okunacak)}):" + ("" if self.yeniden_okunacak else " —"))
        for nid, bantlar in self.yeniden_okunacak.items():
            s.append(f"  {nid}: fark > {_bicim(FARK_SINIRI, 2)} olan bantlar: {'; '.join(bantlar)}")
        for ad, neden in self.sorunlu.items():
            s.append(f"ATLANDI {ad}: {neden}")
        m = self.fark_medyani
        if m is None:
            s.append("Okuma farklarının medyanı: hesaplanamadı (birleştirilmiş iki okuma yok).")
        else:
            satir = f"Okuma farklarının medyanı: {_bicim(m)} ({len(self.farklar)} bant, birleştirilen numuneler)"
            if esitlik_toleransi is not None:
                karsilastirma = ("≤" if m <= esitlik_toleransi else ">")
                satir += f"; analiz.py ESITLIK_TOLERANSI = {_bicim(esitlik_toleransi)} → medyan {karsilastirma} tolerans"
                if m > esitlik_toleransi:
                    satir += " (tolerans okuma farkından küçük; ekip gözden geçirmeli)"
            s.append(satir)
        s.append("Katalog dosyaları güncellendi." if self.yazildi else "Katalog dosyalarına bir şey yazılmadı.")
        return "\n".join(s)


def okumalari_bul(klasor: Path) -> tuple[dict[str, dict[str, Path]], dict[str, str]]:
    """{numune_id: {okuyan: dosya}} ve adı kurala uymayan dosyalar."""
    gruplar: dict[str, dict[str, Path]] = defaultdict(dict)
    hatali = {}
    for d in sorted((klasor / OKUMA_KLASORU).glob("*.csv")):
        nid, ayrac, okuyan = d.stem.rpartition("__")
        if not ayrac or not nid.strip() or not okuyan.strip():
            hatali[d.name] = "dosya adı <numune_id>__<okuyan>.csv biçiminde değil"
            continue
        gruplar[nid.strip()][okuyan.strip().casefold()] = d
    return dict(gruplar), hatali


def birlestir(klasor: Path = KT.KATALOG_KLASORU) -> Ozet:
    klasor = Path(klasor)
    ozet = Ozet()
    gruplar, hatali = okumalari_bul(klasor)
    ozet.sorunlu.update(hatali)

    numuneler = _Dosya.oku(klasor / "numuneler.csv", KT.NUMUNE_SUTUNLARI)
    alfa = _Dosya.oku(klasor / "alfa.csv", KT.ALFA_SUTUNLARI)
    bekleyen = _Dosya.oku(klasor / BEKLEYEN_ADI, KT.NUMUNE_SUTUNLARI)
    ana_idler = {s["numune_id"]: s for s in numuneler.satirlar}
    bek_idler = {s["numune_id"]: s for s in bekleyen.satirlar}

    yeni_egriler: dict[str, dict[float, float]] = {}
    belirsizlik: dict[str, str] = {}
    for nid, okumalar in gruplar.items():
        satir = ana_idler.get(nid) or bek_idler.get(nid)
        if satir is None:
            ozet.sorunlu[nid] = "numuneler.csv'de de numuneler_bekleyen.csv'de de yok"
            continue
        try:
            bantlar = {kim: bantlara_indir(okuma_dosyasi_oku(d)) for kim, d in okumalar.items()}
        except OkumaHatasi as e:
            ozet.sorunlu[nid] = str(e)
            continue
        if any(not b for b in bantlar.values()):
            ozet.sorunlu[nid] = "bir okumada 1/3 oktav merkezlerine yakın hiç nokta yok"
            continue

        if len(bantlar) > 2:
            ozet.sorunlu[nid] = f"{len(bantlar)} okuma var ({', '.join(sorted(bantlar))}); iki okuma olmalı"
            continue
        if len(bantlar) == 1:
            if satir["rol"] == "destek":
                yeni_egriler[nid] = next(iter(bantlar.values()))
                belirsizlik[nid] = ""
            else:
                ozet.ikinci_okuma_bekleyen.append(nid)
            continue

        b1, b2 = bantlar.values()
        ortak = sorted(set(b1) & set(b2))
        if not ortak:
            ozet.sorunlu[nid] = "iki okumanın ortak bandı yok"
            continue
        farklar = {f: abs(b1[f] - b2[f]) for f in ortak}
        asan = [f"{f:g} Hz ({_bicim(b1[f])} / {_bicim(b2[f])})" for f in ortak if farklar[f] > FARK_SINIRI + 1e-12]
        if asan:
            ozet.yeniden_okunacak[nid] = asan
            continue
        tek = sorted(set(b1) ^ set(b2))
        if tek:
            ozet.tek_okumadaki_bantlar[nid] = [f"{f:g}" for f in tek]
        yeni_egriler[nid] = {f: (b1[f] + b2[f]) / 2 for f in ortak}
        belirsizlik[nid] = _bicim(statistics.fmean(farklar.values()))
        ozet.farklar.extend(farklar.values())

    if not yeni_egriler:
        return ozet

    # Yeni satırlar bellekte hazırlanır.
    for nid, egri in yeni_egriler.items():
        if nid in bek_idler:
            satir = bek_idler.pop(nid)
            bekleyen.satirlar.remove(satir)
            numuneler.satirlar.append(satir)
            ana_idler[nid] = satir
            ozet.tasinan.append(nid)
        ana_idler[nid]["okuma_belirsizligi"] = belirsizlik[nid]
        eski = {i for i, r in enumerate(alfa.satirlar) if r["numune_id"] == nid and r["egri"] == "olcum"}
        yer = min(eski) if eski else len(alfa.satirlar)     # eski eğrinin yerine; yoksa sona
        alfa.satirlar = [r for i, r in enumerate(alfa.satirlar) if i not in eski]
        alfa.satirlar[yer:yer] = [{"numune_id": nid, "egri": "olcum", "frekans_hz": f"{f:g}", "alfa": _bicim(a)}
                                  for f, a in sorted(egri.items())]
        ozet.birlestirilen.append(nid)

    # Önce geçici kopyada denetle; geçerse asıl dosyaları yaz, yazarken hata olursa eski hâle döndür.
    with tempfile.TemporaryDirectory() as gecici:
        gn, ga = Path(gecici) / "numuneler.csv", Path(gecici) / "alfa.csv"
        numuneler.yaz(gn)
        alfa.yaz(ga)
        KT.katalog_oku(gn, ga)            # KatalogHatasi → hiçbir dosya değişmez

        hedefler = [numuneler.yol, alfa.yol] + ([bekleyen.yol] if ozet.tasinan else [])
        yedekler = {}
        for h in hedefler:
            if h.exists():
                yedekler[h] = Path(gecici) / f"yedek_{h.name}"
                shutil.copy2(h, yedekler[h])
        try:
            numuneler.yaz()
            alfa.yaz()
            if ozet.tasinan:
                bekleyen.yaz()
            KT.katalog_oku(numuneler.yol, alfa.yol)
        except Exception:
            for h, y in yedekler.items():
                shutil.copy2(y, h)
            raise
    ozet.yazildi = True
    return ozet


def main(argv: list[str] | None = None) -> int:
    import argparse

    from talas_akustik.literatur.analiz import ESITLIK_TOLERANSI

    p = argparse.ArgumentParser(prog="python -m talas_akustik.literatur okuma-birlestir",
                                description="Grafikten okunan α eğrilerini birleştirip kataloğa yazar.")
    p.add_argument("--klasor", type=Path, default=KT.KATALOG_KLASORU,
                   help="numuneler.csv, alfa.csv, numuneler_bekleyen.csv ve okumalar/ klasörünü içeren klasör")
    a = p.parse_args(argv)
    if not (a.klasor / OKUMA_KLASORU).is_dir():
        print(f"Okuma klasörü yok: {a.klasor / OKUMA_KLASORU}")
        return 1
    try:
        ozet = birlestir(a.klasor)
    except KT.KatalogHatasi as e:
        print(f"KATALOG HATASI, hiçbir değişiklik yazılmadı: {e}")
        return 2
    print(ozet.metin(ESITLIK_TOLERANSI))
    return 0
