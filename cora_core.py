"""Núcleo da Cora: memória, ensinamentos e conversa com o Ollama.

Este módulo não depende da interface gráfica, então pode ser testado
sozinho (veja tests/test_cora_core.py) e reaproveitado em outras
interfaces no futuro.
"""

from __future__ import annotations

import json
import os
import re
import unicodedata
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

MODELO_PADRAO = os.environ.get("CORA_MODELO", "gemma3:1b")
OLLAMA_URL = os.environ.get("CORA_OLLAMA_URL", "http://127.0.0.1:11434")
MAX_HISTORICO = 24          # mensagens guardadas na memória
MAX_CONTEXTO = 10           # mensagens anteriores enviadas ao modelo
CHAVES_ENSINO = ("estilo", "correcoes", "fatos")

INSTRUCOES = (
    "Você é a Cora. Converse em português do Brasil, de forma natural, direta e amigável. "
    "Acompanhe o assunto que a pessoa escolher. Não mude de assunto para programação por conta própria. "
    "Se não souber algo, diga com sinceridade. Não diga que realizou ações fora desta conversa."
)


class ErroCora(RuntimeError):
    """Erro com mensagem pronta para mostrar na interface."""


# ---------------------------------------------------------------- memória
def carregar_memoria(arquivo: Path) -> list[dict]:
    if not arquivo.exists():
        return []
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    if not isinstance(dados, list):
        raise ValueError("Formato de memória inválido.")
    return [
        m for m in dados
        if isinstance(m, dict)
        and m.get("role") in ("user", "assistant")
        and isinstance(m.get("content"), str)
        and m["content"].strip()
    ][-MAX_HISTORICO:]


