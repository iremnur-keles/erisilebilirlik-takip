"""Erişilebilirlik tarayıcısı ve otomatik düzeltici.

Bu modül bir HTML sayfasını inceler, WCAG kurallarına aykırı noktaları
"Sorun" nesneleri olarak döndürür ve istenirse HTML kodunu düzeltir.

Yalnızca Python'un standart kütüphanesini kullanır (html.parser, re).
Veritabanından ve Flask'tan bağımsızdır; bu yüzden birim testleriyle
tek başına test edilir.

Kontrol edilen kurallar
-----------------------
  kural kodu      WCAG    önem     ne arar
  html-lang       3.1.1   orta     <html> etiketinde lang yok
  img-alt         1.1.1   yuksek   <img> etiketinde alt yok
  form-label      3.3.2   kritik   form alanının etiketi (label/aria-label) yok
  kontrast        1.4.3   orta     CSS'teki yazı/arka plan kontrastı 4.5:1'den düşük
  baglanti-metni  2.4.4   dusuk    "buraya tıklayın" gibi belirsiz bağlantı metni
  klavye          2.1.1   yuksek   onclick'li div/span: klavyeyle kullanılamaz
  hareketli       2.2.2   yuksek   durdurulamayan kayan/yanıp sönen yazı (marquee, blink)
  yakinlastirma   1.4.4   yuksek   mobilde yakınlaştırmayı engelleyen viewport ayarı
"""

import html as html_kutuphanesi
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

# --- Kural tanımları ----------------------------------------------------------

KURALLAR = {
    "html-lang": {
        "wcag": "3.1.1", "onem": "orta",
        "ad": "Sayfanın dili tanımlanmamış",
        "neden": "Ekran okuyucular sayfanın dilini bilemediği için Türkçe metni yanlış telaffuz eder.",
        "cozum": "<html> etiketine sayfanın dilini belirten lang özniteliği eklenmeli.",
    },
    "img-alt": {
        "wcag": "1.1.1", "onem": "yuksek",
        "ad": "Görselde alternatif metin yok",
        "neden": "Görme engelli kullanıcılar ekran okuyucuyla görselin ne olduğunu öğrenemez.",
        "cozum": "Görsele, içeriğini anlatan bir alt metni (alt özniteliği) eklenmeli.",
    },
    "form-label": {
        "wcag": "3.3.2", "onem": "kritik",
        "ad": "Form alanının etiketi yok",
        "neden": "Ekran okuyucu bu alanın ne için olduğunu söyleyemez; kullanıcı formu dolduramaz.",
        "cozum": "Alanın önüne, alana bağlı bir <label> etiketi eklenmeli.",
    },
    "kontrast": {
        "wcag": "1.4.3", "onem": "orta",
        "ad": "Yazı ile arka plan arasındaki kontrast yetersiz",
        "neden": "Az gören kullanıcılar ve parlak ortamda ekrana bakanlar metni okuyamaz.",
        "cozum": "Yazı rengi, arka planla en az 4.5:1 kontrast oranı sağlayacak şekilde değiştirilmeli.",
    },
    "baglanti-metni": {
        "wcag": "2.4.4", "onem": "dusuk",
        "ad": "Bağlantı metni amacını belirtmiyor",
        "neden": "Ekran okuyucu kullanıcıları bağlantıları liste halinde dinler; \"buraya tıklayın\" "
                 "tek başına hiçbir şey anlatmaz.",
        "cozum": "Bağlantı metni, bağlantının nereye gittiğini anlatacak şekilde değiştirilmeli.",
    },
    "klavye": {
        "wcag": "2.1.1", "onem": "yuksek",
        "ad": "Buton klavyeyle kullanılamıyor",
        "neden": "Fare kullanamayan kullanıcılar Tab tuşuyla bu butona ulaşamaz ve işlemi yapamaz.",
        "cozum": "Tıklanabilir <div> yerine gerçek bir <button> etiketi kullanılmalı.",
    },
    "hareketli": {
        "wcag": "2.2.2", "onem": "yuksek",
        "ad": "Durdurulamayan kayan yazı",
        "neden": "Sürekli hareket eden metin okunamaz, dikkat eksikliği ve disleksisi olan "
                 "kullanıcıların sayfadaki diğer içeriğe odaklanmasını engeller.",
        "cozum": "Kayan yazı (marquee) sabit bir metne dönüştürülmeli.",
    },
    "yakinlastirma": {
        "wcag": "1.4.4", "onem": "yuksek",
        "ad": "Sayfada yakınlaştırma engellenmiş",
        "neden": "Az gören kullanıcılar telefonda metni büyütemez.",
        "cozum": "viewport ayarından user-scalable=no ve maximum-scale kısıtlaması kaldırılmalı.",
    },
}

