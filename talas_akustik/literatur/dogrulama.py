"""Bağımsız doğrulama: önceden kayıtlı tahminin ölçümle karşılaştırılması.

Tahmin YENİDEN HESAPLANMAZ. Girdiler:
  <katalog klasörü>/dogrulama/<ad>_tahmin.csv  (numune_id, durum, frekans, alfa_tahmin)
  <katalog klasörü>/dogrulama/<ad>_kural.md    (kapsam tablosu ve a1 Monte Carlo P50 (P5–P95))
  katalogdaki "dogrulama" rolündeki numunelerin ölçülen α eğrisi (alfa.csv, egri = olcum)
Ölçüt (kural dosyasındaki gibi): 250–2000 Hz 1/3 oktav bantlarında MAE ve yanlılık
(tahmin − ölçüm); 500–2000 Hz ᾱ ve a1 için ᾱ_ölçülen'in MC P5–P95 aralığında olup olmadığı.
"""

import csv
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

BANTLAR = (250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000)
ORT_BANT = (500, 2000)
ANA_DURUM = "a1"


@dataclass
class Sonuc:
    numune_id: str
    durum: str
    kapsam: str                 # kural dosyasındaki kapsam durumu (ör. kapsam_ici)
    mae: float
    yanlilik: float             # tahmin − ölçüm, 250–2000 Hz bant ortalaması
    ort_olcum: float            # ᾱ 500–2000 Hz
    ort_tahmin: float
    bant_fark: dict             # frekans → tahmin − ölçüm
    mc: tuple | None = None     # (P5, P50, P95), yalnızca ana durumda
    aralikta: bool | None = None

    @property
    def fark(self) -> float:
        return self.ort_tahmin - self.ort_olcum


def _sayi(s: str) -> float:
    return float(s.replace(",", "."))


