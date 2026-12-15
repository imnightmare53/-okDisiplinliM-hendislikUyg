"""Excel veri kataloğunu (Veri_Katalogu.xlsx) yazılımın katalog CSV biçimine aktarır.

openpyxl yalnızca bu betik için gerekir; requirements.txt'ye eklenmedi:
    pip install openpyxl

Kullanım (proje kökünden):
    python araclar/excel_katalogdan_csv.py "C:/.../Veri_Katalogu.xlsx"

Ne yapar:
- α eğrisi olan numuneleri (şimdilik COT-CC, COT-CF) veri/literatur/numuneler.csv ve alfa.csv
  dosyalarının sonuna ekler. Mevcut satırlar silinmez.
- α eğrisi henüz okunmamış numuneleri veri/literatur/numuneler_bekleyen.csv dosyasına yazar.
  Katalog okuyucusu her numune için ölçüm eğrisi istediğinden bu dosyayı analiz OKUMAZ;
  eğrisi alfa.csv'ye girilen satır elle numuneler.csv'ye taşınır.
- COT-ÇAM yoğunluğunu nem düzeltmesiyle kuru yoğunluğa çevirir.
- Excel dosyasını değiştirmez. Tekrar çalıştırılabilir: numuneler.csv'de zaten bulunan
  numune_id'ler atlanır, bekleyen dosyası her seferinde yeniden yazılır.

Aktarım kuralları grup kararıdır (14.12.2026); ayrıntı: docs/literatur_is_akisi.md.
"""
from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from pathlib import Path

import openpyxl

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK))
from talas_akustik.literatur.katalog import NUMUNE_SUTUNLARI  # noqa: E402

KONTROL = "KONTROL BEKLİYOR: Excel taslağından, PDF ile karşılaştırılmadı."

KAYNAK_ADI = {"LASH2024": "Lashgari 2024", "BOUB2021": "Boubel 2021",
              "KARL2012": "Karlinasari 2012", "COTT2023": "Cottone 2023"}

# Hiç alınmayanlar: KANG2012 ve FUKU2012 (tane boyutu yok, alan zorunlu),
# BOUB2021 PS1/PS2/PS9 (Excel'de CSV dışı), COTT2023-P (COT-ÇAM olarak zaten var),
# COTT2023-CC/CF (Excel değerleri yerine aşağıdaki Tablo 5 değerleriyle girilir).
ALINMAYAN_KAYNAKLAR = {"KANG2012", "FUKU2012", "COTT2023"}

# ---- Roller (grup kararı) ----
LASH_ROLLERI = {
    **{n: "kalibrasyon" for n in (1, 2, 3, 5, 6, 7, 9, 11, 17, 18, 19)},
    **{n: "ic_sinama_1" for n in (13, 14, 15, 16)},
    **{n: "ic_sinama_2" for n in (4, 8, 12, 20)},
    10: "destek",  # yoğunluğu şüpheli (Tablo 3: 150 → 231, Tablo 4: 183)
}
# Hava boşluklu eğriler ayrı satır; ana numunenin serisini ve rolünü alır.
LASH_HAVA_BOSLUKLU = [(12, 10), (12, 30), (17, 10), (17, 30)]

BOUB_DIS_SINAMA = {"R-PS3-080", "R-PS4-080", "R-PS5-080", "R-PS6-080", "R-PS7-080",
                   "R-PS8-080", "B-PS4-080", "B-PS5-080", "B-PS7-080"}
# Boubel PS4 (redwood) JCAPL ters yöntem sonuçları, Excel notu (Tablo 2): α∞ 1,10; Λ 100 µm; Λ′ 140 µm.
BOUB_PS4_JCAPL = {"tortuosite": 1.10, "viskoz_uzunluk_um": 100, "isil_uzunluk_um": 140}

# Kapsam kuralı uygulandığında Karlinasari için beklenen sonuç (grup kararıyla aynı olmalı).
KARL_BEKLENEN_ROL = {1: "dis_sinama", 2: "destek", 3: "dis_sinama",
                     4: "destek", 5: "destek", 6: "destek"}

# Nem Tablo 1'den, malzemeye göre (15.12.2026 düzeltmesi; önce %8,5 kullanılmıştı).
COTTONE_NEM_CAM = 0.07
COTTONE_NEM_ZEYTIN = 0.10
COTTONE_KONTROL = "PDF ile Claude karşılaştırdı (Tablo 1, 2, 4, 5 ve metin); ekipten biri onaylamalı."

