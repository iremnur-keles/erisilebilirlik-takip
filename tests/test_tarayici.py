"""BİRİM TESTLERİ: erişilebilirlik tarayıcısı ve otomatik düzeltici (veritabanı kullanılmaz)."""

import os

import pytest

from app import tarayici

ORNEK_SITE = os.path.join(os.path.dirname(__file__), "..", "ornek-site", "index.html")


@pytest.fixture
def ornek_html():
    with open(ORNEK_SITE, encoding="utf-8") as f:
        return f.read()


def _kurallar(html):
    return sorted(s.kural for s in tarayici.tara(html))


# --- Tespit ------------------------------------------------------------------

def test_ornek_sitedeki_yedi_sorun_bulunur(ornek_html):
    assert _kurallar(ornek_html) == sorted([
        "hareketli", "kontrast", "kontrast", "img-alt", "form-label", "form-label", "baglanti-metni"])


@pytest.mark.parametrize("html, kural", [
    ('<html><body></body></html>', "html-lang"),
    ('<html lang="tr"><body><img src="a.jpg"></body></html>', "img-alt"),
    ('<html lang="tr"><body><input type="text"></body></html>', "form-label"),
    ('<html lang="tr"><body><a href="/x">Buraya tıklayın</a></body></html>', "baglanti-metni"),
    ('<html lang="tr"><body><div onclick="f()">Gönder</div></body></html>', "klavye"),
    ('<html lang="tr"><body><marquee>Duyuru</marquee></body></html>', "hareketli"),
    ('<html lang="tr"><head><meta name="viewport" content="width=device-width, user-scalable=no">'
     '</head><body></body></html>', "yakinlastirma"),
    ('<html lang="tr"><head><style>.x { color: #aaaaaa; }</style></head><body><p class="x">a</p></body></html>',
     "kontrast"),
])
def test_her_kural_kendi_hatasini_bulur(html, kural):
    assert _kurallar(html) == [kural]


@pytest.mark.parametrize("html", [
    '<html lang="tr"><body><img src="a.jpg" alt="Kedi"></body></html>',
    '<html lang="tr"><body><img src="süs.png" alt=""></body></html>',           # dekoratif görsel
    '<html lang="tr"><body><label for="e">E-posta</label><input id="e"></body></html>',
    '<html lang="tr"><body><label>Ad <input type="text"></label></body></html>',
    '<html lang="tr"><body><input type="text" aria-label="Ara"></body></html>',
    '<html lang="tr"><body><input type="submit" value="Gönder"></body></html>',
    '<html lang="tr"><body><a href="/menu">Haftalık menüyü görüntüle</a></body></html>',
    '<html lang="tr"><body><button onclick="f()">Gönder</button></body></html>',
    '<html lang="tr"><head><style>.x { color: #222222; }</style></head><body><p class="x">a</p></body></html>',
    '<html lang="tr"><head><style>.kullanilmayan { color: #eeeeee; }</style></head><body></body></html>',
])
def test_dogru_kodda_sorun_bulunmaz(html):
    assert tarayici.tara(html) == []


# --- Kontrast hesabı ---------------------------------------------------------

def test_kontrast_orani_bilinen_degerler():
    assert round(tarayici.kontrast_orani((0, 0, 0), (255, 255, 255)), 1) == 21.0
    assert round(tarayici.kontrast_orani((255, 255, 255), (255, 255, 255)), 1) == 1.0
    assert round(tarayici.kontrast_orani(tarayici.renk_coz("#999"), (255, 255, 255)), 2) == 2.85


def test_kontrast_duzeltmesi_esigi_gecer():
    for yazi, zemin in [("#c8c8c8", "#ffffff"), ("#ffffff", "#f5c518"), ("#333333", "#000000")]:
        yeni = tarayici.kontrasti_duzelt(tarayici.renk_coz(yazi), tarayici.renk_coz(zemin))
        assert tarayici.kontrast_orani(yeni, tarayici.renk_coz(zemin)) >= 4.5


def test_erisilebilirlik_puani(ornek_html):
    assert tarayici.erisilebilirlik_puani([]) == 100
    assert tarayici.erisilebilirlik_puani(tarayici.tara(ornek_html)) == 30


# --- Otomatik düzeltme --------------------------------------------------------

def test_her_sorun_tek_tek_duzeltilince_kaybolur(ornek_html):
    html = ornek_html
    for sorun in tarayici.tara(ornek_html):
        onceki = len(tarayici.tara(html))
        html = tarayici.duzelt(html, sorun.kural, sorun.hedef)
        assert len(tarayici.tara(html)) == onceki - 1
    assert tarayici.tara(html) == []
    assert tarayici.erisilebilirlik_puani(tarayici.tara(html)) == 100


def test_kullanici_metni_duzeltmede_kullanilir():
    html = '<html lang="tr"><body><img src="a.jpg"></body></html>'
    yeni = tarayici.duzelt(html, "img-alt", "img#0", 'Kafe "vitrini"')
    assert 'alt="Kafe &quot;vitrini&quot;"' in yeni   # HTML'e güvenli biçimde yazılır


def test_marquee_sabit_metne_donusur():
    html = '<html lang="tr"><body><marquee class="k" scrollamount="8">Duyuru</marquee></body></html>'
    yeni = tarayici.duzelt(html, "hareketli", "hareketli#0")
    assert '<p class="k">Duyuru</p>' in yeni and "marquee" not in yeni


def test_div_buton_gercek_butona_donusur():
    html = '<html lang="tr"><body><div class="b" onclick="f()">Gönder</div></body></html>'
    yeni = tarayici.duzelt(html, "klavye", "tiklanabilir#0")
    assert '<button type="button" class="b" onclick="f()">Gönder</button>' in yeni


def test_windows_satir_sonlari_korunur(ornek_html):
    html = ornek_html.replace("\n", "\r\n")
    for sorun in tarayici.tara(html):
        html = tarayici.duzelt(html, sorun.kural, sorun.hedef)
    assert tarayici.tara(html) == []
    assert "\n" not in html.replace("\r\n", "")


def test_olmayan_sorun_duzeltilmeye_calisilirsa_hata_verir():
    with pytest.raises(tarayici.DuzeltmeHatasi):
        tarayici.duzelt('<html lang="tr"><body></body></html>', "img-alt", "img#0")
