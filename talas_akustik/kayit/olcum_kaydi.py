"""Ölçüm kaydı (Şekil 1: "Ölçüm → Veri kaydı").

Ölçüm planı (Rapor §4.4):
    her levhadan ≥ 3 numune
    × 2 koşul (1: rijit, 2: 30 mm boşluk)
    × 2 tekrar (çıkarılıp yeniden takılarak)
    → 1/3 oktav bantlarında ortalama ± standart sapma

Veri iki CSV dosyasında tutulur (veri/olcumler/):

numuneler.csv — her numune için bir satır
    recete,numune,kalinlik_mm,yogunluk_kgm3,olcum_tarihi,sicaklik_c
    R1,1,20.3,412,2026-12-15,21.5

alfa_olcumleri.csv — her (numune, koşul, tekrar, frekans) için bir satır
    recete,numune,kosul,tekrar,frekans_hz,alfa
    R1,1,1,1,250,0.08

'#' ile başlayan satırlar yorum kabul edilir.
Türkçe Excel biçimi de okunur: ';' ayırıcı ve ondalık virgül (R1;1;20,3;412;...).

Özetleme sırası (defter 8.2):
    1. Her numunenin tekrarlarının ortalaması alınır (takma-çıkarma etkisi).
    2. Numune ortalamalarının ortalaması ve standart sapması hesaplanır
       (levha içi değişkenlik). Std, numuneler arası saçılımı gösterir.
"""

import csv
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

from talas_akustik.girdiler import birimler

OLCUM_KLASORU = Path(__file__).resolve().parents[2] / "veri" / "olcumler"
NUMUNE_SUTUNLARI = ("recete", "numune", "kalinlik_mm", "yogunluk_kgm3", "olcum_tarihi", "sicaklik_c")
ALFA_SUTUNLARI = ("recete", "numune", "kosul", "tekrar", "frekans_hz", "alfa")


class OlcumVeriHatasi(ValueError):
    """CSV dosyasında okunamayan veya tutarsız veri var."""


@dataclass(frozen=True)
class Numune:
    recete: str
    numune: str
    kalinlik: float          # [m]
    yogunluk: float          # [kg/m³]
    olcum_tarihi: date
    sicaklik_c: float


@dataclass(frozen=True)
class OlcumOzeti:
    recete: str
    kosul: int
    frekanslar: np.ndarray
    ortalama: np.ndarray
    std: np.ndarray
    numune_sayisi: int
    olculen_yogunluk: float      # numunelerin ortalaması [kg/m³]
    olculen_kalinlik: float      # numunelerin ortalaması [m]
    ilk_olcum_tarihi: date
    uyarilar: tuple
    ortalama_sicaklik_c: float | None = None   # ölçüm günlerindeki hava sıcaklığı ortalaması


# ---------- CSV okuma ----------

def _satirlari_oku(dosya: Path, sutunlar: tuple) -> list[dict]:
    # utf-8-sig: Excel'in dosya başına eklediği BOM karakterini temizler.
    with open(dosya, encoding="utf-8-sig", newline="") as f:
        satirlar = [s for s in f if s.strip() and not s.lstrip().startswith("#")]
    if not satirlar:
        raise OlcumVeriHatasi(f"{Path(dosya).name}: başlık satırı yok")
    # Türkçe Excel CSV'yi ';' ile ayırır ve ondalıkta virgül kullanır. Başlıktan anlaşılır.
    ayirici = ";" if ";" in satirlar[0] else ","
    okuyucu = csv.DictReader(satirlar, delimiter=ayirici)
    eksik = set(sutunlar) - set(okuyucu.fieldnames or [])
    if eksik:
        raise OlcumVeriHatasi(f"{Path(dosya).name}: eksik sütunlar {sorted(eksik)}")
    return list(okuyucu)