# Cottone zeytin numuneleri: COT-ÇAM ile aynı kural (Tablo 5 yoğunluğu + Tablo 5 toplam gözenekliliği,
# yöntem dolayli). μ-BT boşluk oranı (bt_phi) yalnızca notta. Kıvrımlılık (tau) ε0'dan formülle türetilmiş.
# Yoğunluklar nem düzeltmesinden önceki değerlerdir. α: Şekil 8'den tek okuma (şekilde 1600 Hz bandı yok).
COTTONE_ZEYTIN = [
    dict(numune_id="COT-CC", seri="cottone-CC", malzeme="zeytin budama yongası (Olea europaea), kaba",
         rho=250.6, rho_tablo1="280±12", phi=0.737, bt_phi=0.4887, sigma=1800, tane=(4, 10), tau=1.490,
         alfa=[(630, 0.17), (800, 0.25), (1000, 0.39), (1250, 0.59), (2000, 0.60)]),
    dict(numune_id="COT-CF", seri="cottone-CF", malzeme="zeytin budama yongası (Olea europaea), karışık",
         rho=309.7, rho_tablo1="350±10", phi=0.674, bt_phi=0.4647, sigma=6500, tane=(1, 6.5), tau=1.631,
         alfa=[(315, 0.12), (400, 0.16), (500, 0.21), (630, 0.31), (800, 0.46),
               (1000, 0.70), (1250, 0.92), (2000, 0.70)]),
]

BEKLEYEN_BASLIK = (
    "# α eğrisi henüz okunmamış literatür numuneleri. Analiz bu dosyayı OKUMAZ.\n"
    "# Eğri iki kişi tarafından okunup alfa.csv'ye girilince satır numuneler.csv'ye taşınır ve buradan silinir.\n"
    "# Sütunlar ve kurallar numuneler.csv ile aynı. Üreten: araclar/excel_katalogdan_csv.py\n"
)


def sayi(x, basamak: int = 4) -> str:
    """Ondalık virgüllü, gereksiz sıfırsız sayı; None → boş."""
    if x is None or x == "":
        return ""
    s = f"{round(float(x), basamak):.{basamak}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.replace(".", ",")


def kuru_yogunluk(rho: float, nem: float) -> float:
    return round(rho / (1 + nem), 1)


def sayfa_satirlari(ws) -> list[dict]:
    satirlar = list(ws.iter_rows(values_only=True))
    baslik = [str(h).strip() if h is not None else "" for h in satirlar[0]]
    return [dict(zip(baslik, s)) for s in satirlar[1:] if s and s[0] is not None]


def bos_satir() -> dict:
    return {k: "" for k in NUMUNE_SUTUNLARI} | {"olcum_turu": "dik", "veri_kaynagi": "grafik"}


def not_birlestir(*parcalar) -> str:
    return " ".join(str(p).strip() for p in parcalar if p and str(p).strip())


