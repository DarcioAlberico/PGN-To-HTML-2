# -*- coding: utf-8 -*-
"""Criador e editor de capas (janela Qt).

Galeria com todos os modelos (cover.list_templates), filtros por grupo, estilo,
paleta e tipografia, favoritos e recentes, sorteio, desfazer e refazer, previa grande e o formulario: titulo e autor
obrigatorios, subtitulo e editora opcionais, imagem do usuario (escolhida ou
arrastada para a janela), posicao do diagrama e ajustes de cor, textura,
fonte, tamanho e alinhamento. "Usar esta capa" so habilita com titulo e
autor preenchidos.

As miniaturas sao desenhadas sob demanda (so as visiveis) com o titulo e o
autor digitados, e guardadas ate o texto ou a imagem mudarem.
"""
import hashlib
import os
import random
import re
import shutil
from collections import OrderedDict
from dataclasses import replace

from PySide6.QtCore import QAbstractListModel, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListView,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

try:
    from . import cover, cover_print, cover_spread
    from . import page_size as page_sizes
    from .cover_history import History
    from .cover_textures import TEXTURES
    from .ui_messages import number, plural
    from .cover_raster import build_spread, svg_to_image, text_contrasts, write_cover_file, write_spread_pdf
except ImportError:
    import cover
    from cover_history import History
    from cover_textures import TEXTURES
    from ui_messages import number, plural
    import cover_print
    import cover_spread
    import page_size as page_sizes
    from cover_raster import build_spread, svg_to_image, text_contrasts, write_cover_file, write_spread_pdf

THUMB_W, THUMB_H = 120, round(120 * cover.HEIGHT / cover.WIDTH)
IMAGE_FILTER = "Imagens (*.png *.jpg *.jpeg *.webp *.bmp *.gif);;Todos (*.*)"
COLOR_FIELDS = (("bg", "Fundo"), ("fg", "Texto"), ("accent", "Destaque"))
EXPORT_FILTERS = "PNG (*.png);;SVG (*.svg);;PDF (*.pdf)"
PRINT_FILTER = "PDF para gráfica: PDF/X-1a, sangria de 3 mm, DesignCraft (*.pdf)"
SPREAD_FILTER = "PDF com sangria de 3 mm (*.pdf)"
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")
# Campos da janela "Capa completa": o desfazer do editor nao mexe neles.
SPREAD_FIELDS = ("back_text", "isbn", "pages", "paper", "spine_mm", "back_color")
# "Restaurar o modelo" nao mexe nestes (sao do livro, nao do modelo).
BOOK_FIELDS = ("image_path", "focus_x", "focus_y", "position", *SPREAD_FIELDS)
RECENT_LIMIT = 12  # modelos em "Usados recentemente"
FAVORITE_LIMIT = 200
ALL_LAYOUTS = "Todos os estilos"
THUMB_FIELDS = ("image_path", "focus_x", "focus_y", "texture", "position")  # valem em qualquer miniatura
# Copia guardada da imagem: "<nome original>-<16 hex do conteudo>.ext" (antes so "<16 hex>.ext").
_STORED_IMAGE = re.compile(r"^(?:(?P<stem>.+)-)?[0-9a-f]{16}(?P<ext>\.[A-Za-z0-9]+)$")


def stored_image_name(original, digest):
    """Nome da copia: o nome original (sem caracteres problematicos) e o resumo do conteudo."""
    stem, ext = os.path.splitext(os.path.basename(original))
    stem = re.sub(r"[^\w\- ().]+", "_", stem)[:40].strip(" _.")
    return (f"{stem}-{digest}" if stem else digest) + ext.lower()


def image_display_name(path):
    """O nome que o usuario reconhece: o original, sem o resumo que a copia guardada leva."""
    name = os.path.basename(path or "")
    match = _STORED_IMAGE.match(name)
    return match.group("stem") + match.group("ext") if match and match.group("stem") else name


def prune_image_store(folder, keep_paths):
    """Apaga as copias de imagem que nenhuma capa usa mais; devolve quantas apagou.

    Cada imagem importada era copiada para a pasta de configuracao e nunca apagada. So mexe em
    arquivos com o nome de copia (resumo do conteudo), nunca em outros que estejam na pasta."""
    keep = {os.path.normcase(os.path.abspath(path)) for path in keep_paths if path}
    removed = 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    for name in names:
        path = os.path.join(folder, name)
        if (_STORED_IMAGE.match(name) and os.path.isfile(path)
                and os.path.normcase(os.path.abspath(path)) not in keep):
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass  # aberta em outro programa: fica para a proxima vez
    return removed


def set_style_property(widget, name, value):
    """Papel lido pela folha unica da aplicacao (ui_theme.build_stylesheet, G4); repolir aplica na hora.
    Antes havia cores fixas por widget, que nao seguiam o modo escuro."""
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def _plain_text(text):
    return " ".join(text.split())