def _sayi(deger: str, alan: str, satir_no: int, dosya: Path) -> float:
    try:
        x = float(deger.replace(",", "."))      # Türkçe ondalık virgül de kabul
    except (ValueError, AttributeError):
        raise OlcumVeriHatasi(f"{Path(dosya).name} satır {satir_no}: {alan}={deger!r} sayı değil")
    if not math.isfinite(x):
        raise OlcumVeriHatasi(f"{Path(dosya).name} satır {satir_no}: {alan} sonlu olmalı")
    return x


def numuneleri_oku(dosya: Path) -> dict[tuple[str, str], Numune]:
    sonuc = {}
    for i, s in enumerate(_satirlari_oku(dosya, NUMUNE_SUTUNLARI), start=2):
        anahtar = (s["recete"].strip(), s["numune"].strip())
        if anahtar in sonuc:
            raise OlcumVeriHatasi(f"{Path(dosya).name} satır {i}: {anahtar} iki kez girilmiş")
        try:
            tarih = date.fromisoformat(s["olcum_tarihi"].strip())
        except ValueError:
            raise OlcumVeriHatasi(f"{Path(dosya).name} satır {i}: tarih YYYY-AA-GG biçiminde olmalı")
        kalinlik_mm = _sayi(s["kalinlik_mm"], "kalinlik_mm", i, dosya)
        yogunluk = _sayi(s["yogunluk_kgm3"], "yogunluk_kgm3", i, dosya)
        if kalinlik_mm <= 0 or yogunluk <= 0:
            raise OlcumVeriHatasi(f"{Path(dosya).name} satır {i}: kalınlık ve yoğunluk pozitif olmalı")
        sonuc[anahtar] = Numune(
            recete=anahtar[0], numune=anahtar[1],
            kalinlik=birimler.mm_den_m(kalinlik_mm),
            yogunluk=yogunluk,
            olcum_tarihi=tarih,
            sicaklik_c=_sayi(s["sicaklik_c"], "sicaklik_c", i, dosya),
        )
    return sonuc


def alfa_olcumlerini_oku(dosya: Path) -> list[dict]:
    sonuc = []
    goruldu = set()
    for i, s in enumerate(_satirlari_oku(dosya, ALFA_SUTUNLARI), start=2):
        kosul = int(_sayi(s["kosul"], "kosul", i, dosya))
        if kosul not in (1, 2):
            raise OlcumVeriHatasi(f"{Path(dosya).name} satır {i}: kosul 1 veya 2 olmalı")
        kayit = {
            "recete": s["recete"].strip(),
            "numune": s["numune"].strip(),
            "kosul": kosul,
            "tekrar": int(_sayi(s["tekrar"], "tekrar", i, dosya)),
            "frekans_hz": _sayi(s["frekans_hz"], "frekans_hz", i, dosya),
            "alfa": _sayi(s["alfa"], "alfa", i, dosya),
        }
        anahtar = (kayit["recete"], kayit["numune"], kosul, kayit["tekrar"], kayit["frekans_hz"])
        if anahtar in goruldu:
            raise OlcumVeriHatasi(f"{Path(dosya).name} satır {i}: aynı ölçüm iki kez girilmiş {anahtar}")
        goruldu.add(anahtar)
        sonuc.append(kayit)
    return sonuc


# ---------- Özetleme ----------

