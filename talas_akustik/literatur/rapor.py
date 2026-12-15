"""Literatür tabanlı analizin tek komutla çalıştırılması ve raporlanması.

    python -m talas_akustik.literatur [numuneler.csv alfa.csv] [--cikti klasor]

Çıktılar (veri/sonuclar/literatur/):
    rapor.md            — bütün aşamaların sonuçları, önceden yazılmış kurallarla
    senaryolar.csv      — hedef panel senaryoları, ANA sonuç (iç sınama hatası): ᾱ aralığı,
                          olasılıklar, kırpma, maliyet
    senaryolar_duyarlilik.csv — aynı senaryolar, üç model hatası kipi yan yana
    sinama_<model>.png  — sınama numunelerinde ölçüm ↔ tahmin
Ayrıca, bir model seçildiyse veri/model.json (git'te izlenir): simülasyon ve teknik
föyün kullandığı seçilmiş model ve parametreleri (hedef.KayitliModel).
"""

import csv
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from talas_akustik.literatur import analiz as A  # noqa: E402
from talas_akustik.literatur import dogrulama as DG  # noqa: E402
from talas_akustik.literatur import hedef as H  # noqa: E402
from talas_akustik.literatur import katalog as KT  # noqa: E402
from talas_akustik.literatur import maliyet as ML  # noqa: E402
from talas_akustik.literatur import modeller as M  # noqa: E402

CIKTI = Path(__file__).resolve().parents[2] / "veri" / "sonuclar" / "literatur"

# veri/receteler.json'daki S1–S3 (t 20 mm, d 1,5 mm, D 30 mm, %20 sitrik asit; yalnızca yoğunluk farklı)
REFERANS_SENARYOLAR = {"S1": 320.0, "S2": 240.0, "S3": 400.0}
HATA_KIPI_ACIKLAMASI = (
    "Ana sonuçta iç sınama hatası kullanılmıştır, çünkü kalibrasyon kapsamına giren bağımsız dış sınama "
    "verisi yoktur; bu hata aynı kaynaktan geldiği için belirsizliği küçük gösterebilir; 'temkinli' sütun "
    "farklı malzemelere aktarım belirsizliğini gösterir; 'dis' kipi tahmini sistematik kaydırdığı için "
    "yalnızca duyarlılık sonucudur.")


def _f(x, b=3):
    return "—" if x is None else f"{x:.{b}f}".replace(".", ",")