def excel_satirlari(wb) -> tuple[list[dict], list[str]]:
    kaynaklar = {s["source_id"]: s for s in sayfa_satirlari(wb["sources"])}
    sekiller = {}
    for p in sayfa_satirlari(wb["absorption_plan"]):
        sekiller.setdefault((p["sample_id"], int(p["air_gap (mm)"] or 0)), p["figure_ref"])

    cikti, uyarilar = [], []
    for s in sayfa_satirlari(wb["samples"]):
        sid, kaynak = s["sample_id"], s["source_id"]
        if kaynak in ALINMAYAN_KAYNAKLAR or s.get("EK: CSV'ye dahil") != "yes":
            continue
        r = bos_satir()
        r.update(numune_id=sid, kaynak=KAYNAK_ADI[kaynak], doi=kaynaklar[kaynak]["doi"] or "",
                 kalinlik_mm=sayi(s["thickness"]),
                 tane_alt_mm=sayi(s["particle_size_min"]), tane_ust_mm=sayi(s["particle_size_max"]))
        sekil = sekiller.get((sid, 0), "")
        r["tablo_sekil"] = s["source_location"] + (f"; α: {sekil}" if sekil else "")
        notlar = [s["notes"]]
        rho = float(s["density"])

        if kaynak == "LASH2024":
            no = int(sid.rsplit("-", 1)[1])
            r.update(seri=f"LASH-{no:02d}", grup="A", rol=LASH_ROLLERI[no], yapi="bagli",
                     malzeme=f"kayın + 'Indian wood' yongası (mesh {s['EK: mesh_no']})",
                     baglayici="PVOH", baglayici_orani_yuzde=sayi(float(s["binder_ratio"]) * 100, 2),
                     yogunluk_kgm3=sayi(rho, 1),
                     gozeneklilik=sayi(s["porosity"]), gozeneklilik_yontem="dolayli",
                     sigma_pa_s_m2=sayi(s["sigma"], 0), sigma_yontem="olculen",
                     tortuosite=sayi(s["EK: JCA α∞"]), tortuosite_yontem="uydurulan",
                     viskoz_uzunluk_um=sayi(s["EK: JCA Λ (µm)"]), viskoz_uzunluk_yontem="uydurulan",
                     isil_uzunluk_um=sayi(s["EK: JCA Λ′ (µm)"]), isil_uzunluk_yontem="uydurulan")
            notlar.append("Yoğunluk fırın kurusu; nem düzeltmesi yok. JCA α∞, Λ, Λ′ makaledeki uydurmadan.")
            if s.get("EK: NUPSD α∞ (SHEI2026)"):
                notlar.append(f"SHEI2026 NUPSD α∞ = {sayi(s['EK: NUPSD α∞ (SHEI2026)'])} ve ölçülen "
                              f"fpeak = {s['EK: fpeak ölçülen (Hz)']} Hz (yalnızca bilgi, parametre olarak girilmedi).")
            if no == 10:
                notlar.append("Rol destek: yoğunluk şüpheli.")
        elif kaynak == "BOUB2021":
            etiket = sid.removeprefix("BOUB2021-")
            kalinlik_serisi = etiket not in BOUB_DIS_SINAMA
            r.update(seri=f"BOUB-{etiket}", grup="B", rol="destek" if kalinlik_serisi else "dis_sinama",
                     yapi="gevsek", malzeme=f"{s['species']} talaşı/yongası", baglayici="yok",
                     yogunluk_kgm3=sayi(rho, 1))
            if s["sigma"] is not None:  # PS4 redwood: JCAPL ters yöntem
                r.update(gozeneklilik=sayi(s["porosity"]), gozeneklilik_yontem="uydurulan",
                         sigma_pa_s_m2=sayi(s["sigma"], 0), sigma_yontem="uydurulan",
                         **{k: sayi(v) for k, v in BOUB_PS4_JCAPL.items()},
                         tortuosite_yontem="uydurulan", viskoz_uzunluk_yontem="uydurulan",
                         isil_uzunluk_yontem="uydurulan")
            notlar.append("Yoğunluk fırın kurusu yığın yoğunluğu; nem düzeltmesi yok."
                          " α ölçümü 50–1400 Hz: 1600 ve 2000 Hz bantları yok.")
            if kalinlik_serisi:
                notlar.append("Rol destek: kalınlık serisi.")
        elif kaynak == "KARL2012":
            no = int(sid.rsplit("-", 1)[1])
            m = re.search(r"Rutubet %([\d.,]+)", s["notes"])
            if not m:
                raise SystemExit(f"{sid}: notlarda rutubet bulunamadı")
            u = float(m.group(1).replace(",", ".")) / 100
            rho_kuru = kuru_yogunluk(rho, u)
            rho_tur = float(s["particle_density"])
            rol = "destek" if rho_kuru >= rho_tur else "dis_sinama"
            if rol != KARL_BEKLENEN_ROL[no]:
                raise SystemExit(f"{sid}: kapsam kuralı {rol} verdi, grup kararı {KARL_BEKLENEN_ROL[no]}")
            r.update(seri=f"KARL-{no:02d}", grup="B", rol=rol, yapi="preslenmis",
                     malzeme=f"{s['species']} yongası", baglayici="MDI",
                     baglayici_orani_yuzde=sayi(float(s["binder_ratio"]) * 100, 2),
                     yogunluk_kgm3=sayi(rho_kuru, 1))
            notlar.append(f"Orijinal ρ = {sayi(rho, 1)} kg/m³, nem u = %{sayi(u * 100, 2)}; "
                          f"ρ_kuru = ρ/(1+u) = {sayi(rho_kuru, 1)}. Tür yoğunluğu {sayi(rho_tur, 0)} kg/m³.")
            if rol == "destek":
                notlar.append(f"Rol destek (kapsam kuralı): ρ_kuru {sayi(rho_kuru, 1)} ≥ tür yoğunluğu "
                              f"{sayi(rho_tur, 0)}; φ ≈ 0 çıkar, araç tahmin üretemez.")
        else:
            uyarilar.append(f"{sid}: tanınmayan kaynak {kaynak}, atlandı")
            continue

        r["notlar"] = not_birlestir(*notlar, KONTROL)
        cikti.append(r)

        if kaynak == "LASH2024":
            for ana, bosluk in LASH_HAVA_BOSLUKLU:
                if ana == no:
                    h = dict(r)
                    sekil = sekiller.get((sid, bosluk), "")
                    h.update(numune_id=f"{sid}-H{bosluk}", hava_boslugu_mm=str(bosluk),
                             tablo_sekil=f"{s['source_location']}; α: {sekil}",
                             notlar=not_birlestir(f"{sid} numunesi, arkasında {bosluk} mm hava boşluğu.",
                                                  *notlar, KONTROL))
                    cikti.append(h)
    return cikti, uyarilar