# Erişilebilirlik puanı hesaplanırken her sorunun düşürdüğü puan
CEZA_PUANI = {"kritik": 15, "yuksek": 10, "orta": 8, "dusuk": 4}

BELIRSIZ_BAGLANTI_METINLERI = {
    "buraya tıklayın", "buraya tıkla", "tıklayın", "tıkla", "buraya", "burası", "devamı",
    "devamını oku", "daha fazla", "detaylar", "ayrıntılar", "link", "bağlantı",
    "click here", "here", "read more", "more",
}

ETIKETSIZ_OLABILECEK_INPUT_TURLERI = {"hidden", "submit", "button", "image", "reset"}

DOGAL_ETKILESIMLI_ETIKETLER = {"a", "button", "input", "select", "textarea", "summary", "option"}

INPUT_ETIKET_ONERILERI = {
    "email": "E-posta adresi", "tel": "Telefon numarası", "password": "Şifre",
    "search": "Arama", "url": "Web adresi", "number": "Sayı", "date": "Tarih",
}

KONTRAST_ESIGI = 4.5

# Etiket ya da tırnak dışında kalan, yanlışlıkla eşleşebilecek ifadeleri önlemek için
_CSS_KURAL = re.compile(r"([^{}]+)\{([^{}]*)\}")
_RENK_OZELLIGI = re.compile(r"(?<![-\w])color\s*:\s*([^;]+)")
_ARKA_PLAN_OZELLIGI = re.compile(r"background(?:-color)?\s*:\s*([^;]+)")
_RENK_ADLARI = {"white": "#ffffff", "black": "#000000"}


@dataclass
class Sorun:
    """Taramada bulunan tek bir erişilebilirlik sorunu."""

    kural: str
    hedef: str              # sorunu sayfa içinde tanımlayan sabit anahtar (ör. "img#0")
    baslik: str
    hatali_kod: str
    onerilen_kod: str
    oneri_metni: str = ""   # düzeltmede kullanılacak varsayılan metin (alt metin, etiket vb.)
    duzeltilebilir: bool = True
    konum: dict = field(default_factory=dict, repr=False)  # düzeltme için kaynak kod konumları

    @property
    def wcag(self) -> str:
        return KURALLAR[self.kural]["wcag"]

    @property
    def onem(self) -> str:
        return KURALLAR[self.kural]["onem"]

    @property
    def aciklama(self) -> str:
        k = KURALLAR[self.kural]
        return f"{k['neden']} Çözüm: {k['cozum']}"


# --- Renk ve kontrast hesapları (WCAG 2 formülü) -----------------------------

def renk_coz(deger: str) -> tuple[int, int, int] | None:
    """'#999', '#999999' veya 'white' gibi bir CSS rengini (r, g, b) demetine çevirir."""
    deger = deger.strip().lower()
    deger = _RENK_ADLARI.get(deger, deger)
    if re.fullmatch(r"#[0-9a-f]{3}", deger):
        return tuple(int(c * 2, 16) for c in deger[1:])
    if re.fullmatch(r"#[0-9a-f]{6}", deger):
        return tuple(int(deger[i:i + 2], 16) for i in (1, 3, 5))
    return None


