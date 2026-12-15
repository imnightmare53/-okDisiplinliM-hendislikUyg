"""Literatür veri kataloğu (iş akışı Aşama 1).

Üretim yapılmadığı için modeli ayarlayan ve sınayan bütün veriler yayımlanmış
çalışmalardan gelir. Veri iki CSV dosyasında tutulur (veri/literatur/):

numuneler.csv — her numune için bir satır (sütunlar: NUMUNE_SUTUNLARI)
alfa.csv      — her (numune, eğri, frekans) için bir satır
                eğri: "olcum" (ölçülen α) veya "model_jca" (makaledeki JCA eğrisi;
                yalnızca kod/uygulama testi için)

Kurallar (iş akışı Aşama 0–3):
  - Her parametrenin yanında yöntemi yazılır: olculen | dolayli | uydurulan | yok.
    "uydurulan" bir parametre, aynı numunenin TAHMİNİNDE girdi olarak kullanılmaz.
  - Gözeneklilik 0–1 aralığındadır (% değil).
  - Rol: kalibrasyon | ic_sinama_1 | ic_sinama_2 | dis_sinama | destek | dogrulama
      ic_sinama_1: aynı malzemede ayarda kullanılmayan numune serisi (ör. bir elek sınıfı)
      ic_sinama_2: kalınlığa genelleme (ör. 20–30 mm ile ayar, 50 mm ile sınama)
      dis_sinama : farklı kaynak; model seçiminde KULLANILMAZ
      destek     : yalnızca kapsamı göstermek için (C grubu); hiçbir hesaba girmez
      dogrulama  : bağımsız doğrulama; tahmini ölçümden ÖNCE kaydedilir (veri/literatur/dogrulama/).
                   Kalibrasyona, sınamalara, model seçimine, hata örneklerine ve kapsam aralığına
                   girmez. Ölçüm eğrisi henüz yoksa alfa.csv'de satırı olmayabilir.
  - Roller sonuçlara bakılmadan, önceden atanır.
  - Eksik değer boş bırakılır; asla 0 yazılmaz.
"""

import csv
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

KATALOG_KLASORU = Path(__file__).resolve().parents[2] / "veri" / "literatur"

NUMUNE_SUTUNLARI = (
    "numune_id", "kaynak", "doi", "tablo_sekil", "seri", "grup", "rol",
    "malzeme", "yapi", "baglayici", "baglayici_orani_yuzde",
    "yogunluk_kgm3", "kalinlik_mm", "tane_alt_mm", "tane_ust_mm", "hava_boslugu_mm",
    "gozeneklilik", "gozeneklilik_yontem",
    "sigma_pa_s_m2", "sigma_yontem",
    "tortuosite", "tortuosite_yontem",
    "viskoz_uzunluk_um", "viskoz_uzunluk_yontem",
    "isil_uzunluk_um", "isil_uzunluk_yontem",
    "olcum_turu", "veri_kaynagi", "okuma_belirsizligi", "notlar",
)
ALFA_SUTUNLARI = ("numune_id", "egri", "frekans_hz", "alfa")

ROLLER = ("kalibrasyon", "ic_sinama_1", "ic_sinama_2", "dis_sinama", "destek", "dogrulama")
HESAP_DISI_ROLLER = ("destek", "dogrulama")     # analizde hiçbir hesaba girmez
GRUPLAR = ("A", "B", "C")
YONTEMLER = ("olculen", "dolayli", "uydurulan", "yok", "")
YAPILAR = ("gevsek", "bagli", "preslenmis")
EGRILER = ("olcum", "model_jca")


class KatalogHatasi(ValueError):
    """Katalogda okunamayan veya kurallara aykırı veri var."""


@dataclass(frozen=True)
class Parametre:
    deger: float | None
    yontem: str

    @property
    def tahminde_kullanilabilir(self) -> bool:
        """Ölçülmüş veya bağımsız (dolaylı) yöntemle bulunmuşsa True; uydurulmuşsa False."""
        return self.deger is not None and self.yontem in ("olculen", "dolayli")