def cottone_satirlari() -> tuple[list[dict], list[list[str]]]:
    numune, alfa = [], []
    for c in COTTONE_ZEYTIN:
        r = bos_satir()
        rho_kuru = kuru_yogunluk(c["rho"], COTTONE_NEM_ZEYTIN)
        r.update(numune_id=c["numune_id"], kaynak="Cottone 2023", doi="10.61782/fa.2023.1218",
                 tablo_sekil="Tablo 1, 4, 5; Şekil 8", seri=c["seri"], grup="A", rol="dis_sinama",
                 malzeme=c["malzeme"], yapi="gevsek", baglayici="yok",
                 yogunluk_kgm3=sayi(rho_kuru, 1), kalinlik_mm="40",
                 tane_alt_mm=sayi(c["tane"][0]), tane_ust_mm=sayi(c["tane"][1]),
                 gozeneklilik=sayi(c["phi"]), gozeneklilik_yontem="dolayli",
                 sigma_pa_s_m2=sayi(c["sigma"], 0), sigma_yontem="olculen")
        r["notlar"] = not_birlestir(
            f"Orijinal ρ = {sayi(c['rho'], 1)} kg/m³ (Tablo 5; Tablo 1: {c['rho_tablo1']}), "
            f"nem u = %10 (Tablo 1, zeytin); ρ_kuru = ρ/(1+u) = {sayi(rho_kuru, 1)}.",
            f"φ = {sayi(c['phi'])}: Tablo 5'teki toplam gözeneklilik; yazarlar yığın yoğunluğu / odun "
            "yoğunluğu oranından hesaplamış (dolayli).",
            f"μ-BT boşluk oranı {sayi(c['bt_phi'])} kullanılmadı: BT yalnızca merkezdeki referans hacmi "
            "ölçmüş; duvar kenarındaki daha gözenekli bölge ve yonga içi mikro gözenekler dışarıda kalmış "
            "(makale Bölüm 3.1 ve 3.2.1). Yazarlar bu yüzden Tablo 5'i kullanıyor.",
            f"Kıvrımlılık {sayi(c['tau'], 3)} BT'den gelmiyor; yazarlar ε0'dan τ = 1 − 1,6·ln(ε0) formülüyle "
            "hesaplamış (akustik α∞ değil; parametre olarak girilmedi).",
            "Tüp çapı verilmemiş; 5700 Hz üst sınırından yaklaşık 35 mm olduğu tahmin ediliyor.",
            "α: 3 numune × 3 tekrar = 9 ölçümün ortalaması.",
            "α Şekil 8'den tek okuma. Şekil 8'de 1600 Hz bandı yok; metindeki 1600 Hz tepe ifadesi şekille çelişiyor.",
            COTTONE_KONTROL)
        numune.append(r)
        alfa += [[c["numune_id"], "olcum", str(f), sayi(a)] for f, a in c["alfa"]]
    return numune, alfa