def olcum_ozeti(recete_adi: str, kosul: int,
                numune_dosyasi: Path = OLCUM_KLASORU / "numuneler.csv",
                alfa_dosyasi: Path = OLCUM_KLASORU / "alfa_olcumleri.csv") -> OlcumOzeti:
    """Bir reçete ve koşul için ölçümleri özetler: ortalama ± std."""
    numuneler = numuneleri_oku(numune_dosyasi)
    olcumler = [o for o in alfa_olcumlerini_oku(alfa_dosyasi)
                if o["recete"] == recete_adi and o["kosul"] == kosul]
    if not olcumler:
        raise OlcumVeriHatasi(f"{recete_adi} için Koşul {kosul} ölçümü yok")

    # numune → frekans → tekrar değerleri
    tablo: dict[str, dict[float, list[float]]] = defaultdict(lambda: defaultdict(list))
    for o in olcumler:
        tablo[o["numune"]][o["frekans_hz"]].append(o["alfa"])

    eksik = [n for n in tablo if (recete_adi, n) not in numuneler]
    if eksik:
        raise OlcumVeriHatasi(f"numuneler.csv'de bulunmayan numuneler: {recete_adi} {eksik}")

    frekans_kumeleri = {n: frozenset(fd) for n, fd in tablo.items()}
    if len(set(frekans_kumeleri.values())) != 1:
        raise OlcumVeriHatasi(f"{recete_adi} Koşul {kosul}: numunelerin frekans listeleri farklı")
    frekanslar = np.array(sorted(next(iter(frekans_kumeleri.values()))))

    uyarilar = []
    # 1. adım: her numunenin tekrar ortalaması
    numune_ortalamalari = []
    for n in sorted(tablo):
        tekrar_sayilari = {len(tablo[n][f]) for f in frekanslar}
        if tekrar_sayilari != {2}:
            uyarilar.append(f"numune {n}: tekrar sayısı {sorted(tekrar_sayilari)} (planlanan 2)")
        numune_ortalamalari.append([np.mean(tablo[n][f]) for f in frekanslar])
    M = np.array(numune_ortalamalari)       # satır: numune, sütun: frekans

    # 2. adım: numuneler arası ortalama ve std
    n_numune = M.shape[0]
    if n_numune < 3:
        uyarilar.append(f"{n_numune} numune var (planlanan ≥ 3); std güvenilir değil")
    ortalama = M.mean(axis=0)
    std = M.std(axis=0, ddof=1) if n_numune > 1 else np.zeros_like(ortalama)

    if np.any((M < 0) | (M > 1)):
        uyarilar.append("0–1 aralığı dışında α değeri var; ölçüm/kalibrasyon kontrol edilmeli")

    ilgili = [numuneler[(recete_adi, n)] for n in tablo]
    return OlcumOzeti(
        recete=recete_adi,
        kosul=kosul,
        frekanslar=frekanslar,
        ortalama=ortalama,
        std=std,
        numune_sayisi=n_numune,
        olculen_yogunluk=float(np.mean([x.yogunluk for x in ilgili])),
        olculen_kalinlik=float(np.mean([x.kalinlik for x in ilgili])),
        ilk_olcum_tarihi=min(x.olcum_tarihi for x in ilgili),
        uyarilar=tuple(uyarilar),
        ortalama_sicaklik_c=float(np.mean([x.sicaklik_c for x in ilgili])),
    )


def kor_tahmin_olcumden_once_mi(kayit: dict, ozet: OlcumOzeti) -> bool:
    """Kör tahmin kaydı, ilk ölçüm gününden ÖNCEKİ bir günde mi yapılmış?

    Aynı gün yapılmışsa False döner: tarih bilgisi saat içermediği için
    sıra kanıtlanamaz. (Dış kanıt için parmak izinin önceden paylaşılması gerekir.)
    """
    from talas_akustik.kayit.tahmin_kaydi import kayit_zamani
    if kayit["tur"] != "kor":
        raise ValueError("yalnızca kör tahmin kaydı için anlamlıdır")
    return kayit_zamani(kayit).date() < ozet.ilk_olcum_tarihi


def mevcut_olcumler(alfa_dosyasi: Path = OLCUM_KLASORU / "alfa_olcumleri.csv") -> list[tuple[str, int]]:
    """Dosyada ölçümü bulunan (reçete, koşul) çiftleri, sıralı."""
    if not Path(alfa_dosyasi).exists():
        return []
    return sorted({(o["recete"], o["kosul"]) for o in alfa_olcumlerini_oku(alfa_dosyasi)})