def _iyelik(n: int) -> str:
    """Sayıya 3. tekil iyelik eki: 36'sı, 40'ı, 8'i, 0'ı, 100'ü."""
    birler = {0: "", 1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u"}
    onlar = {1: "u", 2: "si", 3: "u", 4: "ı", 5: "si", 6: "ı", 7: "i", 8: "i", 9: "ı"}
    if n == 0:
        ek = "ı"
    elif n % 10:
        ek = birler[n % 10]
    elif n % 100:
        ek = onlar[(n // 10) % 10]
    elif n % 1000:
        ek = "ü"
    else:
        ek = "i"
    return f"{n}'{ek}"


def _senaryo_anahtari(g) -> tuple:
    return (g.yogunluk, g.kalinlik * 1000, g.tane_boyutu * 1000, g.hava_boslugu * 1000, g.baglayici_orani * 100)


def _kapsam_sutunlari(x) -> list:
    """CSV: phi, sigma, kapsam, kapsam_disarida."""
    k = x.kapsam
    if not k:
        return ["", "", "", ""]
    return [round(k["phi"], 4), round(k["sigma"]), k["durum"], "+".join(k["disarida"])]


def _phi_sigma(x) -> tuple[str, str]:
    return (_f(x.kapsam["phi"]), f"{x.kapsam['sigma']:.0f}") if x.kapsam else ("—", "—")


def _kapsam_ozeti(model: H.KayitliModel) -> list[str]:
    k = model.kapsam
    if not k:
        return []
    r = k["recete"]
    s = ["\n**Kapsam** (yalnızca etiket; hesaba girmez). Reçete kapsamı, kalibrasyon numunelerinden "
         f"({len(k['numuneler'])}): yoğunluk {r['yogunluk'][0]:.1f}–{r['yogunluk'][1]:.1f} kg/m³, "
         f"kalınlık {r['kalinlik'][0]*1000:.0f}–{r['kalinlik'][1]*1000:.0f} mm, "
         f"tane boyu {_f(r['tane_boyutu'][0]*1000, 2)}–{_f(r['tane_boyutu'][1]*1000, 2)} mm, "
         f"hava boşluğu {r['hava_boslugu'][0]*1000:.0f}–{r['hava_boslugu'][1]*1000:.0f} mm."]
    if k.get("model") and model.kod in H.MODEL_KAPSAMLI:
        m = k["model"]
        s.append(f"Model kapsamı ({model.kod}; {m['kaynak']}): φ {_f(m['phi'][0])}–{_f(m['phi'][1])}, "
                 f"σ {m['sigma'][0]:.0f}–{m['sigma'][1]:.0f} Pa·s/m². Pay yok; aralık birebir.")
    else:
        s.append(f"Model kapsamı: {model.kod} için tanımlı değil (yalnızca M4); yalnızca reçete kapsamı uygulanır.")
    return s


MALZEME_KOSULLARI = (
    "Bağlı, tanecikli levha; gevşek dolgu ve lifli malzemeler kapsam dışı (dış sınama: Boubel).",
    "Organik, hafif bağlayıcı; mineral bağlayıcılar (çimento vb.) kapsam dışı.",
    "Kalınlık boyunca yaklaşık homojen yoğunluk; yüzeyi yoğunlaşmış ya da içinde yoğun ara katman bulunan levhalarda "
    "tahmin güvenilmez olabilir (Pépin 300 grubu ve yapıştırıcı hattı).",
    "Yassı parçacıklarda tane boyu olarak en küçük boyut (genişlik) kullanılmalı (Pépin: genişlik ile "
    "uzunluk-genişlik geometrik ortalaması karşılaştırması).",
    "σ tane boyundan Kozeny-Carman ile hesaplanır; bağlayıcı veya presleme σ'yı belirliyorsa tahmin güvenilmezdir. "
    "Ölçülmüş φ ve σ varsa ölçülen kip tercih edilmeli.",
)
GECERLILIK_NOTU = ("Model, ortalama yutma (ᾱ) ve hedef kararı için kullanılabilir. Frekansa göre ayrıntılı tasarım "
                   "(hangi bantta ne kadar yutar) için bağımsız doğrulamada güvenilir bulunmamıştır.")
IC_ROLLER = ("ic_sinama_1", "ic_sinama_2")


def _belirleyenler(degerler: dict, hedef: float) -> str:
    """Sınır değerini veren numune(ler); çoksa ilk üçü ve kalan sayısı."""
    ad = sorted(i for i, v in degerler.items() if np.isclose(v, hedef, rtol=1e-9, atol=0))
    return ", ".join(ad) if len(ad) <= 3 else f"{', '.join(ad[:3])} ve {len(ad) - 3} numune daha"


def _ort_fark(h) -> float:
    """ᾱ (500–2000 Hz) farkı, tahmin − ölçüm."""
    s = (h.frekanslar >= 500) & (h.frekanslar <= 2000)
    return float(np.mean(h.tahmin[s]) - np.mean(h.olcum[s]))


def _fark_ozeti(farklar: list[float]) -> str:
    if not farklar:
        return "—"
    return (f"ort. mutlak fark {_f(float(np.mean(np.abs(farklar))))}; fark {_f(min(farklar))} … {_f(max(farklar))} "
            f"(n = {len(farklar)})")


def _gecerlilik_bolumu(katalog: dict, secim, model: H.KayitliModel, dogrulamalar: dict) -> list[str]:
    """Geçerlilik aralığı: sayısal sınırlar (model.json → kapsam), malzeme koşulları, beklenen hata, istisnalar."""
    s = ["\n## 4. Geçerlilik aralığı\n"]
    k = model.kapsam or {}
    if k.get("recete"):
        kal = [katalog[i] for i in k.get("numuneler", []) if i in katalog]
        r = k["recete"]
        s += ["### Sayısal sınırlar\n",
              f"Değerler `model.json` → `kapsam` alanından ({len(kal)} kalibrasyon numunesi); sınır birebir, pay yok.\n",
              "| Değişken | Alt sınır | Belirleyen | Üst sınır | Belirleyen | Not |", "|---|---|---|---|---|---|"]
        kaynak_say = {}
        for n in kal:
            kaynak_say[n.kaynak] = kaynak_say.get(n.kaynak, 0) + 1
        for a, ad, carpan, bas in (("yogunluk", "Yoğunluk (kg/m³)", 1, 1), ("kalinlik", "Kalınlık (mm)", 1000, 0),
                                   ("tane_boyutu", "Tane boyu (mm)", 1000, 2), ("hava_boslugu", "Hava boşluğu (mm)", 1000, 0)):
            d = {n.numune_id: getattr(n, a) for n in kal}
            not_ = ""
            if a == "yogunluk" and kaynak_say:
                ana = max(kaynak_say, key=kaynak_say.get)
                ana_min = min(n.yogunluk for n in kal if n.kaynak == ana)
                alttakiler = sorted(n.numune_id for n in kal if n.yogunluk < ana_min)
                if alttakiler:
                    not_ = (f"Alt sınır {'tek numuneden' if len(alttakiler) == 1 else f'{len(alttakiler)} numuneden'} "
                            f"({', '.join(alttakiler)}); kalibrasyon verisinin çoğu {_f(ana_min, 1)}–{_f(r[a][1], 1)} "
                            "kg/m³ aralığında")
            s.append(f"| {ad} | {_f(r[a][0] * carpan, bas)} | {_belirleyenler(d, r[a][0])} | {_f(r[a][1] * carpan, bas)} | "
                     f"{_belirleyenler(d, r[a][1])} | {not_} |")
        m = k.get("model")
        if m and model.kod in H.MODEL_KAPSAMLI:
            tanim = M.MODELLER[model.kod]
            ara = {n.numune_id: M.ara_degerler(n, tanim, model.params, "recete") for n in kal}
            phi = {i: v[0] for i, v in ara.items()}
            sig = {i: v[1] for i, v in ara.items()}
            s.append(f"| φ ({model.kod}, tariften) | {_f(m['phi'][0])} | {_belirleyenler(phi, m['phi'][0])} | "
                     f"{_f(m['phi'][1])} | {_belirleyenler(phi, m['phi'][1])} | {m['kaynak']} |")
            s.append(f"| σ (Pa·s/m², tariften) | {m['sigma'][0]:.0f} | {_belirleyenler(sig, m['sigma'][0])} | "
                     f"{m['sigma'][1]:.0f} | {_belirleyenler(sig, m['sigma'][1])} | Kozeny-Carman |")
    s += ["\n### Malzeme koşulları\n"] + [f"- {x}" for x in MALZEME_KOSULLARI]

    # Beklenen hata: ᾱ ve bant bazında eğri ayrı satır
    ms = secim.sonuclar.get(model.kod)
    hatalar = [h for h in (ms.hatalar if ms else []) if np.isfinite(h.mae)]
    ic = [_ort_fark(h) for h in hatalar if h.rol in IC_ROLLER]
    dis = [_ort_fark(h) for h in hatalar if h.rol == "dis_sinama"]
    s += ["\n### Beklenen hata\n",
          "| Ölçüt | İç sınama | " + " | ".join(f"Bağımsız doğrulama ({DG.KAYITLAR[a]['kaynak']}, kapsam içi, "
                                               f"{DG.ANA_DURUM})" for a in dogrulamalar)
          + (" | " if dogrulamalar else "") + "Dış sınama |",
          "|---|---|" + "---|" * len(dogrulamalar) + "---|"]
    s.append("| ᾱ (500–2000 Hz ortalaması) | " + _fark_ozeti(ic) + " | "
             + "".join(_fark_ozeti([r.fark for r in DG.ana_test(v)]) + " | " for v in dogrulamalar.values())
             + _fark_ozeti(dis) + " |")
    s.append("| Bant bazında eğri (250–2000 Hz MAE) | "
             + (_f(model.ic_mae) if model.ic_mae is not None else "—") + " | "
             + "".join(_f(DG.grup_ozeti(v)[DG.GRUPLAR[0]]["mae"]) + " | " if DG.ana_test(v) else "— | "
                       for v in dogrulamalar.values())
             + (_f(model.dis_mae) if model.dis_mae is not None else "—") + " |")
    s.append(f"\nKaynaklar: ᾱ farkları seçilen modelin ({model.kod}) sınama sonuçlarından ve bağımsız doğrulama "
             "sonucundan hesaplandı; bant MAE'leri iç ve dış sınama için `model.json` (ic_mae, dis_mae), bağımsız "
             "doğrulama için ana test ortalaması.")
    s.append("\n" + GECERLILIK_NOTU)

    # Bilinen istisnalar: iç sınamada seçilen model M0'dan kötü
    s.append("\n### Bilinen istisnalar\n")
    m0 = secim.sonuclar.get("M0")
    if not ms or not m0:
        s.append("M0 sonucu olmadığı için karşılaştırılamadı.")
        return s
    m0_mae = {h.numune_id: h.mae for h in m0.hatalar if h.rol in IC_ROLLER}
    kotu = [(h, m0_mae[h.numune_id]) for h in hatalar
            if h.rol in IC_ROLLER and h.numune_id in m0_mae and h.mae > m0_mae[h.numune_id]]
    if not kotu:
        s.append(f"İç sınamada seçilen modelin ({model.kod}) ortalama eğriden (M0) kötü olduğu numune yok.")
        return s
    s += [f"İç sınamada seçilen modelin ({model.kod}) ortalama eğriden (M0) daha kötü olduğu numuneler "
          "(250–2000 Hz MAE):\n",
          f"| Numune | Rol | MAE {model.kod} | MAE M0 |", "|---|---|---|---|"]
    s += [f"| {h.numune_id} | {h.rol} | {_f(h.mae)} | {_f(m)} |" for h, m in sorted(kotu, key=lambda x: x[0].numune_id)]
    return s


def _kip_karsilastirmasi(kipli) -> list[str]:
    """S1–S3 için üç hata kipi yan yana."""
    s = ["\n### Model hatası kipleri: S1–S3 (t 20 mm, d 1,5 mm, D 30 mm, %20 sitrik asit)\n",
         HATA_KIPI_ACIKLAMASI + "\n",
         "| Senaryo | Kip | Hata kaynağı | ᾱ P50 | P5–P95 | P(ᾱ≥0,50) | 1'de kırpılan | Kırpmadan P50 | φ | σ | Kapsam |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    bulunan = 0
    for ad, rho in REFERANS_SENARYOLAR.items():
        for k in kipli:
            g = k[H.ANA_KIP].girdi
            if (g.yogunluk, g.kalinlik, g.tane_boyutu, g.hava_boslugu, g.baglayici_orani) == (rho, 0.020, 0.0015, 0.030, 0.20):
                bulunan += 1
                for kip in H.HATA_KIPLERI:
                    x = k[kip]
                    a = x.ort_p5_p50_p95_toplam
                    s.append(f"| {ad} ({rho:.0f} kg/m³) | {kip}{' (ana)' if kip == H.ANA_KIP else ''} | "
                             f"{x.model_hatasi_kaynagi} | {_f(a[1])} | {_f(a[0])}–{_f(a[2])} | {_f(x.p_akustik)} | "
                             f"%{100 * x.kirpilan_oran:.0f} | {_f(x.ort_ham_p50_p95[0])} | "
                             f"{' | '.join(_phi_sigma(x))} | {H.kapsam_metni(x.kapsam)} |")
    if not bulunan:
        return []
    s.append("\nÜç kipin tamamı (108 senaryo) `senaryolar_duyarlilik.csv` dosyasında.")
    return s


def sinama_grafigi(ms, dosya: Path, en_fazla: int = 6):
    hatalar = [h for h in ms.hatalar if h.rol != "kalibrasyon" and np.isfinite(h.mae)][:en_fazla]
    if not hatalar:
        return None
    fig, eksenler = plt.subplots(1, len(hatalar), figsize=(3.2 * len(hatalar), 3), dpi=130, squeeze=False)
    for ax, h in zip(eksenler[0], hatalar):
        ax.plot(h.frekanslar, h.olcum, "o--", color="#666666", ms=3, label="ölçüm")
        ax.plot(h.frekanslar, h.tahmin, "-", color="#257de0", label="tahmin")
        ax.set_xscale("log")
        ax.set_ylim(0, 1)
        ax.set_title(f"{h.numune_id}\n{h.rol} · MAE {h.mae:.3f}", fontsize=8)
        ax.tick_params(labelsize=7)
    eksenler[0][0].legend(fontsize=7, frameon=False)
    fig.suptitle(f"{ms.kalibrasyon.model}: {M.MODELLER[ms.kalibrasyon.model].ad}", fontsize=9)
    fig.tight_layout()
    fig.savefig(dosya)
    plt.close(fig)
    return dosya


def calistir(numune_dosyasi=KT.KATALOG_KLASORU / "numuneler.csv", alfa_dosyasi=KT.KATALOG_KLASORU / "alfa.csv",
             cikti: Path = CIKTI, maliyet_dosyasi=ML.MALIYET_DOSYASI, n_mc: int = 300,
             model_dosyasi: Path = H.MODEL_DOSYASI) -> Path:
    cikti = Path(cikti)
    cikti.mkdir(parents=True, exist_ok=True)
    katalog = KT.katalog_oku(Path(numune_dosyasi), Path(alfa_dosyasi))
    # Katalog okunduktan sonra önceki çalıştırmanın çıktıları silinir: bu çalıştırma
    # senaryo veya grafik üretmezse eski dosyalar yeni sonuç sanılmasın.
    for eski in (cikti / "rapor.md", cikti / "senaryolar.csv", cikti / "senaryolar_duyarlilik.csv",
                 *cikti.glob("sinama_M*.png")):
        eski.unlink(missing_ok=True)
    s = [f"# Literatür tabanlı akustik tahmin — analiz raporu",
         f"*Oluşturulma: {datetime.now():%d.%m.%Y %H:%M} · Sonuçlar ölçüm değil, literatür verisiyle "
         "kalibre edilmiş modellerden elde edilen mühendislik tahminleridir.*\n"]

    # Aşama 1: katalog
    s.append("## 1. Katalog\n")
    s.append("| Rol | Numune | Kaynaklar |")
    s.append("|---|---|---|")
    for rol in KT.ROLLER:
        ns = KT.role_gore(katalog, rol)
        if ns:
            s.append(f"| {rol} | {len(ns)} | {', '.join(sorted({n.kaynak for n in ns}))} |")
    kal_kaynak = {n.kaynak for n in KT.role_gore(katalog, "kalibrasyon")}
    if not kal_kaynak:
        s.append("\n> ⚠ Katalogda kalibrasyon numunesi yok; modeller ayarlanamaz.")
    elif len(kal_kaynak) == 1:
        s.append("\n> ⚠ Kalibrasyon tek kaynaktan; kaynaklar arası genelleme yalnızca dış sınamayla görülebilir.")

    # Aşama 2: uygulama testi
    s.append("\n## 2. Kod (uygulama) testi — makaledeki JCA eğrisini yeniden üretme\n")
    testler = [(n.numune_id, M.uygulama_testi(n)) for n in katalog.values()]
    testler = [(i, m) for i, m in testler if m is not None]
    if testler:
        for i, m in testler:
            durum = "GEÇTİ" if m < 0.03 else "KALDI — kodu veya okunan veriyi kontrol edin"
            s.append(f"- {i}: MAE {_f(m)} → {durum}")
    else:
        s.append("Katalogda JCA parametreleri ve makalenin model eğrisi (egri=model_jca) birlikte olan numune yok.")

    # Aşama 5–7
    secim = A.tum_modelleri_calistir(katalog)
    s.append("\n## 3. Kalibrasyon ve sınama\n")
    s.append("| Model | K | ρ_p (kg/m³) | Kalibrasyon MAE | İç sınama 1 | İç sınama 2 | Dış sınama (aktarım) | Yanlılık (dış) |")
    s.append("|---|---|---|---|---|---|---|---|")
    for kod, ms in secim.sonuclar.items():
        o = ms.ozetler
        p = ms.kalibrasyon.params
        g = lambda r: _f(o[r].mae) if r in o else "—"  # noqa: E731
        s.append(f"| {kod} {M.MODELLER[kod].ad} | {_f(p.get('K'), 0)} | {_f(p.get('rho_p'), 0)} | {g('kalibrasyon')} | "
                 f"{g('ic_sinama_1')} | {g('ic_sinama_2')} | {g('dis_sinama')} | "
                 f"{_f(o['dis_sinama'].yanlilik) if 'dis_sinama' in o else '—'} |")
    s.append(f"\n**Model seçimi (yalnızca iç sınama):** {secim.gerekce}")
    if secim.m0_gecildi is not None:
        s.append(f"\nSeçilen model ortalama eğriyi (M0) {'geçti' if secim.m0_gecildi else '**GEÇEMEDİ**'}.")

    if secim.secilen:
        ms = secim.sonuclar[secim.secilen]
        s.append("\n### Frekans gruplarına göre MAE (seçilen model)\n")
        s.append("| Rol | " + " | ".join(A.BANT_GRUPLARI) + " |")
        s.append("|---|" + "---|" * len(A.BANT_GRUPLARI))
        for r, o in ms.ozetler.items():
            s.append(f"| {r} | " + " | ".join(_f(o.bantlar.get(b)) for b in A.BANT_GRUPLARI) + " |")
        if ms.olculen_kip_ozetleri:
            s.append("\n### Tanı: φ ve σ ölçülmüş değerlerle verilseydi (akustik model hatası ↔ Kozeny-Carman hatası)\n")
            for r, o in ms.olculen_kip_ozetleri.items():
                s.append(f"- {r}: MAE {_f(o.mae)} (reçeteden: {_f(ms.ozetler[r].mae) if r in ms.ozetler else '—'})")
        if ms.loso:
            Ks = [c["K"] for c in ms.loso]
            satir = (f"\n**Parametre belirsizliği (seri dışarıda bırakma, {len(ms.loso)} tekrar):** "
                     f"K {_f(min(Ks), 0)}–{_f(max(Ks), 0)}")
            if "rho_p" in ms.loso[0]:
                rs = [c["rho_p"] for c in ms.loso]
                satir += f"; ρ_p {min(rs):.0f}–{max(rs):.0f} kg/m³"
            s.append(satir)
        if ms.kalibrasyon.iliskiler:
            il = ms.kalibrasyon.iliskiler
            s.append(f"\nM4 ilişkileri: c_t={_f(il.c_t, 2)}, s={_f(il.s, 2)}, r={_f(il.r, 2)} "
                     f"({il.n} numuneden; geçerlilik φ {_f(il.phi_araligi[0], 2)}–{_f(il.phi_araligi[1], 2)}, "
                     f"σ {il.sigma_araligi[0]:.0f}–{il.sigma_araligi[1]:.0f}).")
        grafik = sinama_grafigi(ms, cikti / f"sinama_{secim.secilen}.png")
        if grafik:
            s.append(f"\n![Sınama]({grafik.name})")
    for u in secim.uyarilar:
        s.append(f"\n> ⚠ {u}")

    kayitli = None
    if secim.secilen and secim.secilen != "M0":
        # Doğrulama numuneleri sayılmaz: eklenmeleri model.json'u değiştirmemeli.
        kayitli = H.KayitliModel.secimden(
            secim, numune_sayisi=sum(1 for n in katalog.values() if n.rol != "dogrulama"))
        kayitli.json_yaz(model_dosyasi)
    dogrulamalar = DG.kayitlari_degerlendir(katalog, Path(numune_dosyasi).parent / "dogrulama")
    if kayitli:
        # Geçerlilik aralığı: sınırlar ve hatalar yazılan model.json'dan okunur.
        s += _gecerlilik_bolumu(katalog, secim, H.KayitliModel.json_oku(model_dosyasi), dogrulamalar)

    # Aşama 8–10
    kapsam_sayisi = None
    if kayitli:
        mg = ML.maliyet_girdilerini_oku(Path(maliyet_dosyasi)) if Path(maliyet_dosyasi).exists() else None
        kipli = H.senaryo_kipleri(secim, n=n_mc, maliyet_girdileri=mg)
        sen = H.sirala([k[H.ANA_KIP] for k in kipli])
        if sen and all(x.kapsam for x in sen):
            kapsam_sayisi = (sum(x.kapsam["durum"] == "kapsam_ici" for x in sen), len(sen))
        with open(cikti / "senaryolar.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["yogunluk_kgm3", "kalinlik_mm", "tane_mm", "hava_boslugu_mm", "baglayici_yuzde",
                        "alfa_ort_p5", "alfa_ort_p50", "alfa_ort_p95", "p_akustik",
                        "kirpilan_oran", "alfa_ort_kirpmasiz_p50", "alfa_ort_kirpmasiz_p95",
                        "maliyet_p5", "maliyet_p50", "maliyet_p95", "p_maliyet", "p_birlikte", "indeks",
                        "phi", "sigma", "kapsam", "kapsam_disarida"])
            for x in sen:
                g = x.girdi
                w.writerow([*_senaryo_anahtari(g), *[round(v, 3) for v in x.ort_p5_p50_p95_toplam],
                            round(x.p_akustik, 3), round(x.kirpilan_oran, 3), *[round(v, 3) for v in x.ort_ham_p50_p95],
                            *([round(v, 1) for v in x.maliyet_p5_p50_p95] if x.maliyet_p5_p50_p95 else ["", "", ""]),
                            "" if x.p_maliyet is None else round(x.p_maliyet, 3),
                            "" if x.p_birlikte is None else round(x.p_birlikte, 3),
                            "" if x.indeks is None else round(x.indeks, 2), *_kapsam_sutunlari(x)])
        with open(cikti / "senaryolar_duyarlilik.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["yogunluk_kgm3", "kalinlik_mm", "tane_mm", "hava_boslugu_mm", "baglayici_yuzde"]
                       + [f"{k}_{c}" for k in H.HATA_KIPLERI
                          for c in ("alfa_ort_p50", "alfa_ort_p5", "alfa_ort_p95", "p_akustik", "kirpilan_oran")]
                       + ["phi", "sigma", "kapsam", "kapsam_disarida"])
            for k in kipli:
                satir = list(_senaryo_anahtari(k[H.ANA_KIP].girdi))
                for kip in H.HATA_KIPLERI:
                    x = k[kip]
                    a = x.ort_p5_p50_p95_toplam
                    satir += [round(a[1], 3), round(a[0], 3), round(a[2], 3), round(x.p_akustik, 3), round(x.kirpilan_oran, 3)]
                w.writerow(satir + _kapsam_sutunlari(k[H.ANA_KIP]))
        s.append(f"\n## 5. Hedef panel senaryoları ({len(sen)} senaryo, model {secim.secilen})\n")
        if sen:
            s.append(f"**Ana sonuç: model hatası kipi \"{H.ANA_KIP}\"** ({sen[0].model_hatasi_kaynagi}). "
                     "ᾱ: 500–2000 Hz yedi bandın eşit ağırlıklı ortalaması; model hatası ᾱ'dan çıkarılır, "
                     "sonra [0, 1] aralığına kırpılır.")
            s += _kapsam_ozeti(kayitli)
            if mg:
                s.append(f"Maliyet fiyat tarihi: {mg.tarih}; hedef {mg.hedef_tl_m2:.0f} TL/m².\n")
            temkinli = {_senaryo_anahtari(k[H.ANA_KIP].girdi): k.get("temkinli") for k in kipli}
            s.append("\n| ρ | t (mm) | d (mm) | D (mm) | b (%) | ᾱ P5–P50–P95 | P(ᾱ≥0,50) | P temkinli (bilgi) | "
                     "Maliyet P50 (TL/m²) | P(birlikte) | Kapsam |")
            s.append("|---|---|---|---|---|---|---|---|---|---|---|")
            for x in sen[:12]:
                g = x.girdi
                a = x.ort_p5_p50_p95_toplam
                tk = temkinli.get(_senaryo_anahtari(g))
                s.append(f"| {g.yogunluk:.0f} | {g.kalinlik*1000:.0f} | {_f(g.tane_boyutu*1000, 1)} | {g.hava_boslugu*1000:.0f} | "
                         f"{g.baglayici_orani*100:.0f} | {_f(a[0], 2)}–{_f(a[1], 2)}–{_f(a[2], 2)} | {_f(x.p_akustik, 2)} | "
                         f"{_f(tk.p_akustik, 2) if tk else '—'} | "
                         f"{_f(x.maliyet_p5_p50_p95[1], 0) if x.maliyet_p5_p50_p95 else '—'} | {_f(x.p_birlikte, 2)} | "
                         f"{H.kapsam_metni(x.kapsam)} |")
            s.append("\nSıralama yalnızca ana sonuca göredir; temkinli kip eleme ölçütü değildir, bilgi içindir.")
            s.append("\nİlk 12 senaryo gösterildi; tamamı `senaryolar.csv` dosyasında.")
            s += _kip_karsilastirmasi(kipli)
        if mg:
            ref = M.PanelGirdisi(320, 0.020, 0.0015, 0.030, "sitrik_asit", 0.20)
            s.append("\n### Maliyet tornado (320 kg/m³, 20 mm, %20 sitrik asit)\n")
            for ad, lo, hi, fark in ML.tornado(mg, "sitrik_asit", ref.yogunluk, ref.kalinlik, ref.baglayici_orani):
                s.append(f"- {ad}: {lo:.0f}–{hi:.0f} TL/m² (fark {fark:.0f})")

    s.append("\n## 6. Sınırlılıklar\n")
    if kapsam_sayisi is not None:
        s.append(f"- {kapsam_sayisi[1]} senaryodan {_iyelik(kapsam_sayisi[0])} kapsam içinde; diğerleri ekstrapolasyondur "
                 "(kapsam tanımı §4'te).")
    s.append("- Preslenmiş, sitrik asitli odun talaşı için doğrudan ölçüm yoktur; tahminler aktarım hatasını taşır.")
    s.append("- Bağlayıcının gözenekleri kapatma etkisi modelde yalnızca katı hacmi olarak vardır; oran etkisi zayıf görünür.")
    s.append("- Kozeny-Carman'da d, elek boyutundan türetilen temsilî boyuttur; yassı tanelerde akışı belirleyen boyut daha küçüktür.")
    s.append("- Presleme ile parçacık yoğunluğunun artması ayrı modellenmemiştir; ρ_p ayarı bunu yalnızca kalibrasyon aralığında karşılar.")
    madde = DG.sinirlilik_maddesi(dogrulamalar)
    if madde:
        s.append(f"- {madde}")
        s.append("- Model Lashgari benzeri bağlı levhalarda doğrulanmıştır. Farklı malzemelere aktarımda hata ≈ 0,2'dir "
                 "(dış sınama MAE).")
    else:
        s.append("- Kalibrasyon kapsamına giren bağımsız dış sınama verisi yoktur; model Lashgari benzeri bağlı "
                 "levhalarda doğrulanmıştır. Farklı malzemelere aktarımda hata ≈ 0,2'dir (dış sınama MAE).")
    s.append("- Kapsam tanımı (yoğunluk, kalınlık, tane boyu) malzeme biçimini (bağlı levha / gevşek dolgu) içermez.")
    if dogrulamalar:
        s.append("\n## 7. Bağımsız doğrulama\n")
        for ad, sonuc in dogrulamalar.items():
            s += DG.rapor_bolumu(ad, sonuc)
    (cikti / "rapor.md").write_text("\n".join(s) + "\n", encoding="utf-8")
    return cikti / "rapor.md"
