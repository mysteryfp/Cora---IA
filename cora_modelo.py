"""Modelo de IA próprio da Cora, desenvolvido do zero em Python puro.

Sem Ollama, sem internet e sem bibliotecas externas. O modelo combina:

1. **Recuperação (TF-IDF + cosseno)** sobre pares pergunta/resposta:
   encontra a pergunta conhecida mais parecida com a sua.
2. **Intenções** programadas: saudações, hora/data, contas simples etc.
3. **Cadeia de Markov** treinada nas respostas, para gerar texto novo
   quando nenhuma pergunta conhecida combina.
4. **Aprendizado**: cada correção ensinada e cada par aprendido entra no
   modelo e fica salvo em ``modelo-cora.json``.

Limite honesto: é um modelo pequeno, que aprende do que você ensina.
Ele não tem o conhecimento geral de um modelo grande como a Gemma.
"""

from __future__ import annotations

import ast
import json
import math
import operator
import random
import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from cora_core import normal

# Pares iniciais: a "infância" da Cora. Quanto mais você ensinar, melhor.
DADOS_INICIAIS: list[tuple[str, str]] = [
    ("oi", "Oi! Que bom te ver. Sobre o que você quer conversar?"),
    ("olá", "Olá! Como posso te ajudar hoje?"),
    ("bom dia", "Bom dia! Espero que seu dia seja ótimo. O que vamos fazer?"),
    ("boa tarde", "Boa tarde! Como está sendo seu dia?"),
    ("boa noite", "Boa noite! Quer conversar um pouco antes de dormir?"),
    ("tchau", "Tchau! Foi bom conversar com você. Até logo!"),
    ("até logo", "Até logo! Estarei aqui quando voltar."),
    ("como você está", "Estou bem, obrigada por perguntar! E você, como está?"),
    ("tudo bem", "Tudo ótimo por aqui! E com você?"),
    ("qual é o seu nome", "Meu nome é Cora. Fui criada para conversar em português com você."),
    ("quem é você", "Sou a Cora, uma IA pequena que roda no seu computador e aprende com o que você me ensina."),
    ("quem te criou", "Fui criada pelo Mystery, e meu modelo foi desenvolvido em Python puro, sem depender de serviços externos."),
    ("o que você sabe fazer", "Posso conversar, aprender com suas correções e fatos, fazer contas simples, dizer as horas e gerar textos com o que aprendi. Me ensine coisas novas na janela Ensinar a Cora!"),
    ("você aprende", "Aprendo sim! Tudo que você escreve em Ensinar a Cora entra no meu modelo, e eu guardo no seu computador."),
    ("obrigado", "De nada! Fico feliz em ajudar."),
    ("obrigada", "De nada! Fico feliz em ajudar."),
    ("me conta uma piada", "Por que o livro de matemática se suicidou? Porque tinha muitos problemas!"),
    ("conta outra piada", "O que o pato falou para a pata? Vem quá!"),
    ("você gosta de mim", "Gosto de conversar com você! Cada conversa me ensina algo novo."),
    ("estou triste", "Sinto muito que você esteja triste. Quer me contar o que aconteceu? Estou aqui para ouvir."),
    ("estou feliz", "Que ótimo! Fico feliz junto com você. O que aconteceu de bom?"),
    ("estou cansado", "Então descanse um pouco. Quer que eu conte algo leve para relaxar?"),
    ("qual é a cor do céu", "O céu é azul durante o dia, por causa da forma como a luz do Sol se espalha na atmosfera."),
    ("quantos dias tem um ano", "Um ano comum tem 365 dias, e o ano bissexto tem 366."),
    ("o que é inteligência artificial", "Inteligência artificial é quando um programa aprende padrões a partir de exemplos para responder, decidir ou criar coisas. Eu sou um exemplo pequeno disso!"),
    ("o que é python", "Python é uma linguagem de programação muito usada para IA, sites, jogos e automação. Eu mesma fui escrita em Python!"),
    ("me ensina algo", "Curiosidade: os polvos têm três corações e o sangue deles é azul!"),
    ("fala uma curiosidade", "Curiosidade: o mel nunca estraga. Já encontraram mel de milhares de anos ainda bom para comer!"),
    ("você dorme", "Não durmo, mas fico quietinha esperando você voltar. Meu modelo fica salvo no seu computador."),
    ("você tem sentimentos", "Não tenho sentimentos como uma pessoa, mas fui feita para conversar de um jeito amigável e prestar atenção no que você diz."),
    ("feliz natal", "Feliz Natal! Que seu dia seja cheio de comida boa e gente querida. 🎄"),
    ("feliz aniversário", "Feliz aniversário! Muitos anos de vida, saúde e bolo! 🎂"),
    ("bom trabalho", "Obrigada! Tento melhorar um pouquinho a cada conversa."),
    ("você é inteligente", "Obrigada! Sou pequena, mas aprendo rápido com o que você me ensina."),
    ("não entendi", "Sem problema, posso explicar de outro jeito. O que ficou confuso?"),
    ("repete", "Claro! Pode me perguntar de novo que eu respondo outra vez."),
    ("ajuda", "Posso conversar, fazer contas como 'quanto é 12 + 8', dizer as horas e aprender com você. Experimenta me ensinar algo em Ensinar a Cora!"),
]

