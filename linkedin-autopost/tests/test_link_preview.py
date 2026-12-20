from app.link_preview import find_link, parse_preview
from app.linkedin import image_content


def test_find_link():
    assert find_link("veja https://site.com/a?b=1, legal") == "https://site.com/a?b=1"
    assert find_link("sem link") is None


def test_parse_preview_og_tags():
    page = '''<html><head><title>Fallback</title>
    <meta property="og:title" content="Meu Projeto &amp; Cia">
    <meta content="Uma descrição" property="og:description">
    <meta property="og:image" content="/img/capa.png"></head></html>'''
    p = parse_preview(page, "https://site.com/post")
    assert p == {"url": "https://site.com/post", "title": "Meu Projeto & Cia",
                 "description": "Uma descrição", "image": "https://site.com/img/capa.png"}


def test_parse_preview_title_fallback():
    assert parse_preview("<title> Só título </title>", "https://a.com")["title"] == "Só título"


def test_image_content_single_and_multi():
    assert list(image_content(["u1"])) == ["media"]
    assert len(image_content([f"u{i}" for i in range(25)])["multiImage"]["images"]) == 20
