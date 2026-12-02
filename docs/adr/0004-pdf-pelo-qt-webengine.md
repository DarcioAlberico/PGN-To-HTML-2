# 0004. PDF pelo Qt WebEngine, em processo filho

**Status:** aceita (F6, 2026-12-01). Registro: [08-f6-portao.md](../engenharia/08-f6-portao.md).

## Contexto

O PDF era impresso pelo Playwright, que exige outro pacote e o download de um Chromium. Sem ele, "Salvar PDF" falhava ("Exportação PDF exige o pacote 'playwright'"), e foi assim que o usuário encontrou o problema. O programa já depende do PySide6 com Qt WebEngine, que é um Chromium e imprime PDF.

## Decisão

`qt_pdf.py` imprime o HTML do livro com `QWebEnginePage.printToPdf` (A4, margens de 18 mm) num processo filho. Objetos do QtWebEngine só vivem na thread principal de um `QApplication`, e a exportação roda no worker ([0003](0003-worker-unico.md)). `pdf_export.default_pdf_renderer` usa o Qt quando existe e o Playwright só como reserva.

## Consequências

- O PDF sai sem instalar nada além do programa.
- Cada PDF abre um processo e carrega o Chromium: cerca de 3 s.
- O filho é `python qt_pdf.py`; no executável é `pgn-to-html-cli.exe --imprimir-pdf` ([0006](0006-executavel-com-dois-programas.md)). Ele sobe com `CREATE_NO_WINDOW`, para nenhum console piscar.
- O Playwright, agora reserva, não é testado nesta máquina.