def csv_metni(satirlar: list[list[str]]) -> str:
    tampon = io.StringIO()
    csv.writer(tampon, delimiter=";", lineterminator="\r\n").writerows(satirlar)
    return tampon.getvalue()


def ana_dosya_idleri(metin: str) -> set[str]:
    satirlar = [s for s in metin.splitlines() if s.strip() and not s.lstrip().lstrip('"').startswith("#")]
    return {r["numune_id"].strip() for r in csv.DictReader(satirlar, delimiter=";")}


def cot_cam_kuru(metin: str) -> tuple[str, str | None]:
    """COT-ÇAM satırının yoğunluğunu kuru yoğunluğa çevirir; zaten çevrilmişse dokunmaz."""
    satirlar = metin.split("\r\n")
    baslik = next(s for s in satirlar if s.startswith("numune_id;"))
    sutunlar = next(csv.reader([baslik], delimiter=";"))
    for i, s in enumerate(satirlar):
        if s.startswith("COT-ÇAM;"):
            r = dict(zip(sutunlar, next(csv.reader([s], delimiter=";"))))
            if "ρ_kuru" in r["notlar"]:
                return metin, None
            rho = float(r["yogunluk_kgm3"].replace(",", "."))
            rho_kuru = kuru_yogunluk(rho, COTTONE_NEM_CAM)
            r["yogunluk_kgm3"] = sayi(rho_kuru, 1)
            r["notlar"] = not_birlestir(
                r["notlar"], f"Orijinal ρ = {sayi(rho, 1)} kg/m³, nem u = %7 (Tablo 1, çam); "
                f"ρ_kuru = ρ/(1+u) = {sayi(rho_kuru, 1)}.")
            satirlar[i] = csv_metni([[r[k] for k in sutunlar]]).removesuffix("\r\n")
            return "\r\n".join(satirlar), f"{sayi(rho, 1)} → {sayi(rho_kuru, 1)}"
    raise SystemExit("numuneler.csv'de COT-ÇAM satırı yok")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("excel", type=Path)
    ap.add_argument("--klasor", type=Path, default=KOK / "veri" / "literatur")
    a = ap.parse_args()

    wb = openpyxl.load_workbook(a.excel, data_only=True, read_only=True)
    bekleyen, uyarilar = excel_satirlari(wb)
    cottone, cottone_alfa = cottone_satirlari()

    numune_dosyasi, alfa_dosyasi = a.klasor / "numuneler.csv", a.klasor / "alfa.csv"
    ana = numune_dosyasi.read_text(encoding="utf-8-sig", newline="")
    ana, cot_cam = cot_cam_kuru(ana)
    mevcut = ana_dosya_idleri(ana)

    eklenecek = [r for r in cottone if r["numune_id"] not in mevcut]
    eklenen_idler = {r["numune_id"] for r in eklenecek}
    if eklenecek:
        ana = ana.rstrip("\r\n") + "\r\n" + csv_metni([[r[k] for k in NUMUNE_SUTUNLARI] for r in eklenecek])
    numune_dosyasi.write_text(ana, encoding="utf-8-sig", newline="")

    alfa_ek = [x for x in cottone_alfa if x[0] in eklenen_idler]
    if alfa_ek:
        alfa_metni = alfa_dosyasi.read_text(encoding="utf-8-sig", newline="").rstrip("\r\n") + "\r\n" + csv_metni(alfa_ek)
        alfa_dosyasi.write_text(alfa_metni, encoding="utf-8-sig", newline="")

    bekleyen = [r for r in bekleyen if r["numune_id"] not in mevcut]
    (a.klasor / "numuneler_bekleyen.csv").write_text(
        BEKLEYEN_BASLIK.replace("\n", "\r\n")
        + csv_metni([list(NUMUNE_SUTUNLARI)] + [[r[k] for k in NUMUNE_SUTUNLARI] for r in bekleyen]),
        encoding="utf-8-sig", newline="")

    print(f"COT-ÇAM yoğunluğu: {cot_cam or 'zaten kuru, değişmedi'}")
    print(f"numuneler.csv'ye eklenen: {sorted(eklenen_idler) or 'yok'} ({len(alfa_ek)} α satırı)")
    print(f"numuneler_bekleyen.csv: {len(bekleyen)} satır")
    for u in uyarilar:
        print("UYARI:", u)


if __name__ == "__main__":
    main()