def renk_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def goreli_parlaklik(rgb: tuple[int, int, int]) -> float:
    def kanal(c):
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (kanal(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def kontrast_orani(renk1, renk2) -> float:
    """İki renk arasındaki kontrast oranı (1:1 ile 21:1 arası)."""
    a, b = sorted((goreli_parlaklik(renk1), goreli_parlaklik(renk2)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def kontrasti_duzelt(yazi, zemin, hedef: float = 7.0) -> tuple[int, int, int]:
    """Yazı rengini, zemine göre hedef kontrasta ulaşana kadar adım adım koyulaştırır
    (zemin koyuysa açar). Rengin tonu korunur, yalnızca açıklığı değişir.
    Hedef 7:1 (WCAG AAA seviyesi); asgari şart 4.5:1 (AA seviyesi)."""
    uc = (0, 0, 0) if goreli_parlaklik(zemin) >= 0.18 else (255, 255, 255)
    for adim in range(101):
        t = adim / 100
        aday = tuple(round(c * (1 - t) + u * t) for c, u in zip(yazi, uc))
        if kontrast_orani(aday, zemin) >= hedef:
            return aday
    return uc  # hedefe ulaşılamazsa siyah/beyaz: mümkün olan en yüksek kontrast


# --- HTML ayrıştırıcı ---------------------------------------------------------

class _Ayristirici(HTMLParser):
    """Sayfayı bir kez okur; kurallar için gereken bilgileri ve kaynak konumlarını toplar."""

    def __init__(self, kaynak: str):
        super().__init__(convert_charrefs=True)
        self.kaynak = kaynak
        self._satir_baslari = [0]
        for i, karakter in enumerate(kaynak):
            if karakter == "\n":
                self._satir_baslari.append(i + 1)

        self.html_etiketi = None
        self.gorseller, self.inputlar, self.baglantilar, self.tiklanabilirler = [], [], [], []
        self.hareketliler = []              # marquee / blink öğeleri
        self.viewport = None                # <meta name="viewport">
        self.basliklar = []                 # (konum, metin)
        self.h1 = ""
        self.stil_bloklari = []             # (başlangıç, bitiş)
        self.label_for = set()
        self.kullanilan_siniflar, self.kullanilan_etiketler = set(), set()
        self.sinif_metinleri = {}           # sınıf -> o sınıfı taşıyan öğedeki ilk metin
        self._sinif_yigini = []             # açık öğeler: (etiket, sınıflar)

        self._label_derinligi = 0
        self._acik_baglanti = None
        self._acik_baslik = None
        self._tiklanabilir_yigini = []      # kapanış etiketi aranan öğeler: (kayıt, etiket, derinlik)
        self._derinlik = {}
        self._stil_baslangici = None

    def _mutlak(self) -> int:
        satir, sutun = self.getpos()
        return self._satir_baslari[satir - 1] + sutun

    def handle_starttag(self, etiket, oznitelikler):
        konum = self._mutlak()
        ham = self.get_starttag_text() or ""
        oz = {ad: (deger if deger is not None else "") for ad, deger in oznitelikler}
        kayit = {"konum": konum, "ham": ham, "oz": oz, "etiket": etiket}

        self.kullanilan_etiketler.add(etiket)
        self.kullanilan_siniflar.update(oz.get("class", "").split())
        self._derinlik[etiket] = self._derinlik.get(etiket, 0) + 1
        if etiket not in ("img", "input", "br", "hr", "meta", "link") and oz.get("class"):
            self._sinif_yigini.append((etiket, oz["class"].split()))

        if etiket == "html":
            self.html_etiketi = kayit
        elif etiket == "img":
            kayit["sira"] = len(self.gorseller)
            self.gorseller.append(kayit)
        elif etiket == "label":
            self._label_derinligi += 1
            if oz.get("for"):
                self.label_for.add(oz["for"])
        elif etiket in ("input", "select", "textarea"):
            kayit["sira"] = len(self.inputlar)
            kayit["label_icinde"] = self._label_derinligi > 0
            self.inputlar.append(kayit)
        elif etiket == "a":
            kayit["sira"] = len(self.baglantilar)
            kayit["metin"] = ""
            self.baglantilar.append(kayit)
            self._acik_baglanti = kayit
        elif etiket in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._acik_baslik = {"etiket": etiket, "konum": konum, "metin": ""}
        elif etiket == "style":
            self._stil_baslangici = konum + len(ham)
        elif etiket in ("marquee", "blink"):
            kayit["sira"] = len(self.hareketliler)
            kayit["metin"] = ""
            self.hareketliler.append(kayit)
            self._tiklanabilir_yigini.append((kayit, etiket, self._derinlik[etiket]))
        elif etiket == "meta" and oz.get("name", "").lower() == "viewport":
            self.viewport = kayit

        if "onclick" in oz and etiket not in ("marquee", "blink"):
            kayit["sira"] = len(self.tiklanabilirler)
            kayit["metin"] = ""
            self.tiklanabilirler.append(kayit)
            if etiket not in ("img", "input", "br", "hr"):
                self._tiklanabilir_yigini.append((kayit, etiket, self._derinlik[etiket]))

    def handle_startendtag(self, etiket, oznitelikler):
        self.handle_starttag(etiket, oznitelikler)
        self._derinlik[etiket] -= 1

    def handle_endtag(self, etiket):
        konum = self._mutlak()
        if self._sinif_yigini and self._sinif_yigini[-1][0] == etiket:
            self._sinif_yigini.pop()
        if etiket == "label" and self._label_derinligi:
            self._label_derinligi -= 1
        elif etiket == "a" and self._acik_baglanti:
            self._acik_baglanti["ic_baslangic"] = self._acik_baglanti["konum"] + len(self._acik_baglanti["ham"])
            self._acik_baglanti["ic_bitis"] = konum
            self._acik_baglanti = None
        elif self._acik_baslik and etiket == self._acik_baslik["etiket"]:
            metin = " ".join(self._acik_baslik["metin"].split())
            self.basliklar.append((self._acik_baslik["konum"], metin))
            if etiket == "h1" and not self.h1:
                self.h1 = metin
            self._acik_baslik = None
        elif etiket == "style" and self._stil_baslangici is not None:
            self.stil_bloklari.append((self._stil_baslangici, konum))
            self._stil_baslangici = None

        if self._tiklanabilir_yigini:
            kayit, t_etiket, t_derinlik = self._tiklanabilir_yigini[-1]
            if etiket == t_etiket and self._derinlik.get(etiket) == t_derinlik:
                kayit["kapanis"] = konum
                self._tiklanabilir_yigini.pop()
        if self._derinlik.get(etiket):
            self._derinlik[etiket] -= 1

    def handle_data(self, veri):
        temiz = " ".join(veri.split())
        if temiz:
            for _, siniflar in self._sinif_yigini:
                for sinif in siniflar:
                    self.sinif_metinleri.setdefault(sinif, temiz)
        if self._acik_baglanti is not None:
            self._acik_baglanti["metin"] += veri
        if self._acik_baslik is not None:
            self._acik_baslik["metin"] += veri
        for kayit, _, _ in self._tiklanabilir_yigini:
            kayit["metin"] += veri


# --- Yardımcılar -------------------------------------------------------------

def _kisalt_ham(ham: str) -> str:
    """Kod parçasında çok uzun src="data:..." değerlerini kısaltır."""
    return re.sub(r'src=(["\'])data:.{20,}?\1', r"src=\1data:…\1", ham)


def _ozniteligi_ekle(ham_etiket: str, oznitelik: str) -> str:
    """'<img src="x">' -> '<img src="x" alt="...">' (kendinden kapanan etiketlerde de çalışır)."""
    if ham_etiket.endswith("/>"):
        return ham_etiket[:-2].rstrip() + f" {oznitelik} />"
    return ham_etiket[:-1] + f" {oznitelik}>"


def _onceki_baslik(p: _Ayristirici, konum: int) -> str:
    onceki = [metin for k, metin in p.basliklar if k < konum and metin]
    return onceki[-1] if onceki else ""


def _bas_harf_buyut(metin: str) -> str:
    if not metin:
        return metin
    ilk = {"i": "İ", "ı": "I"}.get(metin[0], metin[0].upper())
    return ilk + metin[1:]


def _css_kurallari(p: _Ayristirici):
    """<style> bloklarındaki her CSS kuralını konumuyla birlikte verir."""
    for baslangic, bitis in p.stil_bloklari:
        blok = p.kaynak[baslangic:bitis]
        for m in _CSS_KURAL.finditer(blok):
            yield {
                "secici": " ".join(m.group(1).split()),
                "govde": m.group(2),
                "govde_baslangic": baslangic + m.start(2),
                "tam": " ".join(m.group(0).split()),
            }


def _secici_kullaniliyor_mu(p: _Ayristirici, secici: str) -> bool:
    if re.fullmatch(r"\.[\w-]+", secici):
        return secici[1:] in p.kullanilan_siniflar
    if re.fullmatch(r"[a-z][a-z0-9]*", secici):
        return secici in p.kullanilan_etiketler and secici not in ("html", "head", "style")
    return False


# --- Tarama -------------------------------------------------------------------

def tara(kaynak: str) -> list[Sorun]:
    """HTML kaynak kodunu tarar ve bulunan sorunların listesini döndürür."""
    p = _Ayristirici(kaynak)
    p.feed(kaynak)
    p.close()
    sorunlar: list[Sorun] = []

    # 1) Sayfa dili
    if p.html_etiketi is not None and not p.html_etiketi["oz"].get("lang", "").strip():
        ham = p.html_etiketi["ham"]
        sorunlar.append(Sorun(
            "html-lang", "html", "Sayfanın dili (lang) tanımlanmamış",
            ham, _ozniteligi_ekle(ham, 'lang="tr"'), oneri_metni="tr",
            konum={"baslangic": p.html_etiketi["konum"], "ham": ham}))

    # 2) Görsellerde alternatif metin
    for g in p.gorseller:
        if "alt" in g["oz"]:
            continue
        sinif_kaynak = (g["oz"].get("class", "") + " " + g["oz"].get("src", "")[:100]).lower()
        if "logo" in sinif_kaynak:
            oneri = f"{p.h1} logosu" if p.h1 else "Logo"
            ne = "logo"
        else:
            dosya = g["oz"].get("src", "").split("/")[-1].split(".")[0].replace("-", " ").replace("_", " ")
            oneri = _onceki_baslik(p, g["konum"]) or (dosya if not dosya.startswith("data:") else "") or "Görsel"
            ne = oneri.lower() if oneri != "Görsel" else f"{g['sira'] + 1}. görsel"
        sorunlar.append(Sorun(
            "img-alt", f"img#{g['sira']}", f"Görselde alternatif metin yok ({ne})",
            _kisalt_ham(g["ham"]),
            _kisalt_ham(_ozniteligi_ekle(g["ham"], f'alt="{html_kutuphanesi.escape(oneri)}"')),
            oneri_metni=oneri, konum={"baslangic": g["konum"], "ham": g["ham"]}))

    # 3) Form alanı etiketleri
    for alan in p.inputlar:
        oz = alan["oz"]
        if alan["etiket"] == "input" and oz.get("type", "text").lower() in ETIKETSIZ_OLABILECEK_INPUT_TURLERI:
            continue
        etiketli = (alan["label_icinde"] or (oz.get("id") and oz["id"] in p.label_for)
                    or oz.get("aria-label", "").strip() or oz.get("aria-labelledby", "").strip())
        if etiketli:
            continue
        tur = oz.get("type", "text").lower()
        oneri = INPUT_ETIKET_ONERILERI.get(tur) or _bas_harf_buyut(oz.get("placeholder", "").strip()) or "Alan"
        alan_id = oz.get("id") or f"alan-{alan['sira'] + 1}"
        yeni_ham = alan["ham"] if oz.get("id") else _ozniteligi_ekle(alan["ham"], f'id="{alan_id}"')
        onerilen = f'<label for="{alan_id}">{html_kutuphanesi.escape(oneri)}</label>\n{yeni_ham}'
        sorunlar.append(Sorun(
            "form-label", f"alan#{alan['sira']}", f"Form alanının etiketi yok ({oneri.lower()} alanı)",
            alan["ham"], onerilen, oneri_metni=oneri,
            konum={"baslangic": alan["konum"], "ham": alan["ham"], "id": alan_id, "id_var": bool(oz.get("id"))}))

    # 4) Renk kontrastı (<style> içindeki kurallar)
    for kural in _css_kurallari(p):
        renk_m = _RENK_OZELLIGI.search(kural["govde"])
        if not renk_m:
            continue
        yazi = renk_coz(renk_m.group(1))
        zemin_m = _ARKA_PLAN_OZELLIGI.search(kural["govde"])
        zemin = renk_coz(zemin_m.group(1)) if zemin_m else (255, 255, 255)
        if yazi is None or zemin is None:
            continue
        for secici in (s.strip() for s in kural["secici"].split(",")):
            if not _secici_kullaniliyor_mu(p, secici):
                continue
            oran = kontrast_orani(yazi, zemin)
            if oran >= KONTRAST_ESIGI:
                continue
            yeni = renk_hex(kontrasti_duzelt(yazi, zemin))
            eski_deger = renk_m.group(1).strip()
            ornek_metin = p.sinif_metinleri.get(secici[1:], "") if secici.startswith(".") else ""
            if len(ornek_metin) > 32:
                ornek_metin = ornek_metin[:32].rstrip() + "…"
            konu = f"\"{ornek_metin}\"" if ornek_metin else secici
            sorunlar.append(Sorun(
                "kontrast", f"css:{secici}",
                f"Yazı okunmuyor: kontrast çok düşük ({konu}, {oran:.1f}:1)",
                kural["tam"], kural["tam"].replace(eski_deger, yeni, 1), oneri_metni=yeni,
                konum={"deger_baslangic": kural["govde_baslangic"] + renk_m.start(1),
                       "deger_bitis": kural["govde_baslangic"] + renk_m.start(1) + len(renk_m.group(1).rstrip()),
                       "oran": round(oran, 2)}))
            break

    # 5) Belirsiz bağlantı metinleri
    for a in p.baglantilar:
        metin = " ".join(a["metin"].split())
        if metin.casefold().strip(" .!:") not in BELIRSIZ_BAGLANTI_METINLERI or "ic_bitis" not in a:
            continue
        baslik = _onceki_baslik(p, a["konum"])
        oneri = f"{baslik} sayfasını aç" if baslik else "Bağlantının gideceği sayfayı açıklayın"
        sorunlar.append(Sorun(
            "baglanti-metni", f"a#{a['sira']}", f"Bağlantı metni belirsiz (\"{metin}\")",
            f"{a['ham']}{metin}</a>", f"{a['ham']}{html_kutuphanesi.escape(oneri)}</a>", oneri_metni=oneri,
            konum={"ic_baslangic": a["ic_baslangic"], "ic_bitis": a["ic_bitis"]}))

    # 6) Klavyeyle erişilemeyen tıklanabilir öğeler
    for t in p.tiklanabilirler:
        oz = t["oz"]
        if t["etiket"] in DOGAL_ETKILESIMLI_ETIKETLER or "tabindex" in oz:
            continue
        metin = " ".join(t["metin"].split()) or t["etiket"]
        kapanis_var = "kapanis" in t
        yeni_acilis = (t["ham"].replace(f"<{t['etiket']}", '<button type="button"', 1)
                       if kapanis_var else _ozniteligi_ekle(t["ham"], 'role="button" tabindex="0"'))
        sorunlar.append(Sorun(
            "klavye", f"tiklanabilir#{t['sira']}", f"\"{metin}\" butonu klavyeyle kullanılamıyor",
            f"{t['ham']}{metin}</{t['etiket']}>",
            f"{yeni_acilis}{metin}</button>" if kapanis_var else f"{yeni_acilis}{metin}</{t['etiket']}>",
            konum={"baslangic": t["konum"], "ham": t["ham"], "etiket": t["etiket"],
                   "kapanis": t.get("kapanis")}))

    # 7) Kayan / yanıp sönen yazı
    for h in p.hareketliler:
        if "kapanis" not in h:
            continue
        metin = " ".join(h["metin"].split())
        yeni_acilis = _hareketliyi_sabitle(h["ham"], h["etiket"])
        kisa = metin if len(metin) <= 40 else metin[:40] + "…"
        sorunlar.append(Sorun(
            "hareketli", f"hareketli#{h['sira']}", f"Kayan yazı okunamıyor (\"{kisa}\")",
            f"{h['ham']}{kisa}</{h['etiket']}>", f"{yeni_acilis}{kisa}</p>",
            konum={"baslangic": h["konum"], "ham": h["ham"], "etiket": h["etiket"], "kapanis": h["kapanis"]}))

    # 8) Yakınlaştırmayı engelleyen viewport
    if p.viewport is not None:
        icerik = p.viewport["oz"].get("content", "")
        yeni_icerik = _viewport_duzelt(icerik)
        if yeni_icerik != icerik:
            ham = p.viewport["ham"]
            sorunlar.append(Sorun(
                "yakinlastirma", "viewport", "Telefonda yakınlaştırma engellenmiş",
                ham, ham.replace(icerik, yeni_icerik, 1),
                konum={"baslangic": p.viewport["konum"], "ham": ham, "icerik": icerik, "yeni": yeni_icerik}))

    return sorunlar


def _hareketliyi_sabitle(ham: str, etiket: str) -> str:
    """'<marquee class="x" scrollamount="5">' -> '<p class="x">' (hareket öznitelikleri atılır)."""
    yeni = re.sub(rf"^<{etiket}", "<p", ham, flags=re.IGNORECASE)
    for oz in ("behavior", "direction", "scrollamount", "scrolldelay", "loop", "truespeed"):
        yeni = re.sub(rf"\s{oz}(\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+))?", "", yeni, flags=re.IGNORECASE)
    return yeni


def _viewport_duzelt(icerik: str) -> str:
    parcalar = [x.strip() for x in icerik.split(",") if x.strip()]
    kalan = []
    for parca in parcalar:
        anahtar, _, deger = parca.partition("=")
        anahtar, deger = anahtar.strip().lower(), deger.strip().lower()
        if anahtar == "user-scalable" and deger in ("no", "0"):
            continue
        if anahtar == "maximum-scale":
            try:
                if float(deger) < 2:
                    continue
            except ValueError:
                pass
        kalan.append(parca)
    return ", ".join(kalan) if kalan != parcalar else icerik


def erisilebilirlik_puani(sorunlar: list[Sorun]) -> int:
    """100 puandan her sorunun önemine göre ceza düşer (en az 0)."""
    return max(0, 100 - sum(CEZA_PUANI[s.onem] for s in sorunlar))


# --- Otomatik düzeltme --------------------------------------------------------

class DuzeltmeHatasi(Exception):
    pass


def duzelt(kaynak: str, kural: str, hedef: str, metin: str | None = None) -> str:
    """Belirtilen sorunu kaynak kodda düzeltir ve yeni kaynağı döndürür.

    metin: alt metni, form etiketi veya bağlantı metni gibi kullanıcının
    değiştirebileceği değer. Verilmezse tarayıcının önerisi kullanılır.
    """
    eslesen = [s for s in tara(kaynak) if s.kural == kural and s.hedef == hedef]
    if not eslesen:
        raise DuzeltmeHatasi("Bu sorun sayfada artık bulunmuyor; zaten düzeltilmiş olabilir.")
    s = eslesen[0]
    metin = (metin or "").strip() or s.oneri_metni
    k = s.konum
    guvenli = html_kutuphanesi.escape(metin)

    if kural == "html-lang":
        yeni = _ozniteligi_ekle(k["ham"], f'lang="{guvenli}"')
        return kaynak[:k["baslangic"]] + yeni + kaynak[k["baslangic"] + len(k["ham"]):]

    if kural == "img-alt":
        yeni = _ozniteligi_ekle(k["ham"], f'alt="{guvenli}"')
        return kaynak[:k["baslangic"]] + yeni + kaynak[k["baslangic"] + len(k["ham"]):]

    if kural == "form-label":
        yeni_input = k["ham"] if k["id_var"] else _ozniteligi_ekle(k["ham"], f'id="{k["id"]}"')
        etiket = f'<label for="{k["id"]}">{guvenli}</label>'
        satir_basi = kaynak.rfind("\n", 0, k["baslangic"]) + 1
        girinti = kaynak[satir_basi:k["baslangic"]]
        satir_sonu = "\r\n" if "\r\n" in kaynak else "\n"
        ayirici = (satir_sonu + girinti) if girinti.strip() == "" else " "
        return kaynak[:k["baslangic"]] + etiket + ayirici + yeni_input + kaynak[k["baslangic"] + len(k["ham"]):]

    if kural == "kontrast":
        renk = renk_coz(metin) or renk_coz(s.oneri_metni)
        return kaynak[:k["deger_baslangic"]] + renk_hex(renk) + kaynak[k["deger_bitis"]:]

    if kural == "baglanti-metni":
        return kaynak[:k["ic_baslangic"]] + guvenli + kaynak[k["ic_bitis"]:]

    if kural == "klavye":
        etiket = k["etiket"]
        if k["kapanis"] is not None:
            kapanis_uzunlugu = len(f"</{etiket}>")
            kaynak = kaynak[:k["kapanis"]] + "</button>" + kaynak[k["kapanis"] + kapanis_uzunlugu:]
            yeni = k["ham"].replace(f"<{etiket}", '<button type="button"', 1)
        else:
            yeni = _ozniteligi_ekle(k["ham"], 'role="button" tabindex="0"')
        return kaynak[:k["baslangic"]] + yeni + kaynak[k["baslangic"] + len(k["ham"]):]

    if kural == "hareketli":
        kapanis_uzunlugu = len(f"</{k['etiket']}>")
        kaynak = kaynak[:k["kapanis"]] + "</p>" + kaynak[k["kapanis"] + kapanis_uzunlugu:]
        yeni = _hareketliyi_sabitle(k["ham"], k["etiket"])
        return kaynak[:k["baslangic"]] + yeni + kaynak[k["baslangic"] + len(k["ham"]):]

    if kural == "yakinlastirma":
        yeni = k["ham"].replace(k["icerik"], k["yeni"], 1)
        return kaynak[:k["baslangic"]] + yeni + kaynak[k["baslangic"] + len(k["ham"]):]

    raise DuzeltmeHatasi(f"'{kural}' kuralı için otomatik düzeltme yok.")