def tahmin_oku(yol: Path) -> dict:
    t = {}
    with open(yol, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            t.setdefault((r["numune_id"], r["durum"]), {})[int(float(r["frekans"]))] = float(r["alfa_tahmin"])
    return t


def kural_oku(yol: Path) -> tuple[dict, dict]:
    """Kural dosyasından kapsam durumları {(numune, durum): kapsam} ve a1 MC {numune: (P5, P50, P95)}."""
    kapsam, mc = {}, {}
    for satir in Path(yol).read_text(encoding="utf-8").splitlines():
        h = [x.strip() for x in satir.strip().strip("|").split("|")]
        if len(h) == 6 and re.fullmatch(r"[a-z]\d", h[1]) and "_" in h[2]:
            kapsam[(h[0], h[1])] = h[2]
        m = re.search(r"\|\s*([0-9],[0-9]+)\s*\(([0-9],[0-9]+)–([0-9],[0-9]+)\)\s*\|\s*$", satir)
        if m:
            mc[h[0]] = (_sayi(m.group(2)), _sayi(m.group(1)), _sayi(m.group(3)))
    return kapsam, mc


def degerlendir(katalog: dict, tahmin_yolu: Path, kural_yolu: Path) -> list[Sonuc]:
    tah = tahmin_oku(tahmin_yolu)
    kapsam, mc = kural_oku(kural_yolu)
    sonuc = []
    for (nid, durum), t in tah.items():
        n = katalog.get(nid)
        if n is None or n.rol != "dogrulama" or len(n.frekanslar) == 0:
            continue
        olc = dict(zip(np.round(n.frekanslar).astype(int).tolist(), n.alfa.tolist()))
        bant = [f for f in BANTLAR if f in t and f in olc]
        fark = {f: t[f] - olc[f] for f in bant}
        ort = [f for f in bant if ORT_BANT[0] <= f <= ORT_BANT[1]]
        r = Sonuc(nid, durum, kapsam.get((nid, durum), ""),
                  float(np.mean(np.abs(list(fark.values())))), float(np.mean(list(fark.values()))),
                  float(np.mean([olc[f] for f in ort])), float(np.mean([t[f] for f in ort])), fark)
        if durum == ANA_DURUM and nid in mc:
            r.mc = mc[nid]
            r.aralikta = mc[nid][0] <= r.ort_olcum <= mc[nid][2]
        sonuc.append(r)
    return sonuc


GRUPLAR = ("kapsam içi (ana test)", "kapsam dışı (ek test)")


def numune_grubu(sonuc: list[Sonuc]) -> dict:
    """Numunenin grubu ANA durumdaki (a1) kapsamına göre belirlenir; öteki durumlar aynı grupta kalır."""
    return {r.numune_id: GRUPLAR[r.kapsam != "kapsam_ici"] for r in sonuc if r.durum == ANA_DURUM}


def grup_ozeti(sonuc: list[Sonuc], durum: str = ANA_DURUM) -> dict:
    """Ana test (a1'de kapsam içi) ve kapsam dışı numune gruplarının ortalama MAE / yanlılığı."""
    grup = numune_grubu(sonuc)
    oz = {}
    for ad in GRUPLAR:
        g = [r for r in sonuc if r.durum == durum and grup.get(r.numune_id) == ad]
        if g:
            oz[ad] = {"n": len(g), "mae": float(np.mean([r.mae for r in g])),
                      "yanlilik": float(np.mean([r.yanlilik for r in g])),
                      "aralikta": sum(bool(r.aralikta) for r in g),
                      "bant": {f: float(np.mean([r.bant_fark[f] for r in g if f in r.bant_fark])) for f in BANTLAR}}
    return oz


def _f(x, n=3):
    return f"{x:.{n}f}".replace(".", ",")


def kisa_tablo(sonuc: list[Sonuc]) -> list[str]:
    """Ana durum (a1): numune başına MAE, yanlılık, ᾱ ölçülen/tahmin, MC aralığı."""
    s = ["| Numune | Kapsam | MAE | Yanlılık | ᾱ ölçülen | ᾱ tahmin | MC P5–P95 | Aralıkta |",
         "|---|---|---|---|---|---|---|---|"]
    for r in (x for x in sonuc if x.durum == ANA_DURUM):
        s.append(f"| {r.numune_id} | {r.kapsam} | {_f(r.mae)} | {_f(r.yanlilik)} | {_f(r.ort_olcum)} | {_f(r.ort_tahmin)} | "
                 f"{f'{_f(r.mc[0])}–{_f(r.mc[2])}' if r.mc else '—'} | {'evet' if r.aralikta else 'hayır'} |")
    return s


def tablolar(sonuc: list[Sonuc]) -> list[str]:
    s = ["### Numune ve durum başına (250–2000 Hz MAE ve yanlılık; ᾱ 500–2000 Hz)\n",
         "| Numune | Durum | Kapsam | MAE | Yanlılık | ᾱ ölçülen | ᾱ tahmin | Fark | MC P50 (P5–P95) | Aralıkta |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    for r in sonuc:
        mc = f"{_f(r.mc[1])} ({_f(r.mc[0])}–{_f(r.mc[2])})" if r.mc else "—"
        ar = "—" if r.aralikta is None else ("evet" if r.aralikta else "hayır")
        s.append(f"| {r.numune_id} | {r.durum} | {r.kapsam} | {_f(r.mae)} | {_f(r.yanlilik)} | {_f(r.ort_olcum)} | "
                 f"{_f(r.ort_tahmin)} | {_f(r.fark)} | {mc} | {ar} |")
    s += ["\n### Grup özeti (ortalama)\n", "| Grup | Durum | n | MAE | Yanlılık |", "|---|---|---|---|---|"]
    for durum in dict.fromkeys(r.durum for r in sonuc):
        for ad, g in grup_ozeti(sonuc, durum).items():
            s.append(f"| {ad} | {durum} | {g['n']} | {_f(g['mae'])} | {_f(g['yanlilik'])} |")
    return s + bant_yanlilik_tablosu(sonuc)


def bant_yanlilik_tablosu(sonuc: list[Sonuc]) -> list[str]:
    """Ana durumda (a1) grup başına bant yanlılığı (tahmin − ölçüm)."""
    oz = grup_ozeti(sonuc)
    s = [f"\n### Bant bazında yanlılık (tahmin − ölçüm), {ANA_DURUM}\n",
         "| Frekans (Hz) | " + " | ".join(oz) + " |", "|---|" + "---|" * len(oz)]
    for f in BANTLAR:
        s.append(f"| {f} | " + " | ".join(_f(g["bant"][f]) for g in oz.values()) + " |")
    return s


def rapor_tablosu(sonuc: list[Sonuc]) -> list[str]:
    """Ana durum (a1): iki ayrı ölçüt yan yana — ᾱ farkı (500–2000 Hz ortalaması) ve bant bazında MAE."""
    s = ["| Numune | Kapsam | ᾱ ölçülen | ᾱ tahmin | ᾱ farkı | Bant MAE (250–2000 Hz) | Bant yanlılığı | "
         "MC P5–P95 | ᾱ aralıkta |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in (x for x in sonuc if x.durum == ANA_DURUM):
        s.append(f"| {r.numune_id} | {r.kapsam} | {_f(r.ort_olcum)} | {_f(r.ort_tahmin)} | {_f(r.fark)} | {_f(r.mae)} | "
                 f"{_f(r.yanlilik)} | {f'{_f(r.mc[0])}–{_f(r.mc[2])}' if r.mc else '—'} | "
                 f"{'evet' if r.aralikta else 'hayır'} |")
    return s


def ana_test(sonuc: list[Sonuc]) -> list[Sonuc]:
    """Ana durumda (a1) kapsam içindeki numuneler (ana test)."""
    return [r for r in sonuc if r.durum == ANA_DURUM and r.kapsam == "kapsam_ici"]


def _egri_tutmadi(sonuc: list[Sonuc]) -> bool:
    """Ana testte bant MAE'si 'iyi' eşiğinin (0,10) üstünde mi?"""
    ici = ana_test(sonuc)
    return bool(ici) and float(np.mean([r.mae for r in ici])) >= 0.10


def egri_metni(sonuc: list[Sonuc]) -> str | None:
    """ᾱ ile bant bazında eğri şeklinin ayrımı; sayılar hesaplanan sonuçtan."""
    ici = ana_test(sonuc)
    if not ici:
        return None
    farklar = [r.fark for r in ici]
    adi = _SAYI_ADI.get(len(ici), str(len(ici)))
    hepsi = all(r.aralikta for r in ici)
    mae = float(np.mean([r.mae for r in ici]))
    c = [f"Kapsam içindeki {adi} levhada 500–2000 Hz ortalama yutma (ᾱ) "
         + ((f"iyi tahmin edilmiştir (fark {_f(min(farklar))}–{_f(max(farklar))}; "
             f"{'üçü de' if len(ici) == 3 else 'hepsi'} %90 aralığında)." if len(ici) > 1
             else f"iyi tahmin edilmiştir (fark {_f(farklar[0])}; %90 aralığında).") if hepsi
            else f"için fark {_f(min(farklar))}–{_f(max(farklar))}; {sum(bool(r.aralikta) for r in ici)} levha "
                 "%90 aralığında.")]
    bant = grup_ozeti(sonuc)[GRUPLAR[0]]["bant"]
    dusuk = all(bant[f] < 0 for f in (400, 500, 630))
    yuksek = all(bant[f] > 0 for f in (1000, 1250, 1600))
    c.append(f"{'Ancak b' if hepsi else 'B'}ant bazında ortalama mutlak hata {_f(mae)} düzeyindedir"
             + (": model 400–630 Hz'de yutmayı düşük, 1000–1600 Hz'de yüksek tahmin etmiş, yani yutma tepesini "
                "ölçülenden daha yüksek frekansa yerleştirmiştir." if dusuk and yuksek else "."))
    if hepsi and dusuk and yuksek:
        c.append("İki hata ortalamada birbirini götürdüğü için ᾱ doğru çıkmaktadır.")
        c.append("Olası bir neden, doğrulama numunesinin ortasındaki yoğun yapıştırıcı hattıdır (≈650 kg/m³); "
                 "bu hat bir kütle gibi davranarak yutma tepesini düşük frekansa çekmiş olabilir. "
                 "Bu açıklama ölçüm görüldükten sonra önerilmiştir ve sınanmamıştır.")
    return " ".join(c)


# Kayıtlı tahmin setleri: ad → tahminin kaydedildiği commit ve rapor metni için ayrıntılar.
KAYITLAR = {
    "pepin2024": {"commit": "85067be", "kaynak": "Pépin 2024", "malzeme": "kenevir sapı",
                  "kapsam_disi_ad": "300 kg/m³ grubunda"},
}
_SAYI_ADI = {1: "bir", 2: "iki", 3: "üç", 4: "dört", 5: "beş", 6: "altı"}


def kayitlari_degerlendir(katalog: dict, klasor: Path) -> dict:
    """klasor/<ad>_tahmin.csv ve <ad>_kural.md çifti olan ve ölçümü eklenmiş kayıtlar: ad → [Sonuc]."""
    sonuc = {}
    for ad in KAYITLAR:
        t, k = Path(klasor) / f"{ad}_tahmin.csv", Path(klasor) / f"{ad}_kural.md"
        if t.exists() and k.exists():
            s = degerlendir(katalog, t, k)
            if s:
                sonuc[ad] = s
    return sonuc


def rapor_bolumu(ad: str, sonuc: list[Sonuc]) -> list[str]:
    """rapor.md 'Bağımsız doğrulama' bölümü: kısa tablo ve sonuç cümleleri (ölçüte göre kurulur)."""
    k = KAYITLAR[ad]
    s = [f"**{k['kaynak']}** (`veri/literatur/dogrulama/{ad}_kural.md`, sonuç: `{ad}_sonuc.md`). Ana durum {ANA_DURUM}; "
         "MAE ve yanlılık 250–2000 Hz bantlarında, ᾱ 500–2000 Hz; MC aralığı ana kip, %90 (P5–P95).\n"]
    s += rapor_tablosu(sonuc)
    s += ["\nᾱ farkı ve bant MAE'si ayrı ölçütlerdir: ilki 500–2000 Hz ortalamasının hatası, ikincisi her bandın "
          "mutlak hatasının ortalamasıdır (250–2000 Hz).", "\n" + " ".join(ozet_cumleleri(ad, sonuc))]
    s += bant_yanlilik_tablosu(sonuc)
    m = egri_metni(sonuc)
    return s + (["\n" + m] if m else [])


def ozet_cumleleri(ad: str, sonuc: list[Sonuc]) -> list[str]:
    """Kayıt, ᾱ aralığı, kapsam dışı grup ve kaynak cümleleri."""
    k = KAYITLAR[ad]
    ana = [r for r in sonuc if r.durum == ANA_DURUM]
    ici = [r for r in ana if r.kapsam == "kapsam_ici"]
    disi = [r for r in ana if r.kapsam != "kapsam_ici"]
    c = [f"Tahminler ölçüm eğrileri okunmadan önce kaydedilmiştir (commit {k['commit']})."]
    if ici:
        icinde = sum(bool(r.aralikta) for r in ici)
        adi = _SAYI_ADI.get(len(ici), str(len(ici)))
        c.append(f"Kapsam içindeki {adi} numunede ölçülen ᾱ, %90 tahmin aralığının içindedir." if icinde == len(ici)
                 else f"Kapsam içindeki {adi} numunenin {icinde}'inde ölçülen ᾱ, %90 tahmin aralığının içindedir.")
    if disi:
        fark = float(np.mean([r.fark for r in disi]))
        if fark > 0.10:
            c.append(f"Kapsam dışındaki {k['kapsam_disi_ad']} model yutmayı büyük ölçüde fazla tahmin etmiştir; "
                     "bu, kapsam sınırlamasını desteklemektedir.")
        else:
            c.append(f"Kapsam dışındaki {k['kapsam_disi_ad']} ᾱ farkının ortalaması {_f(fark)}'tir.")
    c.append(f"Kaynak tek bir çalışma ve farklı bir malzemedir ({k['malzeme']}).")
    return c


def sinirlilik_maddesi(kayitlar: dict) -> str | None:
    """Sınırlılıklar için kapsam içi bağımsız doğrulama özeti; kayıt yoksa None."""
    if not kayitlar:
        return None
    ici = [r for s in kayitlar.values() for r in ana_test(s)]
    kaynak = ", ".join(f"{KAYITLAR[a]['kaynak']}, {KAYITLAR[a]['malzeme']}" for a in kayitlar)
    tek = "tek kaynak" if len(kayitlar) == 1 else f"{len(kayitlar)} kaynak"
    madde = f"Kapsam içi bağımsız doğrulama: {tek}, {len(ici)} levha ({kaynak})"
    yargi = []
    if ici and all(r.aralikta for r in ici):
        yargi.append("ᾱ iyi tahmin edildi")
    if any(_egri_tutmadi(s) for s in kayitlar.values()):
        yargi.append("bant bazında eğri şekli tutmadı")
    return madde + (f"; {', '.join(yargi)}" if yargi else "") + "."


def sha_dogrula(klasor: Path, ad: str) -> tuple[str, bool]:
    """Tahmin dosyasının SHA-256'sı ve kural dosyasında kayıtlı değerle aynı olup olmadığı."""
    import hashlib
    sha = hashlib.sha256((Path(klasor) / f"{ad}_tahmin.csv").read_bytes()).hexdigest()
    return sha, sha in (Path(klasor) / f"{ad}_kural.md").read_text(encoding="utf-8")


def sonuc_md(ad: str, sonuc: list[Sonuc], klasor: Path) -> str:
    k = KAYITLAR[ad]
    sha, ayni = sha_dogrula(klasor, ad)
    s = [f"# {k['kaynak']} — bağımsız doğrulama sonucu\n",
         f"Tahminler ölçüm eğrileri okunmadan önce kaydedilmiştir (commit {k['commit']}: `{ad}_tahmin.csv`, "
         f"`{ad}_kural.md`). Bu değerlendirme o dosyaları kullanır; tahmin yeniden hesaplanmamış, model bu veriye göre "
         "ayarlanmamıştır.\n",
         f"Tahmin dosyasının SHA-256'sı `{sha}`; kural dosyasında kayıtlı değerle "
         f"{'aynı' if ayni else 'FARKLI'}.\n",
         "Ölçülen α: alfa.csv (egri = olcum), vektör PDF Şekil 17B'den nokta okuma. Ölçüt kural dosyasındaki gibidir: "
         "250–2000 Hz 1/3 oktav bantlarında MAE ve yanlılık (tahmin − ölçüm); ᾱ 500–2000 Hz; a1 için ölçülen ᾱ'nın "
         "Monte Carlo P5–P95 aralığında olup olmadığı. Grup, numunenin a1'deki kapsamıdır (250 grubu kapsam içi, "
         "ana test; 300 grubu kapsam dışı, ek test). b1/b2 (18 mm) kalınlık yüzünden reçete kapsamı dışındadır; "
         "tabloda o durumun kendi kapsamı yazılıdır.\n"]
    s += tablolar(sonuc)
    s += ["\n## Rapor özeti\n"] + kisa_tablo(sonuc) + ["\n" + " ".join(ozet_cumleleri(ad, sonuc))]
    return "\n".join(s) + "\n"
