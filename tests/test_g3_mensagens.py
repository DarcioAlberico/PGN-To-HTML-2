# -*- coding: utf-8 -*-
"""G3 (3.4): erros no padrao o que aconteceu + por que + o que fazer, detalhes recolhidos."""
import errno
import unittest

from ui_messages import error_message


class ErrorMessageTests(unittest.TestCase):
    def test_sem_permissao_ao_abrir(self):
        message = error_message("open_pgn", "partidas.pgn", PermissionError(13, "Permission denied"))
        self.assertEqual(message.tone, "error")
        self.assertEqual(message.title, "Não foi possível abrir o PGN")
        self.assertEqual(message.text, "Não foi possível abrir partidas.pgn. O arquivo está em uso ou sem permissão "
                                       "de leitura. Feche-o em outros programas e tente de novo.")
        self.assertEqual(message.details, "PermissionError: [Errno 13] Permission denied")

    def test_arquivo_inexistente(self):
        message = error_message("open_css", "tema.css", FileNotFoundError(2, "No such file"))
        self.assertIn("O arquivo ou a pasta não existe mais.", message.text)
        self.assertIn("Confira o caminho e tente de novo.", message.text)
        self.assertEqual(message.title, "Não foi possível abrir o CSS")

    def test_escrita_sem_permissao_sugere_outra_pasta(self):
        message = error_message("export", "livro.pdf", PermissionError(13, "x"))
        self.assertIn("sem permissão de escrita", message.text)
        self.assertIn("escolha outra pasta", message.text)
        self.assertTrue(message.text.startswith("Não foi possível exportar livro.pdf."))

    def test_disco_cheio(self):
        message = error_message("save_pgn", "a.pgn", OSError(errno.ENOSPC, "No space left on device"))
        self.assertIn("O disco está cheio.", message.text)
        self.assertIn("Libere espaço", message.text)

    def test_codificacao(self):
        exc = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")
        self.assertIn("codificação", error_message("open_css", "x.css", exc).text)

    def test_erro_inesperado_e_tarefa(self):
        message = error_message("task", "", RuntimeError("quebrou"))
        self.assertEqual(message.title, "A tarefa falhou")
        self.assertEqual(message.text, "A tarefa falhou. Ocorreu um erro inesperado. Tente de novo; se repetir, "
                                       "guarde os detalhes abaixo.")
        self.assertEqual(message.details, "RuntimeError: quebrou")

    def test_texto_do_worker_vira_detalhe(self):
        self.assertEqual(error_message("task", "", "disco cheio").details, "disco cheio")

    def test_todas_as_acoes_tem_titulo(self):
        for action in ("open_pgn", "save_pgn", "export", "open_css", "save_css", "browser", "task"):
            self.assertTrue(error_message(action, "x", OSError("y")).title)



class IndisponivelTests(unittest.TestCase):
    def test_sem_pip_nao_ha_comando(self):
        from ui_messages import unavailable_message
        message = unavailable_message("DOCX", "python-docx", "C:/py/python.exe", has_pip=False)
        self.assertEqual((message.tone, message.title), ("info", "DOCX indisponível"))
        self.assertEqual(message.text, "Esta instalação não tem suporte a DOCX (pacote python-docx).")

    def test_com_pip_ha_comando(self):
        from ui_messages import unavailable_message
        message = unavailable_message("EPUB", "ebooklib", "C:/py/python.exe", has_pip=True)
        self.assertEqual(message.text, "Esta instalação não tem suporte a EPUB (pacote ebooklib). "
                                       "Para instalar, rode: \"C:/py/python.exe\" -m pip install ebooklib")


if __name__ == "__main__":
    unittest.main()