class TemplateModel(QAbstractListModel):
    """Modelos filtrados; a miniatura vem de thumbnail(template) na hora de pintar."""

    def __init__(self, thumbnail, parent=None):
        super().__init__(parent)
        self.thumbnail = thumbnail
        self.templates = []
        self._rows = {}

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.templates)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        template = self.templates[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return template.layout.name
        if role == Qt.ItemDataRole.DecorationRole:
            return self.thumbnail(template)
        if role in (Qt.ItemDataRole.ToolTipRole, Qt.ItemDataRole.AccessibleTextRole):
            return template.name
        if role == Qt.ItemDataRole.UserRole:
            return template.id
        return None

    def set_templates(self, templates):
        self.beginResetModel()
        self.templates = list(templates)
        self._rows = {template.id: row for row, template in enumerate(self.templates)}
        self.endResetModel()

    def refresh_thumbnails(self):
        if self.templates:
            self.dataChanged.emit(self.index(0), self.index(len(self.templates) - 1),
                                  [Qt.ItemDataRole.DecorationRole])

    def row_of(self, template_id):
        return self._rows.get(template_id, -1)


# Miniaturas guardadas (as mais recentes). Cada uma tem ~318 KB; sem limite, percorrer a
# galeria inteira (eram 2.170 modelos) levava o processo de 72 MB a 761 MB.
THUMB_CACHE_SIZE = 200
PREFERRED_SIZE = (1320, 800)
SCREEN_SHARE = 0.95  # deixa a borda da tela e a barra de tarefas a vista


def fit_dialog_size(preferred, available, minimum):
    """Tamanho de abertura: o preferido, limitado a 95% da area livre da tela, nunca abaixo do minimo."""
    return tuple(max(low, min(want, round(free * SCREEN_SHARE)))
                 for want, free, low in zip(preferred, available, minimum, strict=True))


class CoverPreview(QLabel):
    """Previa da capa no tamanho do espaco que tem, sem cortar e na proporcao da capa.

    A largura fixa de antes (420 px) saia cortada em telas menores. A capa e redesenhada a cada
    mudanca de tamanho (alguns milissegundos); o desenho nao aumenta o rotulo (politica Ignored)."""

    def __init__(self, aspect=cover.HEIGHT / cover.WIDTH):
        super().__init__()
        self._svg = ""
        self.aspect = aspect  # altura / largura (a capa completa e mais larga que alta)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.setMinimumSize(240, round(240 * cover.HEIGHT / cover.WIDTH))

    def set_svg(self, svg):
        self._svg = svg
        self._draw()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._draw()

    def _draw(self):
        if not self._svg:
            return
        width = max(1, int(min(self.width(), self.height() / self.aspect)))
        ratio = self.devicePixelRatioF() or 1.0
        pixmap = QPixmap.fromImage(svg_to_image(self._svg, max(1, round(width * ratio))))
        pixmap.setDevicePixelRatio(ratio)
        self.setPixmap(pixmap)


class CoverEditorDialog(QDialog):
    """Resultado depois de exec(): accepted_info (title, author, subtitle, publisher),
    accepted_settings (CoverSettings) ou removed=True. gallery_state() devolve os filtros, a busca e
    os modelos usados, para a janela guardar e passar de volta ao abrir de novo (gallery_state=...)."""

    def __init__(self, parent, info, settings=None, last_dir="", image_store_dir="", gallery_state=None):
        super().__init__(parent)
        self.setWindowTitle("Capa do livro")
        self.last_dir = last_dir or os.path.expanduser("~")
        self.image_store_dir = image_store_dir
        self.had_cover = settings is not None
        self.page_size = getattr(info, "page_size", page_sizes.A4)  # formato do livro, escolhido na janela
        self.settings = replace(settings) if settings else cover.CoverSettings(template_id=cover.default_template_id())
        self.accepted_info = None
        self.accepted_settings = None
        self.removed = False
        self._thumbs = OrderedDict()  # (modelo, textos) -> QIcon, da menos para a mais recente
        self._saved_colors = {}  # paleta -> cores personalizadas deixadas ao trocar de paleta
        self.history = History(self._undoable())
        self.setAcceptDrops(True)
        self._installed_fonts = {name.lower() for name in QFontDatabase.families()}

        self.preview_timer = QTimer(self, singleShot=True, interval=80, timeout=self.update_preview)
        self.thumbs_timer = QTimer(self, singleShot=True, interval=400, timeout=self.refresh_thumbnails)

        layout = QVBoxLayout(self)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_gallery())
        splitter.addWidget(self._build_preview())
        splitter.addWidget(self._build_form(info))
        splitter.setSizes([560, 440, 320])
        layout.addWidget(splitter, 1)
        layout.addLayout(self._build_buttons())

        self._restore_gallery(gallery_state if isinstance(gallery_state, dict) else {})
        self.sync_controls()
        self.validate()
        self.update_preview()
        self._fit_to_screen()
        self._first_focus()

    def _first_focus(self):
        """Foco inicial no campo obrigatorio que falta; com os dois preenchidos, na galeria.

        Antes ia para o primeiro filtro, mesmo com o autor vazio e "Usar esta capa" desabilitado."""
        missing = cover.cover_errors(self.title_edit.text(), self.author_edit.text())
        target = self.title_edit if "title" in missing else self.author_edit if "author" in missing else self.gallery
        target.setFocus(Qt.FocusReason.OtherFocusReason)

    def _fit_to_screen(self):
        """Abre dentro da tela: em 1093 x 650 o editor abria com 1320 x 800 e passava das bordas."""
        free = self.screen().availableGeometry()
        minimum = self.minimumSizeHint()
        self.resize(*fit_dialog_size(PREFERRED_SIZE, (free.width(), free.height()),
                                     (minimum.width(), minimum.height())))

    # ------------------------------------------------------------ montagem

    def _build_gallery(self):
        panel = QWidget()
        box = QVBoxLayout(panel)
        box.setContentsMargins(0, 0, 0, 0)
        title = QLabel(f"Modelos sugeridos ({number(len(cover.list_templates()))})")
        font = title.font()
        font.setPointSizeF(font.pointSizeF() * 12 / 9)  # font.title (§5.2), proporcional ao tamanho do texto
        font.setWeight(QFont.Weight.DemiBold)
        title.setFont(font)
        # Busca na linha do titulo (uma linha a mais nao caberia em 1093 x 650).
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Buscar…")
        self.search_edit.setToolTip("Busca pelo nome do estilo, da paleta ou da tipografia (ex.: medalhão vinho).")
        self.search_edit.setMinimumWidth(100)
        self.search_edit.setAccessibleName("Buscar modelo")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.apply_filters)
        title_row = QHBoxLayout()
        title_row.addWidget(title)
        title_row.addStretch(1)
        title_row.addWidget(self.search_edit, 1)
        box.addLayout(title_row)

        filters = QFormLayout()
        self.category_filter = self._filter_combo("Todos os grupos", [(name, key) for key, name in cover.CATEGORIES])
        self.category_filter.currentIndexChanged.disconnect(self.apply_filters)
        self.category_filter.currentIndexChanged.connect(self.on_category_changed)
        self.layout_filter = self._filter_combo(ALL_LAYOUTS, self._layout_items(""))
        self.palette_filter = self._filter_combo("Todas as paletas", [(p.name, p.id) for p in cover.PALETTES])
        self.type_filter = self._filter_combo("Todas as tipografias", [(t.name, t.id) for t in cover.TYPEPAIRS])
        filters.addRow("&Grupo:", self.category_filter)
        filters.addRow("&Estilo:", self.layout_filter)
        filters.addRow("&Paleta:", self.palette_filter)
        filters.addRow("Ti&pografia:", self.type_filter)
        self.recent_check = QCheckBox("Recentes")
        self.recent_check.setAccessibleName("Só modelos usados recentemente")
        self.recent_check.toggled.connect(self.apply_filters)
        self.favorite_check = QCheckBox("Favoritos")
        self.favorite_check.setAccessibleName("Só modelos favoritos")
        self.favorite_check.toggled.connect(self.apply_filters)
        checks = QHBoxLayout()
        checks.addWidget(self.favorite_check)
        checks.addWidget(self.recent_check)
        checks.addStretch(1)
        filters.addRow(checks)  # linha inteira: com a coluna dos rotulos a galeria ficava larga demais
        box.addLayout(filters)

        self.count_label = QLabel()
        self.random_button = QPushButton("Su&rpreenda-me")
        self.random_button.setToolTip("Sorteia um dos modelos da galeria, com os filtros escolhidos.")
        self.random_button.clicked.connect(self.pick_random)
        count_row = QHBoxLayout()
        count_row.addWidget(self.count_label, 1)
        count_row.addWidget(self.random_button)
        box.addLayout(count_row)

        self.model = TemplateModel(self.thumbnail, self)
        self.gallery = QListView()
        self.gallery.setAccessibleName("Modelos de capa")
        self.gallery.setViewMode(QListView.ViewMode.IconMode)
        self.gallery.setIconSize(QSize(THUMB_W, THUMB_H))
        self.gallery.setGridSize(QSize(THUMB_W + 22, THUMB_H + 40))
        self.gallery.setResizeMode(QListView.ResizeMode.Adjust)
        self.gallery.setMovement(QListView.Movement.Static)
        self.gallery.setUniformItemSizes(True)
        self.gallery.setWordWrap(True)
        self.gallery.setSpacing(4)
        self.gallery.setModel(self.model)
        self.gallery.selectionModel().currentChanged.connect(self.on_template_selected)
        box.addWidget(self.gallery, 1)
        return panel

    @staticmethod
    def _layout_items(category):
        return [(layout.name, layout.id) for layout in cover.LAYOUTS if category in ("", layout.category)]

    def _filter_combo(self, all_label, items):
        combo = QComboBox()
        # O nome mais comprido da lista nao manda na largura da galeria (a lista aberta mostra tudo).
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(18)
        combo.addItem(all_label, "")
        for label, value in items:
            combo.addItem(label, value)
        combo.currentIndexChanged.connect(self.apply_filters)
        return combo

    def _build_preview(self):
        panel = QWidget()
        box = QVBoxLayout(panel)
        box.setContentsMargins(8, 0, 8, 0)
        self.preview_label = CoverPreview()
        self.preview_label.setAccessibleName("Prévia da capa")
        box.addWidget(self.preview_label, 1)
        self.template_name_label = QLabel()
        self.template_name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.template_name_label.setWordWrap(True)
        self.undo_button = self._tool_button("↶", "Desfazer (Ctrl+Z)", self.undo)
        self.redo_button = self._tool_button("↷", "Refazer (Ctrl+Y)", self.redo)
        self.favorite_button = self._tool_button("☆", "Guardar nos favoritos", self.toggle_favorite)
        for sequence, action in ((QKeySequence.StandardKey.Undo, self.undo), (QKeySequence.StandardKey.Redo, self.redo)):
            QShortcut(sequence, self, activated=action)  # num campo de texto, o Ctrl+Z e o do proprio campo
        name_row = QHBoxLayout()
        name_row.addWidget(self.undo_button)
        name_row.addWidget(self.redo_button)
        name_row.addWidget(self.template_name_label, 1)
        name_row.addWidget(self.favorite_button)
        box.addLayout(name_row)
        self.contrast_label = QLabel()
        self.contrast_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.contrast_label.setWordWrap(True)
        set_style_property(self.contrast_label, "role", "warning")
        box.addWidget(self.contrast_label)
        return panel

    @staticmethod
    def _tool_button(symbol, name, action):
        button = QToolButton()
        button.setText(symbol)
        button.setToolTip(name)
        button.setAccessibleName(name)
        button.clicked.connect(lambda _checked=False: action())
        return button

    def _build_form(self, info):
        panel = QWidget()
        box = QVBoxLayout(panel)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self._build_texts_box(info))
        box.addWidget(self._build_image_box())
        box.addWidget(self._build_custom_box())
        box.addStretch(1)
        return panel

    def _build_texts_box(self, info):
        """Titulo, subtitulo, autor e editora, com os avisos dos obrigatorios."""
        texts = QGroupBox("Textos da capa")
        form = QFormLayout(texts)
        self.title_edit = QLineEdit(info.title or "")
        self.subtitle_edit = QLineEdit(getattr(info, "subtitle", "") or "")
        self.author_edit = QLineEdit(info.author or "")
        self.publisher_edit = QLineEdit(getattr(info, "publisher", "") or "")
        self.title_error = QLabel()
        self.author_error = QLabel()
        for label in (self.title_error, self.author_error):
            set_style_property(label, "role", "error")
            label.setWordWrap(True)
        self.title_edit.setPlaceholderText("obrigatório")
        self.author_edit.setPlaceholderText("obrigatório")
        self.publisher_edit.setPlaceholderText("opcional")
        self.subtitle_edit.setPlaceholderText("opcional")
        form.addRow("&Título *", self.title_edit)
        form.addRow("", self.title_error)
        form.addRow("&Subtítulo", self.subtitle_edit)
        form.addRow("&Autor *", self.author_edit)
        form.addRow("", self.author_error)
        form.addRow("&Editora", self.publisher_edit)
        note = QLabel("* obrigatório: título e autor aparecem na capa e nos metadados do livro.")
        note.setWordWrap(True)
        set_style_property(note, "role", "note")
        form.addRow(note)
        for edit in (self.title_edit, self.subtitle_edit, self.author_edit, self.publisher_edit):
            edit.textChanged.connect(self.on_text_changed)
        return texts

    def _build_image_box(self):
        """Importar e remover a imagem, texto sobre ela, escurecer e enquadrar."""
        image_box = QGroupBox("Imagem")
        image_layout = QVBoxLayout(image_box)
        row = QHBoxLayout()
        self.import_button = QPushButton("&Importar imagem…")
        self.import_button.clicked.connect(self.import_image)
        self.remove_image_button = QPushButton("Remover imagem")
        self.remove_image_button.clicked.connect(self.remove_image)
        row.addWidget(self.import_button)
        row.addWidget(self.remove_image_button)
        image_layout.addLayout(row)
        self.image_label = QLabel()
        self.image_label.setWordWrap(True)
        image_layout.addWidget(self.image_label)
        self.show_text_check = QCheckBox("Escrever título e autor sobre a imagem")
        self.show_text_check.toggled.connect(self.on_adjustment_changed)
        image_layout.addWidget(self.show_text_check)
        overlay_row = QHBoxLayout()
        overlay_row.addWidget(QLabel("Escurecer sob o texto:"))
        self.overlay_slider = QSlider(Qt.Orientation.Horizontal)
        self.overlay_slider.setRange(0, 90)
        self.overlay_slider.setAccessibleName("Escurecer a imagem sob o texto")
        self.overlay_slider.valueChanged.connect(self.on_adjustment_changed)
        overlay_row.addWidget(self.overlay_slider)
        image_layout.addLayout(overlay_row)
        # Enquadramento: que parte da foto fica quando ela e recortada para caber na caixa do modelo.
        # Uma linha so: o editor precisa caber em 1093 x 650.
        self.focus_sliders = {}
        focus_row = QHBoxLayout()
        focus_row.addWidget(QLabel("Enquadrar:"))
        for field, arrow, accessible in (("focus_x", "↔", "Enquadramento horizontal da imagem"),
                                         ("focus_y", "↕", "Enquadramento vertical da imagem")):
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            slider.setAccessibleName(accessible)
            slider.setToolTip("Escolhe a parte da imagem que aparece quando ela é recortada para o modelo.")
            slider.valueChanged.connect(self.on_adjustment_changed)
            focus_row.addWidget(QLabel(arrow))
            focus_row.addWidget(slider, 1)
            self.focus_sliders[field] = slider
        image_layout.addLayout(focus_row)
        return image_box

    def _build_custom_box(self):
        """Cores, fonte, tamanho e alinhamento do titulo, e restaurar o modelo."""
        custom = QGroupBox("Personalizar")
        custom_form = QFormLayout(custom)
        colors = QHBoxLayout()
        self.color_buttons = {}
        for name, label in COLOR_FIELDS:
            button = QPushButton(label)
            button.setAccessibleName(f"Cor: {label}")
            button.clicked.connect(lambda _checked=False, field=name, text=label: self.choose_color(field, text))
            colors.addWidget(button)
            self.color_buttons[name] = button
        custom_form.addRow("Cores:", colors)
        self.font_combo = QComboBox()
        self.font_combo.addItem("(a do modelo)", "")
        for family in cover.TITLE_FONTS:
            if family.lower() in self._installed_fonts:
                self.font_combo.addItem(family, family)
        self.font_combo.currentIndexChanged.connect(self.on_adjustment_changed)
        custom_form.addRow("&Fonte do título:", self.font_combo)
        self.scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(50, 160)
        self.scale_slider.setAccessibleName("Tamanho do título em porcentagem")
        self.scale_slider.valueChanged.connect(self.on_adjustment_changed)
        self.scale_label = QLabel()
        scale_row = QHBoxLayout()
        scale_row.addWidget(self.scale_slider)
        scale_row.addWidget(self.scale_label)
        custom_form.addRow("Tamanho do título:", scale_row)
        self.align_combo = QComboBox()
        for label, value in (("(modelo)", ""), ("Esquerda", "left"), ("Centro", "center"), ("Direita", "right")):
            self.align_combo.addItem(label, value)
        self.align_combo.currentIndexChanged.connect(self.on_adjustment_changed)
        # Alinhamento e textura na mesma linha, e os dois botoes tambem: o editor precisa caber em 1093 x 650.
        self.texture_combo = QComboBox()
        self.texture_combo.setAccessibleName("Textura do fundo")
        self.texture_combo.addItem("Fundo liso", "")
        for texture_id, (name, *_rest) in TEXTURES.items():
            self.texture_combo.addItem(name, texture_id)
        self.texture_combo.currentIndexChanged.connect(self.on_adjustment_changed)
        for combo in (self.align_combo, self.texture_combo):  # dois lado a lado: encolhem se faltar largura
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(6)
        align_row = QHBoxLayout()
        align_row.addWidget(self.align_combo, 1)
        align_row.addWidget(self.texture_combo, 1)
        align_label = QLabel("A&linhar e fundo:")  # addRow com um layout nao liga o atalho a nenhum campo
        align_label.setBuddy(self.align_combo)
        custom_form.addRow(align_label, align_row)
        self.position_button = QPushButton("Posição…")
        self.position_button.clicked.connect(self.choose_position)
        reset = QPushButton("Restaurar o modelo")
        reset.clicked.connect(self.reset_adjustments)
        buttons = QHBoxLayout()
        buttons.addWidget(self.position_button)
        buttons.addWidget(reset)
        custom_form.addRow(buttons)
        return custom

    def _build_buttons(self):
        row = QHBoxLayout()
        export_button = QPushButton("E&xportar capa…")
        export_button.setToolTip("Grava só a capa em PNG, SVG ou PDF"
                                 + (" (ou PDF/X-1a para gráfica)" if cover_print.find_designcraft() else ""))
        export_button.clicked.connect(self.export_cover)
        row.addWidget(export_button)
        spread_button = QPushButton("Capa &completa…")
        spread_button.setToolTip("Contracapa, lombada e capa num PDF só, para a gráfica imprimir o livro")
        spread_button.clicked.connect(self.open_full_cover)
        row.addWidget(spread_button)
        if self.had_cover:
            remove_button = QPushButton("Livro sem capa")
            remove_button.clicked.connect(self.remove_cover)
            row.addWidget(remove_button)
        row.addStretch(1)
        self.status_label = QLabel()
        row.addWidget(self.status_label)
        row.addStretch(1)
        cancel = QPushButton("Cancelar")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.ok_button = QPushButton("&Usar esta capa")
        self.ok_button.setDefault(True)
        self.ok_button.clicked.connect(self.accept_cover)
        row.addWidget(self.ok_button)
        return row

    # ------------------------------------------------------------ estado

    def cover_text(self):
        return cover.CoverText(
            title=_plain_text(self.title_edit.text()),
            author=_plain_text(self.author_edit.text()),
            subtitle=_plain_text(self.subtitle_edit.text()),
            publisher=_plain_text(self.publisher_edit.text()),
        )

    def _sample_text(self):
        """Texto da previa: com titulo ou autor vazios, um exemplo no lugar (a capa final exige os dois)."""
        text = self.cover_text()
        return replace(text, title=text.title or "Título do livro", author=text.author or "Nome do autor")

    def current_template(self):
        return cover.get_template(self.settings.template_id) or cover.list_templates()[0]

    def sync_controls(self):
        """Controles a partir de self.settings (sem disparar redesenhos em cascata)."""
        widgets = (self.show_text_check, self.overlay_slider, self.font_combo, self.scale_slider, self.align_combo,
                   self.texture_combo,
                   *self.focus_sliders.values())
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self.show_text_check.setChecked(self.settings.show_text)
            self.overlay_slider.setValue(round(self.settings.overlay * 100))
            for field, slider in self.focus_sliders.items():
                slider.setValue(round(getattr(self.settings, field) * 100))
            index = self.font_combo.findData(self.settings.title_family)
            self.font_combo.setCurrentIndex(max(index, 0))
            self.scale_slider.setValue(round(self.settings.title_scale * 100))
            self.align_combo.setCurrentIndex(max(self.align_combo.findData(self.settings.align), 0))
            self.texture_combo.setCurrentIndex(max(self.texture_combo.findData(self.settings.texture), 0))
        finally:
            for widget in widgets:
                widget.blockSignals(False)
        self.scale_label.setText(f"{self.scale_slider.value()}%")
        self._sync_image_controls()
        self._sync_color_buttons()
        self._sync_position_button()
        self._sync_favorite_button()

    def _sync_position_button(self):
        usable = self.current_template().layout.uses_position
        self.position_button.setEnabled(usable)
        names = ", ".join(f"“{layout.name}”" for layout in cover.LAYOUTS if layout.uses_position)
        self.position_button.setToolTip("Escolhe a posição do diagrama da capa (FEN)." if usable
                                        else f"Só nos estilos com diagrama: {names}.")

    def _sync_favorite_button(self):
        favorite = self.settings.template_id in self.favorite_ids
        name = "Tirar dos favoritos" if favorite else "Guardar nos favoritos"
        self.favorite_button.setText("★" if favorite else "☆")
        self.favorite_button.setToolTip(name)
        self.favorite_button.setAccessibleName(name)

    def _sync_image_controls(self):
        has_image = bool(self.settings.image_path)
        self.image_label.setText(image_display_name(self.settings.image_path) if has_image else
                                 "Nenhuma imagem. Os modelos com foto mostram um fundo de exemplo.")
        self.remove_image_button.setEnabled(has_image)
        uses_image = self.current_template().layout.uses_image
        self.show_text_check.setEnabled(uses_image)
        self.overlay_slider.setEnabled(uses_image and self.settings.show_text)
        for slider in self.focus_sliders.values():
            slider.setEnabled(uses_image and has_image)

    def _sync_color_buttons(self):
        palette = cover.resolve_palette(self.current_template(), self.settings)
        for name, label in COLOR_FIELDS:
            color = getattr(palette, name)
            # O fundo e a cor escolhida (dado, nao tema); a borda vem da folha: grossa se personalizada.
            set_style_property(self.color_buttons[name], "swatch", "custom" if getattr(self.settings, name) else "model")
            self.color_buttons[name].setStyleSheet(
                f"QPushButton {{ background:{color}; color:{cover.readable_on(color)}; padding:4px 8px; }}"
            )
            self.color_buttons[name].setToolTip(f"{label}: {color}" + (" (personalizada)" if getattr(
                self.settings, name) else " (do modelo)"))

    def validate(self):
        errors = cover.cover_errors(self.title_edit.text(), self.author_edit.text())
        for field, edit, label in (("title", self.title_edit, self.title_error),
                                   ("author", self.author_edit, self.author_error)):
            message = errors.get(field, "")
            label.setText(message)
            label.setVisible(bool(message))
            set_style_property(edit, "invalid", "true" if message else "false")
            edit.setAccessibleDescription(message)
        self.ok_button.setEnabled(not errors)
        self.ok_button.setToolTip("Preencha o título e o autor." if errors else "")
        return not errors

    # ------------------------------------------------------------ galeria

    def thumbnail(self, template):
        key = (template.id, self._thumb_key())
        icon = self._thumbs.get(key)
        if icon is not None:
            self._thumbs.move_to_end(key)
        else:
            settings = cover.CoverSettings(template_id=template.id,
                                           **{name: getattr(self.settings, name) for name in THUMB_FIELDS})
            svg = cover.render_cover_svg(settings, self._sample_text())
            image = svg_to_image(svg, THUMB_W * 2)
            pixmap = QPixmap.fromImage(image)
            pixmap.setDevicePixelRatio(2.0)
            icon = QIcon(pixmap)
            icon.addPixmap(pixmap, QIcon.Mode.Selected)  # sem o tom azul da selecao sobre a capa
            self._thumbs[key] = icon
            while len(self._thumbs) > THUMB_CACHE_SIZE:
                self._thumbs.popitem(last=False)
        return icon

    def _thumb_key(self):
        return (self._sample_text(), *(getattr(self.settings, name) for name in THUMB_FIELDS))

    def refresh_thumbnails(self):
        key = self._thumb_key()
        self._thumbs = OrderedDict((k, v) for k, v in self._thumbs.items() if k[1] == key)
        self.model.refresh_thumbnails()

    def filtered_templates(self):
        candidates = cover.list_templates()
        # Recentes: na ordem de uso; favoritos: na ordem em que foram guardados (o ultimo primeiro).
        for check, ids in ((self.recent_check, self.recent_ids), (self.favorite_check, self.favorite_ids)):
            if check.isChecked():
                allowed = {template.id for template in candidates}
                candidates = [cover.get_template(template_id) for template_id in ids if template_id in allowed]
        return cover.filter_templates(candidates, self.layout_filter.currentData(), self.palette_filter.currentData(),
                                      self.type_filter.currentData(), query=self.search_edit.text(),
                                      category=self.category_filter.currentData())

    def on_category_changed(self, *_args):
        self._fill_layout_filter()
        self.apply_filters()

    def _fill_layout_filter(self):
        """Lista de estilos so com os do grupo escolhido; o estilo marcado fica, se for do grupo."""
        chosen = self.layout_filter.currentData()
        blocked = self.layout_filter.blockSignals(True)
        self.layout_filter.clear()
        for name, layout_id in [(ALL_LAYOUTS, ""), *self._layout_items(self.category_filter.currentData())]:
            self.layout_filter.addItem(name, layout_id)
        self.layout_filter.setCurrentIndex(max(self.layout_filter.findData(chosen), 0))
        self.layout_filter.blockSignals(blocked)

    # Filtros lembrados entre uma abertura e outra (antes a galeria sempre voltava ao comeco).
    # O grupo vem antes do estilo: e ele que enche a lista de estilos.
    _FILTER_KEYS = (("category", "category_filter"), ("layout", "layout_filter"), ("palette", "palette_filter"), ("type", "type_filter"))

    def gallery_state(self):
        state = {key: getattr(self, combo).currentData() for key, combo in self._FILTER_KEYS}
        state.update(recent_only=self.recent_check.isChecked(), favorite_only=self.favorite_check.isChecked(),
                     search=self.search_edit.text(), recent=list(self.recent_ids), favorites=list(self.favorite_ids))
        return state

    @staticmethod
    def _saved_ids(state, key, limit):
        """Modelos gravados (recentes ou favoritos): so ids que ainda existem, sem repetir, ate limit."""
        saved = state.get(key)
        return list(dict.fromkeys(
            template_id for template_id in (saved if isinstance(saved, list) else [])
            if isinstance(template_id, str) and cover.get_template(template_id)))[:limit]

    def _restore_gallery(self, state):
        self.recent_ids = self._saved_ids(state, "recent", RECENT_LIMIT)
        self.favorite_ids = self._saved_ids(state, "favorites", FAVORITE_LIMIT)
        self._sync_favorite_check()
        self.recent_check.setEnabled(bool(self.recent_ids))
        self.recent_check.setToolTip("Os últimos modelos que você usou." if self.recent_ids
                                     else "Nenhuma capa usada ainda.")
        widgets = (self.category_filter, self.layout_filter, self.palette_filter, self.type_filter,
                   self.recent_check, self.favorite_check, self.search_edit)
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self._set_saved_filters(state)
            if self.settings.template_id not in {t.id for t in self.filtered_templates()}:
                self._clear_filters()  # a capa atual precisa estar a vista na galeria
        finally:
            for widget in widgets:
                widget.blockSignals(False)
        self.apply_filters()

    def _set_saved_filters(self, state):
        """Poe nos controles os filtros gravados; valor estranho vira "todos" ou vazio."""
        if state.get("image_only") is True:  # gravado antes dos grupos: era a caixa "So modelos com imagem"
            state = {"category": "imagem", **state}
        for key, combo in self._FILTER_KEYS:
            getattr(self, combo).setCurrentIndex(max(getattr(self, combo).findData(state.get(key) or ""), 0))
            if key == "category":
                self._fill_layout_filter()
        self.favorite_check.setChecked(state.get("favorite_only") is True and bool(self.favorite_ids))
        self.recent_check.setChecked(state.get("recent_only") is True and bool(self.recent_ids))
        search = state.get("search")
        self.search_edit.setText(search if isinstance(search, str) else "")

    def _clear_filters(self):
        for _key, combo in self._FILTER_KEYS:
            getattr(self, combo).setCurrentIndex(0)
        self._fill_layout_filter()
        self.favorite_check.setChecked(False)
        self.recent_check.setChecked(False)
        self.search_edit.clear()

    def showEvent(self, event):
        super().showEvent(event)
        # Ao abrir, a galeria mostra o modelo atual (o scrollTo de antes do show nao tem efeito).
        QTimer.singleShot(0, lambda: self.gallery.scrollTo(self.gallery.currentIndex(),
                                                           QListView.ScrollHint.PositionAtCenter))

    def apply_filters(self, *_args):
        templates = self.filtered_templates()
        self.model.set_templates(templates)
        self.random_button.setEnabled(bool(templates))
        self.count_label.setText(plural(len(templates), "modelo", "modelos") if templates else "Nenhum modelo com esses filtros.")
        self.select_in_gallery(self.settings.template_id)

    def select_in_gallery(self, template_id):
        row = self.model.row_of(template_id)
        if row < 0:
            return
        index = self.model.index(row)
        self.gallery.selectionModel().blockSignals(True)
        self.gallery.setCurrentIndex(index)
        self.gallery.selectionModel().blockSignals(False)
        self.gallery.scrollTo(index)

    def on_template_selected(self, current, _previous):
        template_id = current.data(Qt.ItemDataRole.UserRole) if current.isValid() else None
        if not template_id or template_id == self.settings.template_id:
            return
        self.settings = replace(self.settings, template_id=template_id, **self._colors_for(template_id))
        self.sync_controls()
        self.preview_timer.start()

    def pick_random(self):
        """Sorteia um modelo da galeria filtrada, diferente do atual."""
        rows = [row for row, template in enumerate(self.model.templates) if template.id != self.settings.template_id]
        if rows:
            self.gallery.setCurrentIndex(self.model.index(random.choice(rows)))

    def toggle_favorite(self):
        template_id = self.settings.template_id
        if template_id in self.favorite_ids:
            self.favorite_ids.remove(template_id)
        else:
            self.favorite_ids = [template_id, *self.favorite_ids][:FAVORITE_LIMIT]
        self._sync_favorite_button()
        self._sync_favorite_check()

    def _sync_favorite_check(self):
        """Sem favoritos, a caixa desmarca (a galeria volta inteira) e fica desabilitada."""
        self.favorite_check.setEnabled(bool(self.favorite_ids))
        self.favorite_check.setToolTip("Os modelos que você guardou com ☆." if self.favorite_ids
                                       else "Nenhum favorito: use o botão ☆ sob a prévia.")
        if not self.favorite_check.isChecked():
            return
        if self.favorite_ids:
            self.apply_filters()
        else:
            self.favorite_check.setChecked(False)

    # ------------------------------------------------------------ desfazer

    def _undoable(self):
        """As escolhas que o desfazer cobre: tudo menos a capa completa, que tem a janela dela."""
        blank = cover.CoverSettings()
        return replace(self.settings, **{name: getattr(blank, name) for name in SPREAD_FIELDS})

    def undo(self):
        self._restore(self.history.undo())

    def redo(self):
        self._restore(self.history.redo())

    def _restore(self, settings):
        if settings is None:
            return
        old_key = self._thumb_key()
        self.settings = replace(settings, **{name: getattr(self.settings, name) for name in SPREAD_FIELDS})
        self.status_label.setText("")
        self.sync_controls()
        self.select_in_gallery(self.settings.template_id)
        if self._thumb_key() != old_key:
            self.refresh_thumbnails()
        self.update_preview()

    def _remember(self):
        self.history.push(self._undoable())
        self.undo_button.setEnabled(self.history.can_undo)
        self.redo_button.setEnabled(self.history.can_redo)

    def _colors_for(self, template_id):
        """Cores personalizadas ao trocar de modelo: ficam se a paleta e a mesma (mudou so o desenho ou
        a fonte); com outra paleta, ficam guardadas e voltam quando ela for escolhida de novo.

        Antes, clicar em outro modelo descartava as cores escolhidas, sem aviso."""
        old = self.current_template().palette
        new = (cover.get_template(template_id) or self.current_template()).palette
        colors = {name: getattr(self.settings, name) for name, _label in COLOR_FIELDS}
        if new.id == old.id:
            return colors
        if any(colors.values()):
            self._saved_colors[old.id] = colors
            self.status_label.setText(f"Suas cores ficam guardadas: voltam ao escolher de novo a paleta “{old.name}”.")
        else:
            self._saved_colors.pop(old.id, None)
            self.status_label.setText("")
        return self._saved_colors.get(new.id, dict.fromkeys(colors, ""))

    # ------------------------------------------------------------ edicao

    def on_text_changed(self, *_args):
        self.validate()
        self.preview_timer.start()
        self.thumbs_timer.start()

    def on_adjustment_changed(self, *_args):
        thumb_key = self._thumb_key()
        self.settings = replace(
            self.settings,
            show_text=self.show_text_check.isChecked(),
            overlay=self.overlay_slider.value() / 100,
            title_family=self.font_combo.currentData() or "",
            title_scale=self.scale_slider.value() / 100,
            align=self.align_combo.currentData() or "",
            texture=self.texture_combo.currentData() or "",
            focus_x=self.focus_sliders["focus_x"].value() / 100,
            focus_y=self.focus_sliders["focus_y"].value() / 100,
        )
        self.scale_label.setText(f"{self.scale_slider.value()}%")
        self._sync_image_controls()
        self.preview_timer.start()
        if thumb_key != self._thumb_key():
            self.thumbs_timer.start()  # as miniaturas usam o mesmo enquadramento e a mesma textura

    def choose_color(self, field, label):
        palette = cover.resolve_palette(self.current_template(), self.settings)
        color = QColorDialog.getColor(QColor(getattr(palette, field)), self, f"Cor: {label}")
        if not color.isValid():
            return
        self.settings = replace(self.settings, **{field: color.name().upper()})
        self._sync_color_buttons()
        self.preview_timer.start()

    def choose_position(self):
        """Pede o FEN ate ele ser valido; vazio volta a posicao do modelo."""
        text = self.settings.position
        while True:
            text, accepted = QInputDialog.getText(
                self, "Posição do diagrama", "FEN da posição (vazio: a do modelo):", text=text)
            if not accepted:
                return
            text = _plain_text(text)
            if not text or cover.read_position(text):
                break
            QMessageBox.warning(self, "Posição do diagrama",
                                "Não foi possível ler essa posição. Cole o FEN inteiro ou só a parte das peças, "
                                "como em “8/8/4k3/8/4P3/4K3/8/8”.")
        self.settings = replace(self.settings, position=text)
        self.refresh_thumbnails()
        self.preview_timer.start()

    def reset_adjustments(self):
        self.settings = cover.CoverSettings(template_id=self.settings.template_id,
                                            **{name: getattr(self.settings, name) for name in BOOK_FIELDS})
        self.sync_controls()
        self.refresh_thumbnails()
        self.preview_timer.start()

    @staticmethod
    def _dropped_image(mime):
        """Caminho da primeira imagem entre os arquivos arrastados, ou vazio."""
        paths = [url.toLocalFile() for url in mime.urls()]
        return next((path for path in paths if path.lower().endswith(IMAGE_SUFFIXES)), "")

    def dragEnterEvent(self, event):
        if self._dropped_image(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = self._dropped_image(event.mimeData())
        if path:
            event.acceptProposedAction()
            self.set_image(path)

    def import_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Importar imagem da capa", self.last_dir, IMAGE_FILTER)
        if path:
            self.set_image(path)

    def set_image(self, path):
        problem = cover.check_image(path)
        if problem:
            QMessageBox.warning(self, "Imagem da capa", problem)
            return False
        self.last_dir = os.path.dirname(path)
        stored = self._store_image(path)
        template = self.current_template()
        if not template.layout.uses_image:
            # A imagem so aparece nos modelos com foto: passa para um deles, com a mesma paleta e fonte.
            template_id = f"foto-cheia.{template.palette.id}.{template.typepair.id}"
            self.settings = replace(self.settings, template_id=template_id)  # mesma paleta: cores ficam
            self.select_in_gallery(template_id)
        self.settings = replace(self.settings, image_path=stored, focus_x=0.5, focus_y=0.5)  # outra foto: centro
        self.status_label.setText("Imagem importada: os modelos com foto usam a sua imagem.")
        self.sync_controls()
        self.refresh_thumbnails()
        self.preview_timer.start()
        return True

    def _store_image(self, path):
        """Copia a imagem para a pasta do programa, para a capa nao quebrar se o original sumir."""
        if not self.image_store_dir:
            return os.path.abspath(path)
        try:
            with open(path, "rb") as file_obj:
                digest = hashlib.sha1(file_obj.read()).hexdigest()[:16]
            os.makedirs(self.image_store_dir, exist_ok=True)
            target = os.path.join(self.image_store_dir, stored_image_name(path, digest))
            if not os.path.isfile(target):
                shutil.copyfile(path, target)
            return target
        except OSError:
            return os.path.abspath(path)

    def remove_image(self):
        self.settings = replace(self.settings, image_path="")
        self.status_label.setText("")
        self.sync_controls()
        self.refresh_thumbnails()
        self.preview_timer.start()

    def update_preview(self):
        self._remember()
        template = self.current_template()
        svg = cover.render_cover_svg(self.settings, self._sample_text())
        self.preview_label.set_svg(svg)
        self.template_name_label.setText(template.name)
        self.preview_label.setToolTip(cover.alt_text(self._sample_text()))
        self.contrast_label.setText(self._contrast_warning(template, svg))

    def _contrast_warning(self, template, svg):
        """Aviso quando algum texto fica ilegivel sobre o que esta atras dele (foto, cor, desenho).

        Medido na capa de verdade (cover_raster.text_contrasts), e nao so nas cores escolhidas: texto
        branco sobre foto clara sem escurecer passava sem aviso."""
        low = [(ratio / minimum, content, ratio, minimum) for content, ratio, minimum in text_contrasts(svg)
               if ratio < minimum]
        if not low:
            return ""
        _share, content, ratio, minimum = min(low)
        hint = ("Aumente “Escurecer sob o texto”." if template.layout.uses_image and self.settings.show_text
                else "Ajuste as cores.")
        ratio_text = f"{ratio:.1f}".replace(".", ",")
        minimum_text = f"{minimum:.1f}".replace(".", ",")
        return f"Contraste baixo: “{content}” fica em {ratio_text}:1 (o mínimo é {minimum_text}:1). {hint}"

    # ------------------------------------------------------------ saida

    def accept_cover(self):
        if not self.validate():
            self.title_edit.setFocus() if self.title_error.text() else self.author_edit.setFocus()
            return
        self.accepted_info = self.cover_text()
        self.accepted_settings = replace(self.settings)
        self.recent_ids = [self.settings.template_id] + [
            template_id for template_id in self.recent_ids if template_id != self.settings.template_id
        ][: RECENT_LIMIT - 1]
        self.accept()

    def remove_cover(self):
        self.removed = True
        self.accepted_info = self.cover_text()
        self.accept()

    def open_full_cover(self):
        if not self.validate():
            QMessageBox.warning(self, "Capa do livro", "Preencha o título e o autor antes de montar a capa completa.")
            return
        dialog = FullCoverDialog(self, self.settings, self.cover_text(), self.last_dir, self.page_size)
        dialog.exec()
        self.settings = replace(self.settings, **{name: getattr(dialog.settings, name) for name in BOOK_FIELDS})
        self.last_dir = dialog.last_dir

    def export_cover(self):
        if not self.validate():
            QMessageBox.warning(self, "Capa do livro", "Preencha o título e o autor antes de exportar a capa.")
            return
        designcraft = cover_print.find_designcraft()
        filters = EXPORT_FILTERS + (";;" + PRINT_FILTER if designcraft else "")
        path, chosen = QFileDialog.getSaveFileName(self, "Exportar capa", os.path.join(self.last_dir, "capa.png"),
                                                   filters)
        if not path:
            return
        text = self.cover_text()
        svg = cover.render_cover_svg(self.settings, text)
        try:
            if chosen == PRINT_FILTER:
                self.status_label.setText("Gerando o PDF para gráfica no DesignCraft…")
                self.repaint()
                cover_print.write_print_pdf(svg, path, text.title, text.author, cli=designcraft,
                                            page_size=self.page_size)
            else:
                write_cover_file(svg, path, title=text.title,
                                 page_mm=page_sizes.PAGE_SIZES[self.page_size].size_mm)
        except Exception as exc:  # erro de disco, de formato ou do DesignCraft: mostrar e seguir
            self.status_label.setText("")
            QMessageBox.critical(self, "Exportar capa", str(exc))
            return
        self.last_dir = os.path.dirname(path)
        self.status_label.setText(f"Capa exportada: {os.path.basename(path)}")


class FullCoverDialog(QDialog):
    """Capa completa para grafica: contracapa (sinopse, ISBN), lombada e capa num PDF com sangria.

    Depois de exec(), settings traz as escolhas (paginas, papel, lombada, sinopse, ISBN, cor da
    contracapa); a janela do editor as guarda junto com a capa."""

    def __init__(self, parent, settings, text, last_dir="", page_size=page_sizes.A4):
        super().__init__(parent)
        self.setWindowTitle("Capa completa para gráfica")
        self.page_size = page_size
        self.settings = replace(settings)
        self.text = text
        self.last_dir = last_dir or os.path.expanduser("~")
        self.spread = None
        self.preview_timer = QTimer(self, singleShot=True, interval=150, timeout=self.update_preview)

        layout = QHBoxLayout(self)
        left = QVBoxLayout()
        self.preview = CoverPreview(aspect=0.7)
        self.preview.setAccessibleName("Prévia da capa completa")
        self.preview.setMinimumSize(420, 300)
        left.addWidget(self.preview, 1)
        guide_note = QLabel("Linhas tracejadas: corte e dobras (não saem no PDF).")
        set_style_property(guide_note, "role", "note")
        left.addWidget(guide_note)
        layout.addLayout(left, 1)

        form_panel = QVBoxLayout()
        form = QFormLayout()
        self.pages_spin = QSpinBox()
        self.pages_spin.setRange(4, 5000)
        self.pages_spin.setValue(int(settings.pages) or cover_spread.DEFAULT_PAGES)
        self.pages_spin.setAccessibleName("Número de páginas do livro")
        form.addRow("&Páginas:", self.pages_spin)
        self.paper_combo = QComboBox()
        for paper in cover_spread.PAPERS:
            self.paper_combo.addItem(paper.name, paper.id)
        self.paper_combo.setCurrentIndex(max(self.paper_combo.findData(settings.paper), 0))
        form.addRow("Pa&pel:", self.paper_combo)
        self.spine_spin = QDoubleSpinBox()
        self.spine_spin.setRange(0.5, cover_spread.MAX_SPINE_MM)
        self.spine_spin.setDecimals(1)
        self.spine_spin.setSingleStep(0.1)
        self.spine_spin.setSuffix(" mm")
        self.spine_spin.setAccessibleName("Largura da lombada em milímetros")
        self.spine_spin.setValue(cover_spread.spread_spine_mm(replace(settings, pages=self.pages_spin.value())))
        form.addRow("&Lombada:", self.spine_spin)
        spine_note = QLabel("Estimada pelas páginas e o papel. Confirme com a gráfica e corrija aqui se preciso.")
        spine_note.setWordWrap(True)
        set_style_property(spine_note, "role", "note")
        form.addRow("", spine_note)
        self.back_combo = QComboBox()
        for label, value in (("Automática (a cor da capa)", ""), ("Cor de fundo", "bg"), ("Cor de destaque", "accent")):
            self.back_combo.addItem(label, value)
        self.back_combo.setCurrentIndex(max(self.back_combo.findData(settings.back_color), 0))
        form.addRow("&Cor da contracapa:", self.back_combo)
        self.back_text_edit = QPlainTextEdit(settings.back_text)
        self.back_text_edit.setPlaceholderText("Sinopse do livro (opcional). Linha em branco separa parágrafos.")
        self.back_text_edit.setAccessibleName("Sinopse da contracapa")
        self.back_text_edit.setTabChangesFocus(True)
        form.addRow("&Sinopse:", self.back_text_edit)
        self.isbn_edit = QLineEdit(settings.isbn)
        self.isbn_edit.setPlaceholderText("opcional, ex.: 978-85-0000-000-0")
        self.isbn_edit.setAccessibleName("ISBN")
        form.addRow("&ISBN:", self.isbn_edit)
        self.isbn_error = QLabel()
        self.isbn_error.setWordWrap(True)
        set_style_property(self.isbn_error, "role", "error")
        form.addRow("", self.isbn_error)
        form_panel.addLayout(form, 1)
        self.warning_label = QLabel()
        self.warning_label.setWordWrap(True)
        set_style_property(self.warning_label, "role", "warning")
        form_panel.addWidget(self.warning_label)
        page_note = QLabel(f"Página do livro: {page_sizes.PAGE_SIZES[page_size].label}. "
                           "Para mudar, use Formato da página no painel Livro.")
        page_note.setWordWrap(True)
        set_style_property(page_note, "role", "note")
        form_panel.addWidget(page_note)
        self.size_label = QLabel()
        form_panel.addWidget(self.size_label)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.export_button = QPushButton("E&xportar PDF…")
        self.export_button.setDefault(True)
        self.export_button.clicked.connect(self.export_pdf)
        buttons.addWidget(self.export_button)
        close = QPushButton("Fechar")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        form_panel.addLayout(buttons)
        panel = QWidget()
        panel.setLayout(form_panel)
        panel.setMinimumWidth(340)
        layout.addWidget(panel)

        self.pages_spin.valueChanged.connect(self.on_pages_or_paper)
        self.paper_combo.currentIndexChanged.connect(self.on_pages_or_paper)
        self.spine_spin.valueChanged.connect(self.on_changed)
        self.back_combo.currentIndexChanged.connect(self.on_changed)
        self.back_text_edit.textChanged.connect(self.on_changed)
        self.isbn_edit.textChanged.connect(self.on_changed)
        self.on_changed()
        self.update_preview()
        self.resize(1100, 640)
        self.pages_spin.setFocus(Qt.FocusReason.OtherFocusReason)

    def on_pages_or_paper(self, *_args):
        """Paginas ou papel mudaram: a lombada volta a ser a estimada."""
        estimate = cover_spread.spine_width_mm(self.pages_spin.value(), self.paper_combo.currentData())
        self.spine_spin.blockSignals(True)
        self.spine_spin.setValue(max(estimate, self.spine_spin.minimum()))
        self.spine_spin.blockSignals(False)
        self.on_changed()

    def on_changed(self, *_args):
        estimate = cover_spread.spine_width_mm(self.pages_spin.value(), self.paper_combo.currentData())
        spine = round(self.spine_spin.value(), 1)
        self.settings = replace(
            self.settings,
            pages=float(self.pages_spin.value()),
            paper=self.paper_combo.currentData(),
            spine_mm=0.0 if spine == estimate else spine,  # 0 = acompanha as paginas e o papel
            back_color=self.back_combo.currentData(),
            back_text=self.back_text_edit.toPlainText().strip(),
            isbn=self.isbn_edit.text().strip(),
        )
        _isbn, error = cover_spread.normalize_isbn(self.settings.isbn)
        self.isbn_error.setText(error)
        self.isbn_error.setVisible(bool(error))
        self.preview_timer.start()

    def update_preview(self):
        self.spread = build_spread(self.settings, self.text, guides=True, page_size=self.page_size)
        self.preview.aspect = self.spread.height_mm / self.spread.width_mm
        self.preview.set_svg(self.spread.svg)
        notes = []
        if self.spread.overflow:
            notes.append("A sinopse não coube inteira na contracapa: encurte o texto.")
        if self.spread.spine_mm < cover_spread.MIN_SPINE_TEXT_MM:
            notes.append(f"Lombada com menos de {number(cover_spread.MIN_SPINE_TEXT_MM)} mm fica sem texto.")
        self.warning_label.setText(" ".join(notes))
        width, height = (f"{value:.1f}".replace(".", ",") for value in self.spread.trim_mm)
        self.size_label.setText(f"Tamanho de corte: {width} × {height} mm, mais 3 mm de sangria em volta.")

    def export_pdf(self):
        _isbn, error = cover_spread.normalize_isbn(self.isbn_edit.text())
        if error:
            QMessageBox.warning(self, "Capa completa", error + " Corrija ou deixe o ISBN vazio.")
            self.isbn_edit.setFocus()
            return
        self.preview_timer.stop()
        spread = build_spread(self.settings, self.text, page_size=self.page_size)
        if spread.overflow and QMessageBox.question(
                self, "Capa completa", "A sinopse não coube inteira e sai cortada. Exportar assim mesmo?"
        ) != QMessageBox.StandardButton.Yes:
            return
        designcraft = cover_print.find_designcraft()
        filters = SPREAD_FILTER + (";;" + PRINT_FILTER if designcraft else "")
        path, chosen = QFileDialog.getSaveFileName(self, "Exportar capa completa",
                                                   os.path.join(self.last_dir, "capa-completa.pdf"), filters)
        if not path:
            return
        try:
            if chosen == PRINT_FILTER:
                cover_print.write_print_pdf(spread.svg, path, self.text.title, self.text.author, cli=designcraft,
                                            spread=spread)
            else:
                write_spread_pdf(spread, path, self.text.title)
        except Exception as exc:  # erro de disco ou do DesignCraft: mostrar e seguir
            QMessageBox.critical(self, "Capa completa", str(exc))
            return
        self.last_dir = os.path.dirname(path)
        self.size_label.setText(f"Capa completa exportada: {os.path.basename(path)}")