def _gravar_json(arquivo: Path, dado) -> None:
    """Grava de forma atômica: nunca deixa o arquivo pela metade."""
    temporario = arquivo.with_suffix(arquivo.suffix + ".tmp")
    temporario.write_text(
        json.dumps(dado, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporario.replace(arquivo)


def salvar_memoria(arquivo: Path, historico: list[dict]) -> None:
    _gravar_json(arquivo, historico[-MAX_HISTORICO:])


# ------------------------------------------------------------ ensinamentos
def ler_ensino(arquivo: Path) -> dict:
    if not arquivo.exists():
        return dict.fromkeys(CHAVES_ENSINO, "")
    dado = json.loads(arquivo.read_text(encoding="utf-8"))
    if not isinstance(dado, dict) or any(
        not isinstance(dado.get(k, ""), str) for k in CHAVES_ENSINO
    ):
        raise ValueError("Arquivo de ensinamentos com formato inesperado.")
    return {k: dado.get(k, "") for k in CHAVES_ENSINO}


def gravar_ensino(arquivo: Path, dado: dict) -> None:
    _gravar_json(arquivo, {k: dado.get(k, "") for k in CHAVES_ENSINO})


def pares(texto: str) -> list[tuple[str, str]]:
    """Lê linhas 'Pergunta => resposta certa'."""
    lista = []
    for linha in texto.splitlines():
        if not linha.strip():
            continue
        pergunta, separador, resposta = linha.partition("=>")
        if not separador or not pergunta.strip() or not resposta.strip():
            raise ValueError(
                "Em Correções, use uma linha por exemplo: Pergunta => resposta certa"
            )
        lista.append((pergunta.strip(), resposta.strip()))
    return lista


def normal(texto: str) -> str:
    """Minúsculas, sem acentos e sem pontuação, para comparar textos."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto.lower())
        if not unicodedata.combining(c)
    )
    return " ".join(re.findall(r"\w+", sem_acento))


def correcao_exata(ensino: dict, texto: str) -> str | None:
    try:
        exemplos = pares(ensino.get("correcoes", ""))
    except ValueError:
        return None
    chave = normal(texto)
    if not chave:
        return None
    for pergunta, resposta in reversed(exemplos):  # a última correção vence
        if normal(pergunta) == chave:
            return resposta
    return None


def montar_contexto(ensino: dict, texto: str) -> str:
    """Escolhe os ensinamentos mais parecidos com a pergunta atual."""
    palavras = set(normal(texto).split())

    def prioridade(linha: str) -> int:
        return len(palavras & set(normal(linha).split()))

    try:
        exemplos = pares(ensino.get("correcoes", ""))
    except ValueError:
        exemplos = []
    exemplos = sorted(exemplos, key=lambda p: prioridade(p[0]), reverse=True)
    fatos = sorted(
        (l for l in ensino.get("fatos", "").splitlines() if l.strip()),
        key=prioridade, reverse=True,
    )
    partes = []
    if ensino.get("estilo", "").strip():
        partes.append("Preferências explícitas de estilo:\n" + ensino["estilo"][:450])
    if fatos:
        partes.append(
            "Fatos de referência ensinados pela pessoa:\n" + "\n".join(fatos)[:650]
        )
    if exemplos:
        partes.append(
            "Exemplos de perguntas e respostas aprovadas:\n"
            + "\n".join(f"{p} => {r}" for p, r in exemplos[:6])[:850]
        )
    return ("\n\n" + "\n\n".join(partes)) if partes else ""


# ------------------------------------------------------------------ Ollama
def _abrir(req: Request, timeout: float):
    # Sem proxy e sem redirecionamento: a Cora só fala com o Ollama local.
    return build_opener(ProxyHandler({}), _SemRedirecionamento()).open(
        req, timeout=timeout
    )


class _SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def ollama_disponivel(timeout: float = 3) -> bool:
    try:
        with _abrir(Request(f"{OLLAMA_URL}/api/version"), timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def montar_mensagens(mensagens: list[dict], ensino: dict | None) -> list[dict]:
    instrucoes = INSTRUCOES
    if ensino and any(ensino.values()):
        instrucoes += montar_contexto(ensino, mensagens[-1]["content"])
    contexto = [
        {"role": m["role"], "content": m["content"][-700:]}
        for m in mensagens[-(MAX_CONTEXTO + 1):-1]
    ]
    contexto.append(mensagens[-1])
    return [{"role": "system", "content": instrucoes}, *contexto]


def responder_stream(mensagens, ensino=None, modelo=MODELO_PADRAO):
    """Gera a resposta pedaço a pedaço (streaming), para a tela acompanhar."""
    dados = {
        "model": modelo,
        "stream": True,
        "keep_alive": "5m",
        "options": {"num_ctx": 4096, "num_predict": 320, "temperature": 0.7},
        "messages": montar_mensagens(mensagens, ensino),
    }
    req = Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(dados).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with _abrir(req, timeout=120) as resp:
            recebeu = False
            for linha in resp:
                if not linha.strip():
                    continue
                pedaco = json.loads(linha).get("message", {}).get("content", "")
                if pedaco:
                    recebeu = True
                    yield pedaco
            if not recebeu:
                raise ErroCora("A Gemma não devolveu texto. Tente de novo.")
    except HTTPError as exc:
        if exc.code == 404:
            raise ErroCora(
                f"Modelo não encontrado. No terminal, rode: ollama pull {modelo}"
            ) from None
        raise ErroCora(f"O Ollama retornou o erro {exc.code}.") from None
    except (URLError, TimeoutError):
        raise ErroCora(
            "Ollama indisponível ou demorando demais. Abra o Ollama e tente de novo."
        ) from None


def responder(mensagens, ensino=None, modelo=MODELO_PADRAO) -> str:
    return "".join(responder_stream(mensagens, ensino, modelo)).strip()


# ------------------------------------------------------------------ Claude
# Dois jeitos de conectar o Claude na Cora:
# 1. CORA_BACKEND=claude      -> API da Anthropic (precisa ANTHROPIC_API_KEY)
# 2. CORA_BACKEND=claude-code -> Claude Code instalado no PC (usa seu login)
MODELO_CLAUDE = os.environ.get("CORA_CLAUDE_MODELO", "claude-sonnet-5-6")


def responder_claude_stream(mensagens, ensino=None, modelo=MODELO_CLAUDE):
    """Conversa com o Claude pela API da Anthropic, em streaming."""
    chave = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not chave:
        raise ErroCora(
            "Falta a chave da Anthropic. Defina ANTHROPIC_API_KEY no "
            "terminal antes de abrir a Cora (veja o README)."
        )
    montadas = montar_mensagens(mensagens, ensino)
    dados = {
        "model": modelo,
        "max_tokens": 1024,
        "stream": True,
        "system": montadas[0]["content"],
        "messages": montadas[1:],
    }
    req = Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(dados).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-api-key": chave,
            "anthropic-version": os.environ.get(
                "CORA_ANTHROPIC_VERSION", "2026-10-21"),
        },
    )
    try:
        with _abrir(req, timeout=180) as resp:
            recebeu = False
            for linha in resp:
                linha = linha.decode("utf-8", "replace").strip()
                if not linha.startswith("data:"):
                    continue
                try:
                    evento = json.loads(linha[5:])
                except ValueError:
                    continue
                if evento.get("type") == "content_block_delta":
                    pedaco = evento.get("delta", {}).get("text", "")
                    if pedaco:
                        recebeu = True
                        yield pedaco
                elif evento.get("type") == "error":
                    raise ErroCora(
                        "Erro da API do Claude: "
                        + evento.get("error", {}).get("message", "desconhecido"))
            if not recebeu:
                raise ErroCora("O Claude não devolveu texto. Tente de novo.")
    except HTTPError as exc:
        if exc.code in (401, 403):
            raise ErroCora(
                "A Anthropic recusou a chave (ANTHROPIC_API_KEY). "
                "Confira se ela está certa e ativa.") from None
        raise ErroCora(f"A API do Claude retornou o erro {exc.code}.") from None
    except (URLError, TimeoutError):
        raise ErroCora(
            "Não consegui falar com a API do Claude. Confira sua internet."
        ) from None


def responder_claude_code(mensagens, ensino=None) -> str:
    """Usa o Claude Code instalado no computador (comando `claude -p`)."""
    import shutil
    import subprocess

    comando = shutil.which("claude")
    if not comando:
        raise ErroCora(
            "Claude Code não encontrado neste PC. Instale com: "
            "npm install -g @anthropic-ai/claude-code e rode `claude` "
            "uma vez para fazer login."
        )
    montadas = montar_mensagens(mensagens, ensino)
    historico = "\n".join(
        f"{'Pessoa' if m['role'] == 'user' else 'Cora'}: {m['content']}"
        for m in montadas[1:]
    )
    prompt = (
        montadas[0]["content"]
        + "\n\nConversa até aqui:\n" + historico
        + "\n\nResponda apenas como a Cora, sem usar ferramentas."
    )
    try:
        resultado = subprocess.run(
            [comando, "-p", prompt],
            capture_output=True, text=True, timeout=180,
        )
    except subprocess.TimeoutExpired:
        raise ErroCora("O Claude Code demorou demais para responder.") from None
    resposta = resultado.stdout.strip()
    if resultado.returncode != 0 or not resposta:
        detalhe = (resultado.stderr or "").strip()[:200]
        raise ErroCora(
            "O Claude Code não respondeu. Confira se você fez login "
            f"rodando `claude` no terminal. {detalhe}".strip())
    return resposta
