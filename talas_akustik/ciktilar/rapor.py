"""Raporlama (Şekil 1: "Raporlama: tahmin hatası ve hedef kontrolü").

İki parça:
  proje_durumu()   → reçeteler, ölçümler, kalibrasyon, doğrulama ve kör tahmin
                     kayıtlarını tek bir ProjeDurumu nesnesinde toplar.
                     Eksik veri hata DEĞİLDİR: neyin eksik olduğu "not" olarak
                     yazılır; böylece proje her aşamada raporlanabilir.
  markdown_rapor() → ProjeDurumu'nu rapora yapıştırılabilir Markdown metnine çevirir.

Web arayüzü bu modülü çağırır; kendisi hesap yapmaz.
"""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from talas_akustik import sabitler
from talas_akustik.ciktilar.hedef_kontrolu import HedefKontrolu, hedef_kontrolu
from talas_akustik.girdiler import recete_deposu
from talas_akustik.girdiler.dogrulayici import GecersizGirdiHatasi
from talas_akustik.kalibrasyon import KalibrasyonSonucu, KalibrasyonVerisi, dogrula, k_ayarla
from talas_akustik.kayit import olcum_kaydi, tahmin_kaydi
from talas_akustik.kayit.olcum_kaydi import OlcumOzeti, OlcumVeriHatasi
from talas_akustik.akustik.tahmin import MODELLER
from talas_akustik.kalibrasyon.ters_sigma import egilim_kontrolu


@dataclass
class ProjeDurumu:
    receteler: dict = field(default_factory=dict)            # ad → Recete
    recete_hatalari: list = field(default_factory=list)
    olcumler: dict = field(default_factory=dict)             # (ad, koşul) → OlcumOzeti
    olcum_hatalari: list = field(default_factory=list)
    olculen_hedefler: list = field(default_factory=list)     # [(ad, koşul, HedefKontrolu)]
    kalibrasyon: KalibrasyonSonucu | None = None
    kalibrasyon_notu: str = ""
    dogrulamalar: dict = field(default_factory=dict)         # kör tahmin K'sı → DogrulamaSonucu
    dogrulama_notu: str = ""
    kor_kayitlari: list = field(default_factory=list)        # kayitlari_listele çıktısı
    kor_sirasi: dict = field(default_factory=dict)           # ad → True/False (kör tahmin ölçümden önce mi)
    # Doğruluk ekleri: model karşılaştırması ve yoğunluk eğilimi kontrolü
    model_karsilastirmasi: dict = field(default_factory=dict)  # model → {"kalibrasyon", "dogrulama"}
    egilim: object | None = None                               # (EgilimKontrolu, EtkinSigma, EtkinSigma)

    @property
    def dogrulama(self):
        """Grafik için birincil doğrulama: başlangıç K'lı kör tahminle."""
        return self.dogrulamalar.get(sabitler.K_BASLANGIC)