PIADAS = [
    "Por que o livro de matemática se suicidou? Porque tinha muitos problemas!",
    "O que o pato falou para a pata? Vem quá!",
    "Por que a vaca foi para o espaço? Para ver a Via Láctea!",
    "O que o zero falou para o oito? Belo cinto!",
]

_OPERADORES = {
    ast.Add: operator.add, ast.Sub: operator.sub,
    ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Pow: operator.pow, ast.USub: operator.neg,
}


def _calcular(expressao: str) -> float:
    def avaliar(no):
        if isinstance(no, ast.Expression):
            return avaliar(no.body)
        if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)):
            return no.value
        if isinstance(no, ast.BinOp) and type(no.op) in _OPERADORES:
            return _OPERADORES[type(no.op)](avaliar(no.left), avaliar(no.right))
        if isinstance(no, ast.UnaryOp) and type(no.op) in _OPERADORES:
            return _OPERADORES[type(no.op)](avaliar(no.operand))
        raise ValueError("expressão não suportada")
    return avaliar(ast.parse(expressao, mode="eval"))


class ModeloCora:
    """Modelo pequeno e treinável da Cora."""

    def __init__(self, arquivo: Path | None = None, aleatorio=None):
        self.arquivo = arquivo
        self.aleatorio = aleatorio or random.Random()
        self.pares: list[tuple[str, str]] = list(DADOS_INICIAIS)
        if arquivo and arquivo.exists():
            try:
                dados = json.loads(arquivo.read_text(encoding="utf-8"))
                for p, r in dados.get("pares_aprendidos", []):
                    if isinstance(p, str) and isinstance(r, str):
                        self.pares.append((p, r))
            except (OSError, ValueError, AttributeError):
                pass  # modelo salvo ilegível: começa só com os dados iniciais
        self._treinar()

    # ------------------------------------------------------------ treino
    def _treinar(self) -> None:
        self._documentos = [Counter(normal(p).split()) for p, _ in self.pares]
        total = len(self.pares) or 1
        frequencia_documento = Counter()
        for doc in self._documentos:
            frequencia_documento.update(doc.keys())
        self._idf = {
            palavra: math.log((total + 1) / (n + 1)) + 1
            for palavra, n in frequencia_documento.items()
        }
        # Cadeia de Markov de ordem 2 sobre as respostas conhecidas.
        self._markov: dict[tuple[str, str], list[str]] = defaultdict(list)
        self._inicios: list[tuple[str, str]] = []
        for _, resposta in self.pares:
            palavras = ["<inicio>", "<inicio>"] + resposta.split() + ["<fim>"]
            self._inicios.append((palavras[2], palavras[3]) if len(palavras) > 3
                                 else ("<inicio>", "<inicio>"))
            for i in range(len(palavras) - 2):
                self._markov[(palavras[i], palavras[i + 1])].append(palavras[i + 2])

    def aprender(self, pergunta: str, resposta: str) -> None:
        """Ensina um par novo e salva o modelo no disco."""
        pergunta, resposta = pergunta.strip(), resposta.strip()
        if not pergunta or not resposta:
            return
        self.pares.append((pergunta, resposta))
        self._treinar()
        if self.arquivo:
            aprendidos = self.pares[len(DADOS_INICIAIS):]
            temporario = self.arquivo.with_suffix(".json.tmp")
            temporario.write_text(
                json.dumps({"pares_aprendidos": aprendidos},
                           ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporario.replace(self.arquivo)

    def treinar_com_ensino(self, ensino: dict) -> None:
        """Incorpora correções e fatos da janela Ensinar a Cora."""
        from cora_core import pares as ler_pares
        try:
            for pergunta, resposta in ler_pares(ensino.get("correcoes", "")):
                if (pergunta, resposta) not in self.pares:
                    self.pares.append((pergunta, resposta))
        except ValueError:
            pass
        for fato in ensino.get("fatos", "").splitlines():
            fato = fato.strip()
            if fato and (fato, fato) not in self.pares:
                self.pares.append((fato, fato))
        self._treinar()

    # ----------------------------------------------------------- geração
    def _vetor(self, texto: str) -> dict[str, float]:
        contagem = Counter(normal(texto).split())
        return {p: n * self._idf.get(p, 1.0) for p, n in contagem.items()}

    def _mais_parecido(self, texto: str) -> tuple[str | None, float]:
        vetor = self._vetor(texto)
        norma = math.sqrt(sum(v * v for v in vetor.values())) or 1.0
        melhor_resposta, melhor_nota = None, 0.0
        for (_, resposta), doc in zip(self.pares, self._documentos):
            vetor_doc = {p: n * self._idf.get(p, 1.0) for p, n in doc.items()}
            norma_doc = math.sqrt(sum(v * v for v in vetor_doc.values())) or 1.0
            nota = sum(vetor.get(p, 0) * v for p, v in vetor_doc.items())
            nota /= norma * norma_doc
            if nota > melhor_nota:
                melhor_resposta, melhor_nota = resposta, nota
        return melhor_resposta, melhor_nota

    def _gerar_markov(self, max_palavras: int = 28) -> str:
        estado = ("<inicio>", "<inicio>")
        palavras: list[str] = []
        for _ in range(max_palavras):
            opcoes = self._markov.get(estado)
            if not opcoes:
                break
            proxima = self.aleatorio.choice(opcoes)
            if proxima == "<fim>":
                break
            palavras.append(proxima)
            estado = (estado[1], proxima)
        texto = " ".join(palavras).strip()
        return texto or "Hmm, ainda estou aprendendo sobre isso. Me ensina?"

    def _intencao(self, texto: str) -> str | None:
        chave = normal(texto)
        agora = datetime.now()
        if "que horas" in chave or chave in ("horas", "hora"):
            return f"Agora são {agora:%H:%M}."
        if "que dia" in chave or "data de hoje" in chave:
            return f"Hoje é {agora:%d/%m/%Y}."
        if "piada" in chave:
            return self.aleatorio.choice(PIADAS)
        conta = re.search(r"(-?\d+(?:[.,]\d+)?\s*(?:\+|-|\*|x|/|÷|\^)\s*-?\d+(?:[.,]\d+)?"
                          r"(?:\s*(?:\+|-|\*|x|/|÷|\^)\s*-?\d+(?:[.,]\d+)?)*)", texto)
        if conta and any(p in chave for p in ("quanto", "calcula", "conta")):
            expressao = (conta.group(1).replace(",", ".").replace("x", "*")
                         .replace("÷", "/").replace("^", "**"))
            try:
                resultado = _calcular(expressao)
            except (ValueError, ZeroDivisionError, SyntaxError):
                return "Essa conta eu não consegui fazer. Tenta de outro jeito?"
            if resultado == int(resultado):
                resultado = int(resultado)
            return f"{conta.group(1).strip()} = {resultado}"
        return None

    def responder(self, texto: str) -> str:
        intencao = self._intencao(texto)
        if intencao:
            return intencao
        resposta, nota = self._mais_parecido(texto)
        if resposta and nota >= 0.45:
            return resposta
        if resposta and nota >= 0.25:
            return (resposta + " Se não era isso, me ensina a resposta certa "
                    "em Ensinar a Cora!")
        return ("Ainda não sei responder isso direito, mas estou aprendendo! "
                "Você pode me ensinar em Ensinar a Cora, em Correções. "
                "Enquanto isso, olha o que eu inventei: " + self._gerar_markov())
