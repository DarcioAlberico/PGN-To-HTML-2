# -*- coding: utf-8 -*-
"""Fonte de diagrama embutida no DOCX.

O diagrama em fonte e texto na fonte de xadrez. Sem a fonte instalada, o Word mostra
letras soltas ("tMvWlVmT"). As fontes do pacote tem licenca aberta (THIRD_PARTY_NOTICES),
entao o DOCX as leva junto, como o Word faz em Arquivo > Opcoes > Salvar > "Inserir
fontes no arquivo".

Formato (ECMA-376 Parte 1, 17.8.1 e 17.8.3): a fonte vai em word/fonts/*.odttf,
ofuscada (os 32 primeiros bytes passam por XOR com a chave da fonte); word/fontTable.xml
ganha <w:embedRegular r:id=... w:fontKey="{GUID}"/>; word/settings.xml ganha
<w:embedTrueTypeFonts/>; e [Content_Types].xml declara a extensao odttf.
"""
import hashlib
import os
import uuid
import zipfile

from lxml import etree

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
FONT_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/font"
ODTTF_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.obfuscatedFont"

FONT_TABLE = "word/fontTable.xml"
FONT_TABLE_RELS = "word/_rels/fontTable.xml.rels"
SETTINGS = "word/settings.xml"
CONTENT_TYPES = "[Content_Types].xml"

# Filhos de w:settings que vem antes de w:embedTrueTypeFonts na ordem do esquema (CT_Settings).
_SETTINGS_BEFORE_EMBED = {
    f"{{{W_NS}}}{name}" for name in (
        "writeProtection", "view", "zoom", "removePersonalInformation", "removeDateAndTime",
        "doNotDisplayPageBoundaries", "displayBackgroundShape", "printPostScriptOverText",
        "printFractionalCharacterWidth", "printFormsData",
    )
}
# fsType do OS/2: bit 1 (0x0002) = embutir proibido.
_RESTRICTED_LICENSE_EMBEDDING = 0x0002


def _w(name):
    return f"{{{W_NS}}}{name}"


def font_key(font_data):
    """GUID da fonte, derivado do conteudo: o mesmo DOCX sai igual a cada geracao (RNF-05)."""
    return "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, hashlib.sha256(font_data).hexdigest())).upper() + "}"


def obfuscate(font_data, key):
    """Ofuscacao do ECMA-376 (17.8.1): os 32 primeiros bytes da fonte passam por XOR com os
    16 bytes da chave (os digitos hexadecimais do GUID, do ultimo byte para o primeiro).
    A operacao e a propria inversa."""
    key_bytes = bytes.fromhex(key.strip("{}").replace("-", ""))[::-1]
    head = bytes(byte ^ key_bytes[index % 16] for index, byte in enumerate(font_data[:32]))
    return head + font_data[32:]


def embedding_allowed(font_path):
    """A fonte e TrueType e o fsType nao proibe embutir."""
    if not font_path.lower().endswith(".ttf"):
        return False
    try:
        from fontTools.ttLib import TTFont

        return not (TTFont(font_path)["OS/2"].fsType & _RESTRICTED_LICENSE_EMBEDDING)
    except Exception:
        return False  # sem fontTools ou fonte ilegivel: nao embute


def _font_element(font_table, family):
    for element in font_table.findall(_w("font")):
        if element.get(_w("name")) == family:
            return element
    element = etree.SubElement(font_table, _w("font"))
    element.set(_w("name"), family)
    return element


def _add_relationship(rels_xml, target):
    if rels_xml is None:
        root = etree.Element(f"{{{PKG_REL_NS}}}Relationships", nsmap={None: PKG_REL_NS})
    else:
        root = etree.fromstring(rels_xml)
    used = {rel.get("Id") for rel in root}
    number = 1
    while f"rIdFont{number}" in used:
        number += 1
    rel_id = f"rIdFont{number}"
    rel = etree.SubElement(root, f"{{{PKG_REL_NS}}}Relationship")
    rel.set("Id", rel_id)
    rel.set("Type", FONT_REL_TYPE)
    rel.set("Target", target)
    return rel_id, root


def _turn_on_embedding(settings_xml):
    root = etree.fromstring(settings_xml)
    if root.find(_w("embedTrueTypeFonts")) is not None:
        return root
    position = 0
    for index, child in enumerate(root):
        if child.tag in _SETTINGS_BEFORE_EMBED:
            position = index + 1
    root.insert(position, etree.Element(_w("embedTrueTypeFonts")))
    return root


def _declare_odttf(content_types_xml):
    root = etree.fromstring(content_types_xml)
    if not any(child.get("Extension", "").lower() == "odttf" for child in root):
        default = etree.Element(f"{{{CT_NS}}}Default")
        default.set("Extension", "odttf")
        default.set("ContentType", ODTTF_CONTENT_TYPE)
        root.append(default)  # Default e Override em qualquer ordem (xsd:choice)
    return root


def _xml(root):
    return etree.tostring(root, encoding="UTF-8", standalone=True)  # standalone ja poe a declaracao XML


def embed_font(docx_path, font_path, family):
    """Embute font_path no DOCX como a familia `family` (o nome usado nos trechos de texto).
    Devolve False, sem mexer no arquivo, quando a fonte nao pode ser embutida."""
    if not embedding_allowed(font_path):
        return False
    with open(font_path, "rb") as source:
        font_data = source.read()
    with zipfile.ZipFile(docx_path) as package:
        entries = [(info, package.read(info.filename)) for info in package.infolist()]
    files = {info.filename: data for info, data in entries}
    if FONT_TABLE not in files or SETTINGS not in files:
        return False

    key = font_key(font_data)
    stem = os.path.splitext(os.path.basename(font_path))[0]
    font_name = f"fonts/{stem}.odttf"
    rel_id, rels = _add_relationship(files.get(FONT_TABLE_RELS), font_name)

    font_table = etree.fromstring(files[FONT_TABLE])
    element = _font_element(font_table, family)
    for old in element.findall(_w("embedRegular")):
        element.remove(old)
    embed = etree.SubElement(element, _w("embedRegular"))
    embed.set(f"{{{R_NS}}}id", rel_id)
    embed.set(_w("fontKey"), key)

    replaced = {
        FONT_TABLE: _xml(font_table),
        FONT_TABLE_RELS: _xml(rels),
        SETTINGS: _xml(_turn_on_embedding(files[SETTINGS])),
        CONTENT_TYPES: _xml(_declare_odttf(files[CONTENT_TYPES])),
        f"word/{font_name}": obfuscate(font_data, key),
    }
    temporary = docx_path + ".tmp"
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as target:
        written = set()
        for info, data in entries:
            target.writestr(info, replaced.get(info.filename, data))
            written.add(info.filename)
        for name, data in replaced.items():
            if name not in written:
                target.writestr(name, data)
    os.replace(temporary, docx_path)
    return True