def proje_durumu(recete_dosyasi: Path = recete_deposu.RECETE_DOSYASI,
                 olcum_klasoru: Path = olcum_kaydi.OLCUM_KLASORU,
                 tahmin_klasoru: Path = tahmin_kaydi.TAHMIN_KLASORU) -> ProjeDurumu:
    d = ProjeDurumu()

    # --- Reçeteler ---
    for ad in recete_deposu.ham_receteler(recete_dosyasi):
        try:
            d.receteler[ad], _ = recete_deposu.recete_getir(ad, recete_dosyasi)
        except (GecersizGirdiHatasi, recete_deposu.ReceteDepoHatasi) as e:
            d.recete_hatalari.append(f"{ad}: {e}")

    # --- Kör tahmin kayıtları ---
    d.kor_kayitlari = tahmin_kaydi.kayitlari_listele(tahmin_klasoru, tur="kor")

    # --- Ölçümler ---
    numune_dosyasi = Path(olcum_klasoru) / "numuneler.csv"
    alfa_dosyasi = Path(olcum_klasoru) / "alfa_olcumleri.csv"
    try:
        ciftler = olcum_kaydi.mevcut_olcumler(alfa_dosyasi)
    except OlcumVeriHatasi as e:
        ciftler = []
        d.olcum_hatalari.append(str(e))
    for ad, kosul in ciftler:
        try:
            oz = olcum_kaydi.olcum_ozeti(ad, kosul, numune_dosyasi, alfa_dosyasi)
        except OlcumVeriHatasi as e:
            d.olcum_hatalari.append(f"{ad} Koşul {kosul}: {e}")
            continue
        d.olcumler[(ad, kosul)] = oz
        try:
            hk = hedef_kontrolu(oz.frekanslar, oz.ortalama, resmi_kosul=(kosul == 2))
            d.olculen_hedefler.append((ad, kosul, hk))
        except ValueError as e:
            d.olcum_hatalari.append(f"{ad} Koşul {kosul}: hedef kontrolü yapılamadı ({e})")

    # --- Kör tahmin ölçümden önce mi? ---
    for ad in d.receteler:
        ilk_olcum = [oz.ilk_olcum_tarihi for (a, _), oz in d.olcumler.items() if a == ad]
        kendi = [k["kayit"] for k in d.kor_kayitlari if k["kayit"] and k["kayit"]["recete"]["ad"] == ad]
        if ilk_olcum and kendi:
            ilk_ozet = min((oz for (a, _), oz in d.olcumler.items() if a == ad), key=lambda o: o.ilk_olcum_tarihi)
            d.kor_sirasi[ad] = all(olcum_kaydi.kor_tahmin_olcumden_once_mi(k, ilk_ozet) for k in kendi)

    # --- Kalibrasyon (R1, R2 · Koşul 1) ---
    veriler = []
    for ad in sabitler.KALIBRASYON_RECETELERI:
        if ad in d.receteler and (ad, 1) in d.olcumler:
            veriler.append(KalibrasyonVerisi.ozetten(d.receteler[ad], d.olcumler[(ad, 1)]))
    if veriler:
        d.kalibrasyon = k_ayarla(veriler)
        eksik = [a for a in sabitler.KALIBRASYON_RECETELERI if a not in {v.recete.ad for v in veriler}]
        if eksik:
            d.kalibrasyon_notu = f"{', '.join(eksik)} Koşul 1 ölçümü yok; kalibrasyon eksik veriyle yapıldı."
    else:
        d.kalibrasyon_notu = (f"Kalibrasyon için {' ve '.join(sabitler.KALIBRASYON_RECETELERI)} "
                              "reçetelerinin Koşul 1 ölçümleri gerekiyor.")

    # --- Doğrulama (RD) ---
    rd = sabitler.DOGRULAMA_RECETESI
    if d.kalibrasyon is None:
        d.dogrulama_notu = "Doğrulama için önce kalibrasyon yapılmalı."
    elif rd not in d.receteler or (rd, 1) not in d.olcumler:
        d.dogrulama_notu = f"Doğrulama için {rd} reçetesinin Koşul 1 ölçümü gerekiyor."
    else:
        for K0 in sabitler.KOR_TAHMIN_K_DEGERLERI:
            d.dogrulamalar[K0] = dogrula(d.receteler[rd], d.olcumler[(rd, 1)], d.kalibrasyon.K,
                                         ozet_kosul2=d.olcumler.get((rd, 2)), K_baslangic=K0)
        if (rd, 2) not in d.olcumler:
            d.dogrulama_notu = f"{rd} Koşul 2 ölçümü yok; montaj formülünün bağımsız sınaması yapılamadı."

    # --- Model karşılaştırması (Miki ↔ JCA). Model YALNIZCA kalibrasyon hatasıyla seçilir;
    #     RD sonucu seçime girmez (veri sızıntısı olmasın, araştırma notu §5). ---
    if veriler:
        for model in MODELLER:
            kal = d.kalibrasyon if model == "miki" else k_ayarla(veriler, model=model)
            dg = None
            if rd in d.receteler and (rd, 1) in d.olcumler:
                dg = dogrula(d.receteler[rd], d.olcumler[(rd, 1)], kal.K,
                             ozet_kosul2=d.olcumler.get((rd, 2)), model=model)
            d.model_karsilastirmasi[model] = {"kalibrasyon": kal, "dogrulama": dg}

    # --- Yoğunluk eğilimi: KC'nin yoğunluk etkisi ölçümle tutarlı mı? (R1 ↔ RD) ---
    ref = sabitler.KALIBRASYON_RECETELERI[0]
    if d.kalibrasyon is not None and all(x in d.receteler and (x, 1) in d.olcumler for x in (ref, rd)):
        v_ref = KalibrasyonVerisi.ozetten(d.receteler[ref], d.olcumler[(ref, 1)])
        v_rd = KalibrasyonVerisi.ozetten(d.receteler[rd], d.olcumler[(rd, 1)])
        d.egilim = egilim_kontrolu(v_ref, v_rd, d.kalibrasyon.K)
    return d


