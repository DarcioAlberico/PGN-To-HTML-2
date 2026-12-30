# -*- coding: utf-8 -*-
from dataclasses import dataclass, field
from typing import Dict, List, Optional

try:
    from . import book_index, chess_diagrams, page_size, plain_text
    from .page import section_html
except ImportError:
    import book_index
    import chess_diagrams
    import page_size
    import plain_text
    from page import section_html


@dataclass(frozen=True)
class BookCover:
    """Capa pronta para exportar: SVG (HTML), PNG de e-book (EPUB), PNG de impressao (DOCX, 300 dpi
    na folha A4) e pagina A4 em PDF (PDF do livro)."""

    svg: str
    png: bytes = b""
    alt: str = ""
    pdf: bytes = b""
    print_png: bytes = b""  # opcional; sem ele, o DOCX o gera a partir do svg ao exportar
    html_svg: str = ""  # o svg com os textos em contornos (HTML); vazio = usar svg


@dataclass(frozen=True)
class BookInfo:
    """Dados do livro inteiro, iguais em todos os formatos (6.6, M39)."""

    title: str = "Livro de Xadrez"
    author: str = ""
    footer: str = ""  # texto no fim do livro, antes da data de geracao
    subtitle: str = ""
    publisher: str = ""
    cover: Optional[BookCover] = None  # capa do editor de capas (cover.py)
    index: str = book_index.NONE  # indices no fim do livro (book_index.KINDS)
    page_size: str = page_size.A4  # formato da pagina no PDF, no DOCX e no HTML impresso (page_size.PAGE_SIZES)

    def __post_init__(self):
        """Limpa os textos aqui, uma vez: valem para todos os formatos. Titulo vazio volta ao padrao."""
        for name in ("title", "author", "footer", "subtitle", "publisher"):
            object.__setattr__(self, name, plain_text.clean(getattr(self, name)).strip())
        if not self.title:
            object.__setattr__(self, "title", BookInfo.title)
        object.__setattr__(self, "index", book_index.normalize_kind(self.index))
        page_size.normalize(self.page_size)


@dataclass
class DiagramAsset:
    fen: str
    svg_path: str
    png_path: str
    web_path: str


@dataclass
class GameSummary:
    index: int
    white: str = ""
    black: str = ""
    event: str = ""
    site: str = ""
    date: str = ""
    eco: str = ""
    result: str = ""
    anchor: str = ""
    opening: str = ""  # tag Opening, para o indice de aberturas

    @property
    def title(self):
        players = " – ".join(part for part in (self.white, self.black) if part)
        title = players or f"Partida {self.index}"
        if self.eco:
            title += f" [{self.eco}]"
        return title


@dataclass
class PgnValidationIssue:
    game_index: int
    severity: str
    message: str
    context: str = ""
    line: int = 0  # linha em que a partida comeca; 0 = arquivo (Interface Grafica 3.1)


@dataclass
class ExerciseItem:
    game_index: int
    exercise_index: int
    fen: str
    question: str = ""
    solution: str = ""
    html: str = ""


@dataclass
class MoveAnalysis:
    game_index: int
    ply: int
    san: str
    fen: str
    score_cp: int | None = None
    mate: int | None = None
    best_move: str = ""

    @property
    def display_score(self):
        if self.mate is not None:
            sign = "+" if self.mate > 0 else ""
            return f"M{sign}{self.mate}"
        if self.score_cp is None:
            return ""
        value = self.score_cp / 100
        sign = "+" if value > 0 else ""
        return f"{sign}{value:.2f}"


@dataclass
class ConversionResult:
    blocks: List[str] = field(default_factory=list)
    summaries: List[GameSummary] = field(default_factory=list)
    exercise_blocks: List[str] = field(default_factory=list)
    exercises: List[ExerciseItem] = field(default_factory=list)
    analyses: List[MoveAnalysis] = field(default_factory=list)
    diagram_assets: List[DiagramAsset] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    # Partida -> linha do texto PGN em que ela comeca (painel Problemas, Interface Grafica 3.1).
    game_lines: Dict[int, int] = field(default_factory=dict)
    diagram_style: str = chess_diagrams.CLASSIC_DIAGRAM_STYLE
    diagram_side: str = chess_diagrams.DIAGRAM_SIDE_WHITE  # orientacao: brancas embaixo ou quem joga
    # Elementos de página (page.py) de cada bloco, na mesma ordem de blocks.
    # O DOCX é gerado a partir deles.
    block_elements: List[list] = field(default_factory=list)
    # Titulo de cada bloco, na mesma ordem de blocks (capitulos do EPUB).
    block_titles: List[str] = field(default_factory=list)
    # Partidas com erro de PGN (mostradas com o texto original preservado).
    invalid_games: int = 0

    def add_block(self, title, game_index, elements, html=None):
        """Acrescenta um bloco do livro; blocks, block_elements e block_titles andam sempre juntos."""
        self.blocks.append(html if html is not None else section_html(game_index, elements))
        self.block_elements.append(elements)
        self.block_titles.append(title)


class ExportCancelled(Exception):
    """Exportacao cancelada pelo usuario: nada foi gravado (Interface Grafica 3.7)."""
