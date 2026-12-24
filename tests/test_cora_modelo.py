"""Testes do modelo próprio da Cora."""

import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cora_modelo import ModeloCora


def modelo():
    return ModeloCora(aleatorio=random.Random(42))


class TestModeloCora(unittest.TestCase):
    def test_responde_saudacao(self):
        self.assertIn("Oi", modelo().responder("oi"))

    def test_entende_pergunta_parecida(self):
        resposta = modelo().responder("qual seu nome mesmo?")
        self.assertIn("Cora", resposta)

    def test_faz_conta(self):
        self.assertIn("= 20", modelo().responder("quanto é 12 + 8?"))

    def test_diz_as_horas(self):
        self.assertIn("Agora são", modelo().responder("que horas são?"))

    def test_aprende_e_lembra_do_disco(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "modelo-cora.json"
            m = ModeloCora(arquivo, aleatorio=random.Random(1))
            m.aprender("qual é meu jogo favorito", "Seu jogo favorito é Fazenda 3D.")
            self.assertIn("Fazenda 3D", m.responder("qual é meu jogo favorito?"))
            # Um modelo novo, lendo o mesmo arquivo, lembra do aprendizado.
            m2 = ModeloCora(arquivo, aleatorio=random.Random(1))
            self.assertIn("Fazenda 3D", m2.responder("qual é meu jogo favorito?"))

    def test_treina_com_ensino(self):
        m = modelo()
        m.treinar_com_ensino({
            "correcoes": "quem é o melhor cachorro => O Rex, claro!",
            "fatos": "Meu aniversário é em maio.",
        })
        self.assertIn("Rex", m.responder("quem é o melhor cachorro?"))

    def test_pergunta_desconhecida_pede_ensino(self):
        resposta = modelo().responder("explique física quântica avançada detalhadamente")
        self.assertIn("Ensinar a Cora", resposta)


if __name__ == "__main__":
    unittest.main()
