"""Reçete deposu: veri/receteler.json dosyasını okur ve yazar.

Arayüzden bağımsızdır; web uygulaması da, testler de aynı fonksiyonları kullanır.

Dosyada değerler LABORATUVAR birimleriyle tutulur (mm, %, kg/m³), çünkü
dosyayı açan bir insan "kalinlik_mm": 20 satırını hemen anlar. Okurken
recete_olustur() ile SI'ya çevrilir ve doğrulanır.

Kurallar:
  - Reçete adı dosya adlarında kullanıldığı için yalnızca harf, rakam, - ve _ içerebilir.
  - Kör tahmini kaydedilmiş reçete değiştirilemez ve silinemez (defter 8.1):
    üretilen levha kaydedilen tahminle aynı reçeteye ait olmalı.
  - Yazma atomiktir: önce geçici dosyaya yazılır, sonra yer değiştirilir.
    Yazma sırasında hata olursa eski dosya bozulmaz.
"""

import json
import os
import re
import tempfile
from pathlib import Path

from talas_akustik.girdiler.recete import Recete, recete_olustur

RECETE_DOSYASI = Path(__file__).resolve().parents[2] / "veri" / "receteler.json"
TAHMIN_KLASORU = Path(__file__).resolve().parents[2] / "veri" / "tahminler"

AD_KALIBI = re.compile(r"^[A-Za-z0-9_-]{1,20}$")

# Dosyadaki alanlar ve recete_olustur() parametreleriyle eşleşmesi
ALANLAR = (
    "baglayici_turu", "baglayici_yuzde", "hedef_yogunluk_kgm3", "kalinlik_mm",
    "tane_boyutu_mm", "talas_nemi_yuzde", "cozelti_yuzde", "hava_boslugu_mm",
)


class ReceteDepoHatasi(ValueError):
    pass


def _oku(dosya: Path) -> dict:
    if not Path(dosya).exists():
        return {}
    with open(dosya, encoding="utf-8") as f:
        veri = json.load(f)
    return {ad: deger for ad, deger in veri.items() if not ad.startswith("_")}


def _yaz(veri: dict, dosya: Path) -> None:
    dosya = Path(dosya)
    dosya.parent.mkdir(parents=True, exist_ok=True)
    tanim = {"_aciklama": "Reçeteler laboratuvar birimleriyle. Web arayüzündeki Reçeteler sayfasından düzenleyin."}
    tanim.update(dict(sorted(veri.items())))
    fd, gecici = tempfile.mkstemp(dir=dosya.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(tanim, f, ensure_ascii=False, indent=2)
        os.replace(gecici, dosya)
    except BaseException:
        Path(gecici).unlink(missing_ok=True)
        raise


def ham_receteler(dosya: Path = RECETE_DOSYASI) -> dict[str, dict]:
    """Dosyadaki reçeteler, laboratuvar birimleriyle (forma doldurmak için)."""
    return _oku(dosya)


def recete_getir(ad: str, dosya: Path = RECETE_DOSYASI) -> tuple[Recete, list[str]]:
    """Adı verilen reçeteyi SI'ya çevirip doğrulanmış olarak döndürür."""
    ham = _oku(dosya)
    if ad not in ham:
        raise ReceteDepoHatasi(f"{ad!r} adında reçete yok")
    return _hamdan_recete(ad, ham[ad])


def _hamdan_recete(ad: str, ham: dict) -> tuple[Recete, list[str]]:
    eksik = [a for a in ALANLAR if a not in ham]
    if eksik:
        raise ReceteDepoHatasi(f"{ad}: eksik alanlar {eksik}")
    return recete_olustur(ad=ad, **{a: ham[a] for a in ALANLAR})


def kor_tahmini_var_mi(ad: str, tahmin_klasoru: Path = TAHMIN_KLASORU) -> bool:
    """Bu reçete için kaydedilmiş kör tahmin dosyası var mı?"""
    klasor = Path(tahmin_klasoru)
    return klasor.exists() and any(klasor.glob(f"{ad}_kor_*.json"))


def recete_kaydet(ad: str, ham: dict, dosya: Path = RECETE_DOSYASI,
                  tahmin_klasoru: Path = TAHMIN_KLASORU, yeni_mi: bool = False) -> list[str]:
    """Reçeteyi doğrular ve dosyaya yazar. Uyarı listesini döndürür.

    Geçersiz değer varsa GecersizGirdiHatasi (recete_olustur'dan) fırlatılır
    ve dosyaya hiçbir şey yazılmaz.
    """
    if not AD_KALIBI.match(ad or ""):
        raise ReceteDepoHatasi("Reçete adı 1–20 karakter olmalı; yalnızca harf, rakam, - ve _ kullanılabilir")
    veri = _oku(dosya)
    if yeni_mi and ad in veri:
        raise ReceteDepoHatasi(f"{ad!r} adında bir reçete zaten var")
    if not yeni_mi and kor_tahmini_var_mi(ad, tahmin_klasoru):
        raise ReceteDepoHatasi(
            f"{ad} için kör tahmin kaydedilmiş; reçete artık değiştirilemez. "
            "Değişiklik gerekiyorsa yeni bir adla yeni reçete oluşturun."
        )

    temiz = {a: ham[a] for a in ALANLAR}
    _, uyarilar = _hamdan_recete(ad, temiz)       # doğrulama; hata varsa burada durur
    if ham.get("aciklama"):
        temiz["aciklama"] = str(ham["aciklama"])[:200]
    veri[ad] = temiz
    _yaz(veri, dosya)
    return uyarilar


def recete_sil(ad: str, dosya: Path = RECETE_DOSYASI, tahmin_klasoru: Path = TAHMIN_KLASORU) -> None:
    veri = _oku(dosya)
    if ad not in veri:
        raise ReceteDepoHatasi(f"{ad!r} adında reçete yok")
    if kor_tahmini_var_mi(ad, tahmin_klasoru):
        raise ReceteDepoHatasi(f"{ad} için kör tahmin kaydedilmiş; reçete silinemez.")
    del veri[ad]
    _yaz(veri, dosya)