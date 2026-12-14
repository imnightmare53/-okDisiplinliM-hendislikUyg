"""Tahmin kaydı (Şekil 1: "kayıtlı tahminler" oku → "Veri kaydı").

Rapor §4.3: "Kör tahminler üretimden önce kaydedilir."

Bir kaydın güvenilir olması için:
  1. Üzerine yazılamaz      → dosya 'x' (yalnızca yeni oluştur) kipinde açılır.
  2. Değişiklik fark edilir → içeriğin SHA-256 parmak izi kayda yazılır;
                              okurken yeniden hesaplanıp karşılaştırılır.
  3. Zaman dışarıda kanıtlanır → parmak izi ölçümden önce hocaya
                              e-postayla gönderilir veya git'e commit edilir.
                              (Dosyanın kendi zaman damgası tek başına kanıt değildir.)

Kayıt türleri:
  "kor"         : başlangıç K, hedef değerler, üretimden önce
  "kalibrasyon" : ayarlı K, ölçülen değerler (R1, R2)
  "dogrulama"   : ayarlı K, ölçülen değerler (RD)
"""

import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from talas_akustik.ciktilar.hedef_kontrolu import tahmin_hedef_kontrolu
from talas_akustik.girdiler.recete import Recete

TAHMIN_KLASORU = Path(__file__).resolve().parents[2] / "veri" / "tahminler"
KAYIT_TURLERI = ("kor", "kalibrasyon", "dogrulama")
SURUM = 1   # kayıt biçimi sürümü; alanlar değişirse artırılır


class KayitBozukHatasi(ValueError):
    """Kaydın içeriği parmak iziyle uyuşmuyor: dosya sonradan değiştirilmiş."""


def _parmak_izi(icerik: dict) -> str:
    """Anahtar sırasından bağımsız, kararlı SHA-256."""
    metin = json.dumps(icerik, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(metin.encode("utf-8")).hexdigest()


def tahmin_kaydi_olustur(tahmin, tur: str, zaman: datetime | None = None) -> dict:
    """TahminSonucu → kayda yazılacak sözlük (henüz diske yazmaz)."""
    if tur not in KAYIT_TURLERI:
        raise ValueError(f"tür {KAYIT_TURLERI} içinden biri olmalı, {tur!r} verildi")
    if tur == "kor" and tahmin.olculen_degerler_mi:
        raise ValueError("Kör tahmin ölçülen değerlerle yapılamaz; hedef değerler kullanılmalı.")

    zaman = zaman or datetime.now(timezone.utc)
    hedef = tahmin_hedef_kontrolu(tahmin)

    icerik = {
        "surum": SURUM,
        "tur": tur,
        "kayit_zamani_utc": zaman.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "recete": asdict(tahmin.recete),
        "kullanilan": {
            "K": tahmin.K,
            "yogunluk_kgm3": tahmin.yogunluk,
            "kalinlik_m": tahmin.kalinlik,
            "hava_boslugu_m": tahmin.hava_boslugu,
            "olculen_degerler_mi": tahmin.olculen_degerler_mi,
            "model": getattr(tahmin, "model", "miki"),
            "sicaklik_c": getattr(tahmin, "sicaklik_c", None),
            "sigma_kaynagi": getattr(tahmin, "sigma_kaynagi", "Kozeny-Carman"),
        },
        "ara_sonuclar": {
            "gozeneklilik": tahmin.gozenek.gozeneklilik,
            "sigma_Pa_s_m2": tahmin.sigma,
        },
        "frekanslar_hz": [float(f) for f in tahmin.frekanslar],
        "alfa": [float(a) for a in tahmin.alfa],
        "miki_gecerli": [bool(g) for g in tahmin.miki_gecerli],
        "hedef": {
            "ortalama": hedef.ortalama,
            "ortalama_gecti": hedef.ortalama_gecti,
            "tum_bantlar_gecti": hedef.tum_bantlar_gecti,
        },
        "uyarilar": list(tahmin.uyarilar),
    }
    icerik["parmak_izi_sha256"] = _parmak_izi(icerik)
    return icerik


def tahmin_kaydet(tahmin, tur: str, klasor: Path = TAHMIN_KLASORU,
                  zaman: datetime | None = None) -> Path:
    """Kaydı JSON olarak yazar. Aynı adda dosya varsa HATA verir (üzerine yazmaz)."""
    kayit = tahmin_kaydi_olustur(tahmin, tur, zaman)
    damga = kayit["kayit_zamani_utc"].replace(":", "").replace("-", "")[:15]   # 20261129T190000
    montaj = "K1" if tahmin.hava_boslugu == 0 else "K2"
    # K da dosya adında: aynı anda iki K ile kayıt yapılabilsin (defter 4.1 kararı).
    model = getattr(tahmin, "model", "miki")
    model_eki = "" if model == "miki" else f"_{model.upper()}"      # eski dosya adları değişmesin
    dosya = Path(klasor) / f"{tahmin.recete.ad}_{tur}_{montaj}_K{tahmin.K:.0f}{model_eki}_{damga}.json"

    Path(klasor).mkdir(parents=True, exist_ok=True)
    with open(dosya, "x", encoding="utf-8") as f:       # 'x': dosya varsa FileExistsError
        json.dump(kayit, f, ensure_ascii=False, indent=2)
    return dosya


def tahmin_kaydi_oku(dosya: Path) -> dict:
    """Kaydı okur ve parmak izini doğrular. Değiştirilmişse KayitBozukHatasi."""
    with open(dosya, encoding="utf-8") as f:
        kayit = json.load(f)
    beklenen = kayit.pop("parmak_izi_sha256", None)
    if beklenen is None or _parmak_izi(kayit) != beklenen:
        raise KayitBozukHatasi(f"{Path(dosya).name}: içerik parmak iziyle uyuşmuyor")
    kayit["parmak_izi_sha256"] = beklenen
    return kayit


def kayittan_recete(kayit: dict) -> Recete:
    """Kayıttaki reçeteyi yeniden kurar (kalibrasyonda aynı reçeteyle devam etmek için)."""
    return Recete(**kayit["recete"])


def kayit_zamani(kayit: dict) -> datetime:
    return datetime.fromisoformat(kayit["kayit_zamani_utc"])


def kayitlari_listele(klasor: Path = TAHMIN_KLASORU, tur: str | None = None) -> list[dict]:
    """Klasördeki bütün kayıtları okur ve parmak izlerini doğrular.

    Her öğe: {"dosya": Path, "kayit": dict | None, "hata": str | None}
    Bozuk kayıt listeden ATILMAZ; "hata" alanıyla gösterilir (sessizce kaybolmasın).
    """
    sonuc = []
    klasor = Path(klasor)
    if not klasor.exists():
        return sonuc
    for dosya in sorted(klasor.glob("*.json")):
        try:
            kayit = tahmin_kaydi_oku(dosya)
            if tur is not None and kayit.get("tur") != tur:
                continue
            sonuc.append({"dosya": dosya, "kayit": kayit, "hata": None})
        except (KayitBozukHatasi, json.JSONDecodeError, KeyError) as e:
            sonuc.append({"dosya": dosya, "kayit": None, "hata": str(e) or "okunamadı"})
    return sonuc