@dataclass(frozen=True)
class LitNumune:
    """Bir literatür numunesi. Bütün uzunluklar m, yoğunluk kg/m³."""
    numune_id: str
    kaynak: str
    seri: str
    grup: str
    rol: str
    malzeme: str
    yapi: str
    baglayici: str
    baglayici_orani: float          # 0–1, kuru talaşa göre; bilinmiyorsa 0
    yogunluk: float
    kalinlik: float
    tane_boyutu: float              # temsilî: alt–üst sınırın geometrik ortalaması [m]
    hava_boslugu: float
    gozeneklilik: Parametre
    sigma: Parametre
    tortuosite: Parametre
    viskoz_uzunluk: Parametre       # [m]
    isil_uzunluk: Parametre         # [m]
    olcum_turu: str
    veri_kaynagi: str
    okuma_belirsizligi: float | None
    frekanslar: np.ndarray          # ölçülen α frekansları [Hz]
    alfa: np.ndarray                # ölçülen α
    model_egrisi: tuple | None      # (frekanslar, α) makaledeki JCA eğrisi; uygulama testi için


# ---------------- okuma ----------------

def _satirlar(dosya: Path, sutunlar: tuple) -> list[dict]:
    with open(dosya, encoding="utf-8-sig", newline="") as f:
        # Excel kaydederken satırı tırnağa alabilir ("# ...") veya boş satırı ";;;;" yapabilir.
        satirlar = [s for s in f if s.strip().strip(";,") and not s.lstrip().lstrip('"').startswith("#")]
    if not satirlar:
        raise KatalogHatasi(f"{Path(dosya).name}: başlık satırı yok")
    ayirici = ";" if ";" in satirlar[0] else ","
    okuyucu = csv.DictReader(satirlar, delimiter=ayirici)
    eksik = set(sutunlar) - set(okuyucu.fieldnames or [])
    if eksik:
        raise KatalogHatasi(f"{Path(dosya).name}: eksik sütunlar {sorted(eksik)}")
    return list(okuyucu)


def _sayi(s: dict, alan: str, satir: int, zorunlu: bool = True) -> float | None:
    ham = (s.get(alan) or "").strip()
    if not ham:
        if zorunlu:
            raise KatalogHatasi(f"satır {satir}: {alan} boş olamaz")
        return None
    try:
        x = float(ham.replace(",", "."))
    except ValueError:
        raise KatalogHatasi(f"satır {satir}: {alan}={ham!r} sayı değil") from None
    if not math.isfinite(x):
        raise KatalogHatasi(f"satır {satir}: {alan} sonlu olmalı")
    return x


def _parametre(s: dict, alan: str, yontem_alani: str, satir: int, carpan: float = 1.0) -> Parametre:
    deger = _sayi(s, alan, satir, zorunlu=False)
    yontem = (s.get(yontem_alani) or "").strip()
    if yontem not in YONTEMLER:
        raise KatalogHatasi(f"satır {satir}: {yontem_alani}={yontem!r}; seçenekler {YONTEMLER[:-1]}")
    if deger is not None and yontem in ("", "yok"):
        raise KatalogHatasi(f"satır {satir}: {alan} girilmiş ama yöntemi yazılmamış")
    if deger is None:
        return Parametre(None, "yok")
    return Parametre(deger * carpan, yontem)


