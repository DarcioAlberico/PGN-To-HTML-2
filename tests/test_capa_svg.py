# -*- coding: utf-8 -*-
"""Capa desenhada em SVG (cover_svg): o que entra, os atalhos e o que e recusado."""
import re

import pytest

import cover
import cover_raster
import cover_svg
from cover_svg import CoverSvgError

TEXT = cover.CoverText("Finais & <Torres>", "Ana Souza", "", "Xeque")


def compose(body, text=TEXT, **options):
    return cover_svg.compose(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 1697">{body}</svg>', text, **options)


@pytest.mark.parametrize("body, expected", [
    ("<script>1</script>", "script"),
    ('<rect onclick="x()"/>', "onclick"),
    ('<image href="http://x.com/a.png" width="1" height="1"/>', "@image"),
    ('<image href="data:image/svg+xml;base64,AAAA" width="1" height="1"/>', "@image"),
    ('<image href="@image" width="10" height="10"/>', "cover.image"),
    ('<use href="outro.svg#a"/>', "#id"),
    ('<rect fill="url(http://x.com/a)"/>', "url(#id)"),
    ('<rect style="fill: url( //x )"/>', "url(#id)"),
    ('<g filter="none"><filter/></g>', "fill-opacity"),
    ("<text><tspan>a</tspan></text>", "text-box"),
    ('<a href="javascript:x"/>', "<a>"),
    ('<chess-piece piece="Z"/>', "KQRBNP"),
    ('<chess-board fen="nada"/>', "FEN"),
    ('<text font-size="grande">a</text>', "font-size"),
    ('<text-box size="0">a</text-box>', "maiores que zero"),
    ("<g>", "malformado"),
])
def test_recusa(body, expected):
    with pytest.raises(CoverSvgError) as raised:
        compose(body)
    assert expected in str(raised.value)


def test_recusa_outra_folha_e_entidades():
    for source in ('<svg viewBox="0 0 100 100"/>', "<svg/>", "<html/>",
                   '<!DOCTYPE svg [<!ENTITY a "b">]><svg viewBox="0 0 1200 1697"/>'):
        with pytest.raises(CoverSvgError):
            cover_svg.compose(source, TEXT)


def test_textos_do_livro_escapados_e_vazio_some():
    svg = compose("<text>{title}</text><text>{author}</text><text>{subtitle}</text>").svg
    assert ">Finais &amp; &lt;Torres&gt;</text>" in svg
    assert svg.count("<text") == 2


def test_titulo_que_parece_marcador_nao_e_trocado_de_novo():
    assert ">{author}</text>" in compose("<text>{title}</text>", cover.CoverText("{author}", "Ana")).svg


def test_caixa_de_texto_cabe_na_largura_e_na_altura():
    title = cover.CoverText("Um título bem comprido sobre os finais de torres e peões na prática dos torneios", "Ana")
    svg = compose('<text-box x="100" y="200" width="500" height="300" size="150" max-lines="4">{title}</text-box>', title).svg
    lines = cover_raster._TEXT_PARTS.findall(svg)
    assert 1 < len(lines) <= 4
    assert " ".join(line[-1] for line in lines) == title.title
    for _x, y, family, size, weight, _fill, _anchor, _rest, content in lines:
        assert cover_raster.qt_text_width(content, family, float(size), weight or "400") <= 500.5
        assert 200 <= float(y) <= 500


def test_atributos_herdados_e_style_chegam_ao_texto():
    svg = compose('<g fill="#FF0000" style="font-size:80px"><text x="10" y="90">a</text></g>').svg
    text = re.search(r"<text [^>]*>", svg).group(0)
    assert 'fill="#FF0000"' in text and 'font-size="80.0"' in text


def test_avisos_de_texto_fora_e_de_titulo_ausente():
    notes = " ".join(compose('<text x="1150" y="100" font-size="90">{author}</text>').notes)
    assert "sai da folha" in notes and "título" in notes and "autor do livro" not in notes


def test_contraste_medido_no_desenho():
    svg = compose('<rect width="1200" height="1697" fill="#202020"/><text x="100" y="200" fill="#303030">escuro</text>').svg
    (text, ratio, minimum), = cover_raster.text_contrasts(svg)
    assert text == "escuro" and ratio < minimum


def test_figuras_aparecem_no_png(tmp_path):
    from PIL import Image

    photo = tmp_path / "f.png"
    Image.new("RGB", (50, 50), "#00FF00").save(photo)
    svg = compose('<rect width="1200" height="1697" fill="#FFFFFF"/><image href="@image" x="0" y="0" width="400" height="400"/>'
                  '<chess-piece piece="P" x="500" y="0" size="400" fill="#FF0000"/>'
                  '<chess-board x="0" y="500" size="800" light="#0000FF" dark="#0000AA"/>', image_path=str(photo)).svg
    image = cover_raster.svg_to_image(svg, 1200)
    assert image.pixelColor(200, 200).green() > 240 and image.pixelColor(200, 200).red() < 20
    assert image.pixelColor(700, 300).red() > 240 and image.pixelColor(700, 300).green() < 20
    assert image.pixelColor(50, 850).blue() > 160  # casa vazia


def test_capa_propria_em_todos_os_formatos_e_no_livro():
    book_cover = cover_raster.book_cover_from_svg(
        compose('<text x="100" y="200" font-size="90">{title}</text>').svg, TEXT)
    assert book_cover.png.startswith(b"\x89PNG") and book_cover.pdf.startswith(b"%PDF")
    assert "<text" not in book_cover.html_svg and "<path" in book_cover.html_svg