def onerilen_model(d: ProjeDurumu) -> str | None:
    """Kalibrasyon hatası (J) en küçük olan model. RD'ye bakılmaz."""
    if not d.model_karsilastirmasi:
        return None
    return min(d.model_karsilastirmasi, key=lambda m: d.model_karsilastirmasi[m]["kalibrasyon"].J)


# ---------------- Markdown ----------------

def _tr(x: float, b: int = 2) -> str:
    return f"{x:.{b}f}".replace(".", ",")


def _binlik(x: float) -> str:
    """2423.4 → '2.423'; 10000000 → '10.000.000'."""
    return f"{x:,.0f}".replace(",", ".")


def _hedef_satiri(ad: str, kosul: int, hk: HedefKontrolu) -> str:
    tur = "**resmî**" if hk.resmi_kosul else "bilgi amaçlı"
    durum = "✅ karşılandı" if hk.ortalama_gecti else "❌ karşılanmadı"
    alti = ", ".join(f"{f:g}" for f in hk.gecemeyen_bantlar) or "—"
    return f"| {ad} | {kosul} | {tur} | {_tr(hk.ortalama)} | {durum} | {alti} |"


def markdown_rapor(d: ProjeDurumu, zaman: datetime | None = None) -> str:
    zaman = zaman or datetime.now()
    s = []
    s.append("# Akustik simülasyon aracı — sonuç raporu")
    s.append(f"*MHN 4001 Grup 2 · oluşturulma: {zaman:%d.%m.%Y %H:%M} · "
             "dik gelişli ses yutma (ISO 10534-2), sonuçlar NRC değildir*\n")

    # Reçeteler
    s.append("## 1. Reçeteler\n")
    s.append("| Reçete | Bağlayıcı | b | ρ hedef (kg/m³) | Kalınlık (mm) | d (mm) |")
    s.append("|---|---|---|---|---|---|")
    for ad, r in d.receteler.items():
        s.append(f"| {ad} | {r.baglayici_turu} | %{r.baglayici_orani * 100:g} | {r.hedef_yogunluk:g} | "
                 f"{r.kalinlik * 1000:g} | {r.tane_boyutu * 1000:g} |".replace(".", ","))
    for h in d.recete_hatalari:
        s.append(f"\n> ⚠ {h}")

    # Kör tahmin
    s.append("\n## 2. Kör tahmin ön kaydı\n")
    gecerli = [k for k in d.kor_kayitlari if k["kayit"]]
    bozuk = [k for k in d.kor_kayitlari if k["hata"]]
    if not d.kor_kayitlari:
        s.append("Henüz kör tahmin kaydı yok.")
    else:
        s.append("| Reçete | Montaj | K | σ (Pa·s/m²) | Ort. α 500–2000 | Kayıt (UTC) | SHA-256 |")
        s.append("|---|---|---|---|---|---|---|")
        for k in gecerli:
            kk = k["kayit"]
            m = "Koşul 1" if kk["kullanilan"]["hava_boslugu_m"] == 0 else "Koşul 2"
            s.append(f"| {kk['recete']['ad']} | {m} | {kk['kullanilan']['K']:.0f} | "
                     f"{kk['ara_sonuclar']['sigma_Pa_s_m2']:.0f} | {_tr(kk['hedef']['ortalama'])} | "
                     f"{kk['kayit_zamani_utc']} | `{kk['parmak_izi_sha256'][:16]}…` |")
        for k in bozuk:
            s.append(f"\n> ⚠ **{k['dosya'].name}: parmak izi tutmuyor — kayıt değiştirilmiş olabilir.**")
        for ad, once in d.kor_sirasi.items():
            s.append(f"\n- {ad}: kör tahmin ilk ölçüm gününden " + ("**önce** kaydedilmiş ✅" if once
                     else "önce kaydedildiği **gösterilemiyor** ⚠"))

    # Ölçümler ve hedef
    s.append("\n## 3. Ölçümler ve hedef kontrolü\n")
    if not d.olcumler:
        s.append("Henüz ölçüm verisi yok.")
    else:
        s.append("| Reçete | Koşul | Numune | ρ ölçülen (kg/m³) | Kalınlık (mm) | İlk ölçüm |")
        s.append("|---|---|---|---|---|---|")
        for (ad, k), oz in sorted(d.olcumler.items()):
            s.append(f"| {ad} | {k} | {oz.numune_sayisi} | {oz.olculen_yogunluk:.0f} | "
                     f"{_tr(oz.olculen_kalinlik * 1000, 1)} | {oz.ilk_olcum_tarihi:%d.%m.%Y} |")
        s.append(f"\nHedef: {sabitler.HEDEF_BANT_ALT}–{sabitler.HEDEF_BANT_UST} Hz **ortalama** α ≥ "
                 f"{_tr(sabitler.HEDEF_ALFA)}; resmî montaj Koşul 2 (30 mm boşluk).\n")
        s.append("| Reçete | Koşul | Tür | Ort. α | Sonuç | Hedefin altındaki bantlar (Hz) |")
        s.append("|---|---|---|---|---|---|")
        for ad, k, hk in sorted(d.olculen_hedefler, key=lambda x: (x[0], x[1])):
            s.append(_hedef_satiri(ad, k, hk))
    for h in d.olcum_hatalari:
        s.append(f"\n> ⚠ {h}")

    # Kalibrasyon
    s.append("\n## 4. Kalibrasyon\n")
    if d.kalibrasyon is None:
        s.append(d.kalibrasyon_notu)
    else:
        kal = d.kalibrasyon
        s.append(f"Ayarlı **K = {_binlik(kal.K)}** (başlangıç {sabitler.K_BASLANGIC:g}; arama aralığı "
                 f"{_binlik(kal.K_alt)}–{_binlik(kal.K_ust)}; Koşul 1, eşit ağırlık).\n")
        s.append("| Reçete | OMF | Değerlendirme | Yanlılık | En büyük fark |")
        s.append("|---|---|---|---|---|")
        for ad, h in kal.recete_hatalari.items():
            s.append(f"| {ad} | {_tr(h.omf, 3)} | {h.degerlendirme} | {_tr(h.yanlilik, 3)} | "
                     f"{_tr(h.en_buyuk_fark, 3)} @ {h.en_buyuk_fark_frekansi:g} Hz |")
        for u in kal.uyarilar:
            s.append(f"\n> ⚠ {u}")
        if d.kalibrasyon_notu:
            s.append(f"\n> {d.kalibrasyon_notu}")

    # Doğrulama
    s.append(f"\n## 5. Doğrulama ({sabitler.DOGRULAMA_RECETESI})\n")
    if not d.dogrulamalar:
        s.append(d.dogrulama_notu)
    else:
        s.append("| Tahmin | K | Değerler | OMF | Değerlendirme | Yanlılık |")
        s.append("|---|---|---|---|---|---|")
        for K0, dg in d.dogrulamalar.items():
            s.append(f"| Kör | {K0:g} | hedef | {_tr(dg.kor_hata.omf, 3)} | {dg.kor_hata.degerlendirme} | "
                     f"{_tr(dg.kor_hata.yanlilik, 3)} |")
        dg = d.dogrulama or next(iter(d.dogrulamalar.values()))
        s.append(f"| Ayarlı | {dg.ayarli_tahmin.K:.0f} | ölçülen | {_tr(dg.ayarli_hata.omf, 3)} | "
                 f"{dg.ayarli_hata.degerlendirme} | {_tr(dg.ayarli_hata.yanlilik, 3)} |")
        if dg.kosul2:
            h = dg.kosul2["hata"]
            s.append(f"| Koşul 2 (ayar yok) | {dg.ayarli_tahmin.K:.0f} | ölçülen | {_tr(h.omf, 3)} | "
                     f"{h.degerlendirme} | {_tr(h.yanlilik, 3)} |")
        s.append(f"\nOMF ölçütü: < {_tr(sabitler.OMF_IYI)} iyi, < {_tr(sabitler.OMF_KABUL)} kabul edilebilir "
                 "(proje ölçütü; α düşükken hoşgörülüdür, yanlılıkla birlikte okunmalı).")
        if d.dogrulama_notu:
            s.append(f"\n> {d.dogrulama_notu}")

    # Model karşılaştırması ve eğilim
    if d.model_karsilastirmasi:
        s.append("\n## 6. Model karşılaştırması (Miki ↔ JCA)\n")
        s.append("Model, yalnızca kalibrasyon (R1–R2) hatasına göre seçilir; RD sonucu seçimde kullanılmaz.\n")
        s.append("| Model | Ayarlı K | Kalibrasyon J | RD OMF (ayarlı) | RD değerlendirme |")
        s.append("|---|---|---|---|---|")
        for m, x in d.model_karsilastirmasi.items():
            kal, dg = x["kalibrasyon"], x["dogrulama"]
            rd_omf = _tr(dg.ayarli_hata.omf, 3) if dg else "—"
            rd_deg = dg.ayarli_hata.degerlendirme if dg else "—"
            s.append(f"| {MODELLER[m]} | {_binlik(kal.K)} | {_tr(kal.J, 4)} | {rd_omf} | {rd_deg} |")
        s.append(f"\nÖnerilen model (kalibrasyon hatasına göre): **{MODELLER[onerilen_model(d)]}**")
    if d.egilim is not None:
        ek, e1, e2 = d.egilim
        s.append("\n### Yoğunluk eğilimi kontrolü\n")
        s.append(f"- {e1.ozet()}")
        s.append(f"- {e2.ozet()}")
        s.append(f"- {ek.ozet()}")

    s.append("\n## 7. Sınırlılıklar\n")
    s.append("- Miki modeli lifli, yüksek gözenekli malzemeler için geliştirilmiştir; preslenmiş talaşta sapma beklenir.")
    s.append("- Kozeny-Carman bağlayıcının gözenekleri nasıl doldurduğunu hesaba katmaz; bütün sapma tek bir K katsayısına yüklenir.")
    s.append("- Doğrulama üç levhaya dayanır ve yalnızca denenen reçete aralığını kapsar.")
    s.append("- JCA'nın tortuosite ve karakteristik uzunlukları ölçülmemiş, tanecikli yığın kapanış bağıntılarıyla tahmin edilmiştir.")
    s.append("- R1 ve R2 aynı yoğunlukta olduğundan kalibrasyon, yoğunluğun σ üzerindeki etkisini göremez; bu etki yalnızca RD ile sınanır.")
    s.append("- Ayrıntılar: `docs/varsayimlar.md` ve `docs/defter.md`.")
    return "\n".join(s) + "\n"