def katalog_oku(numune_dosyasi: Path = KATALOG_KLASORU / "numuneler.csv",
                alfa_dosyasi: Path = KATALOG_KLASORU / "alfa.csv") -> dict[str, LitNumune]:
    egriler: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for i, s in enumerate(_satirlar(alfa_dosyasi, ALFA_SUTUNLARI), start=2):
        egri = s["egri"].strip()
        if egri not in EGRILER:
            raise KatalogHatasi(f"alfa.csv satır {i}: egri={egri!r}; seçenekler {EGRILER}")
        a = _sayi(s, "alfa", i)
        if not -0.05 <= a <= 1.05:
            raise KatalogHatasi(f"alfa.csv satır {i}: α={a} 0–1 aralığında değil")
        egriler[s["numune_id"].strip()][egri].append((_sayi(s, "frekans_hz", i), min(max(a, 0.0), 1.0)))

    numuneler = {}
    for i, s in enumerate(_satirlar(numune_dosyasi, NUMUNE_SUTUNLARI), start=2):
        nid = s["numune_id"].strip()
        if not nid:
            raise KatalogHatasi(f"satır {i}: numune_id boş")
        if nid in numuneler:
            raise KatalogHatasi(f"satır {i}: {nid} iki kez girilmiş")
        grup, rol, yapi = s["grup"].strip(), s["rol"].strip(), s["yapi"].strip()
        if grup not in GRUPLAR:
            raise KatalogHatasi(f"satır {i}: grup={grup!r}; seçenekler {GRUPLAR}")
        if rol not in ROLLER:
            raise KatalogHatasi(f"satır {i}: rol={rol!r}; seçenekler {ROLLER}")
        if yapi not in YAPILAR:
            raise KatalogHatasi(f"satır {i}: yapi={yapi!r}; seçenekler {YAPILAR}")
        if grup == "C" and rol != "destek":
            raise KatalogHatasi(f"satır {i}: C grubu yalnızca 'destek' rolünde kullanılabilir")
        if (s["olcum_turu"] or "").strip() != "dik":
            raise KatalogHatasi(f"satır {i}: yalnızca dik gelişli (empedans tüpü) ölçümler kabul edilir")

        tane_alt, tane_ust = _sayi(s, "tane_alt_mm", i), _sayi(s, "tane_ust_mm", i)
        if not 0 < tane_alt <= tane_ust:
            raise KatalogHatasi(f"satır {i}: 0 < tane_alt ≤ tane_ust olmalı")
        phi = _parametre(s, "gozeneklilik", "gozeneklilik_yontem", i)
        if phi.deger is not None and not 0 < phi.deger < 1:
            raise KatalogHatasi(f"satır {i}: gözeneklilik 0–1 aralığında girilmeli (% değil)")

        e = egriler.get(nid, {})
        if not e.get("olcum") and rol != "dogrulama":
            raise KatalogHatasi(f"{nid}: alfa.csv'de ölçüm eğrisi yok")
        olcum = sorted(e.get("olcum", []))       # doğrulama numunesinde ölçüm henüz yoksa boş
        model = sorted(e["model_jca"]) if e.get("model_jca") else None

        b = _sayi(s, "baglayici_orani_yuzde", i, zorunlu=False)
        numuneler[nid] = LitNumune(
            numune_id=nid, kaynak=s["kaynak"].strip(), seri=(s["seri"] or "").strip() or nid,
            grup=grup, rol=rol, malzeme=s["malzeme"].strip(), yapi=yapi,
            baglayici=(s["baglayici"] or "").strip() or "yok",
            baglayici_orani=0.0 if b is None else b / 100,
            yogunluk=_sayi(s, "yogunluk_kgm3", i),
            kalinlik=_sayi(s, "kalinlik_mm", i) / 1000,
            tane_boyutu=math.sqrt(tane_alt * tane_ust) / 1000,
            hava_boslugu=(_sayi(s, "hava_boslugu_mm", i, zorunlu=False) or 0.0) / 1000,
            gozeneklilik=phi,
            sigma=_parametre(s, "sigma_pa_s_m2", "sigma_yontem", i),
            tortuosite=_parametre(s, "tortuosite", "tortuosite_yontem", i),
            viskoz_uzunluk=_parametre(s, "viskoz_uzunluk_um", "viskoz_uzunluk_yontem", i, 1e-6),
            isil_uzunluk=_parametre(s, "isil_uzunluk_um", "isil_uzunluk_yontem", i, 1e-6),
            olcum_turu="dik", veri_kaynagi=(s["veri_kaynagi"] or "").strip(),
            okuma_belirsizligi=_sayi(s, "okuma_belirsizligi", i, zorunlu=False),
            frekanslar=np.array([f for f, _ in olcum]), alfa=np.array([a for _, a in olcum]),
            model_egrisi=(np.array([f for f, _ in model]), np.array([a for _, a in model])) if model else None,
        )

    sahipsiz = set(egriler) - set(numuneler)
    if sahipsiz:
        raise KatalogHatasi(f"alfa.csv'de numuneler.csv'de olmayan numuneler: {sorted(sahipsiz)}")
    seri_kontrolu(numuneler)
    return numuneler


def seri_kontrolu(numuneler: dict[str, LitNumune]) -> None:
    """Aynı seri hem kalibrasyonda hem sınamada olamaz (veri sızıntısı)."""
    roller = defaultdict(set)
    for n in numuneler.values():
        if n.rol not in HESAP_DISI_ROLLER:
            roller[(n.kaynak, n.seri)].add(n.rol)
    karisik = {k: r for k, r in roller.items() if "kalibrasyon" in r and len(r) > 1}
    if karisik:
        raise KatalogHatasi("Aynı seri hem kalibrasyonda hem sınamada: "
                            + "; ".join(f"{k[0]}/{k[1]}: {sorted(r)}" for k, r in karisik.items()))


def role_gore(numuneler: dict[str, LitNumune], rol: str) -> list[LitNumune]:
    return [n for n in numuneler.values() if n.rol == rol]
