"""Testes do núcleo da Cora. Rode com: python -m unittest discover -s tests"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cora_core as core


class TestTexto(unittest.TestCase):
    def test_normal_remove_acentos_e_pontuacao(self):
        self.assertEqual(core.normal("Qual é a COR do céu?"), "qual e a cor do ceu")

    def test_pares(self):
        self.assertEqual(
            core.pares("Oi? => Olá!\n\nTchau => Até logo"),
            [("Oi?", "Olá!"), ("Tchau", "Até logo")],
        )

    def test_pares_invalidos(self):
        with self.assertRaises(ValueError):
            core.pares("linha sem separador")

    def test_correcao_exata_ignora_acento_e_caixa(self):
        ensino = {"correcoes": "Qual é a cor do céu? => Azul."}
        self.assertEqual(core.correcao_exata(ensino, "qual e a cor do ceu"), "Azul.")
        self.assertIsNone(core.correcao_exata(ensino, "outra pergunta"))

    def test_ultima_correcao_vence(self):
        ensino = {"correcoes": "Oi => primeiro\nOi => segundo"}
        self.assertEqual(core.correcao_exata(ensino, "oi"), "segundo")

    def test_contexto_prioriza_fato_parecido(self):
        ensino = {
            "estilo": "Frases curtas.",
            "correcoes": "",
            "fatos": "Meu cachorro se chama Rex.\nMinha cor favorita é roxo.",
        }
        contexto = core.montar_contexto(ensino, "Qual é o nome do meu cachorro?")
        self.assertIn("Rex", contexto)
        self.assertLess(contexto.index("Rex"), contexto.index("roxo"))


class TestArquivos(unittest.TestCase):
    def test_memoria_ida_e_volta(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "memoria.json"
            historico = [
                {"role": "user", "content": "oi"},
                {"role": "assistant", "content": "olá!"},
            ]
            core.salvar_memoria(arquivo, historico)
            self.assertEqual(core.carregar_memoria(arquivo), historico)

    def test_memoria_inexistente_comeca_vazia(self):
        self.assertEqual(core.carregar_memoria(Path("nao-existe.json")), [])

    def test_memoria_filtra_itens_invalidos(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "memoria.json"
            arquivo.write_text(
                '[{"role":"user","content":"oi"},{"role":"x","content":"y"},42]',
                encoding="utf-8",
            )
            self.assertEqual(
                core.carregar_memoria(arquivo), [{"role": "user", "content": "oi"}]
            )

    def test_ensino_ida_e_volta(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "ensinamentos-cora.json"
            dado = {"estilo": "curto", "correcoes": "a => b", "fatos": "fato"}
            core.gravar_ensino(arquivo, dado)
            self.assertEqual(core.ler_ensino(arquivo), dado)


class TestMensagens(unittest.TestCase):
    def test_montar_mensagens_inclui_sistema_e_limita_contexto(self):
        mensagens = [
            {"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"}
            for i in range(30)
        ]
        montadas = core.montar_mensagens(mensagens, None)
        self.assertEqual(montadas[0]["role"], "system")
        self.assertEqual(montadas[-1]["content"], "m29")
        self.assertLessEqual(len(montadas), core.MAX_CONTEXTO + 2)


if __name__ == "__main__":
    unittest.main()


class TestClaude(unittest.TestCase):
    def test_claude_sem_chave_explica_o_que_falta(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(core.ErroCora) as ctx:
                list(core.responder_claude_stream(
                    [{"role": "user", "content": "oi"}]))
        self.assertIn("ANTHROPIC_API_KEY", str(ctx.exception))

    def test_claude_code_sem_instalar_explica_como_instalar(self):
        from unittest.mock import patch
        with patch("shutil.which", return_value=None):
            with self.assertRaises(core.ErroCora) as ctx:
                core.responder_claude_code([{"role": "user", "content": "oi"}])
        self.assertIn("Claude Code", str(ctx.exception))
