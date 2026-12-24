# Cora 5.0 💜

A Cora é um aplicativo de conversa em português com **modelo de IA próprio,
desenvolvido do zero em Python puro** (`cora_modelo.py`): sem Ollama, sem
internet e sem bibliotecas de IA externas. Ela tem interface gráfica,
memória de conversas e uma área para ensinar preferências, correções e
fatos — e tudo que você ensina entra no modelo dela, salvo no seu PC.

> Limite honesto: é um modelo pequeno, que aprende do que você ensina.
> Ele não tem o conhecimento geral de um modelo grande. Se quiser, dá para
> voltar à Gemma via Ollama com `CORA_BACKEND=ollama`.

## Requisitos

- Python 3.10 ou mais recente, com Tkinter disponível.
- A biblioteca Python [CustomTkinter](https://customtkinter.tomschimansky.com/).
- (Opcional, só para o modo Gemma) [Ollama](https://ollama.com/) em
  execução, com o modelo `gemma3:1b`.

## Como executar

```bash
python -m pip install -r requirements.txt
python Cora-5.0.py
```

Em alguns sistemas, o comando do Python pode ser `python3` em vez de
`python`. O download inicial do modelo precisa de internet; depois, a
conversa usa só o Ollama local em `127.0.0.1:11434`. O topo da janela
mostra se o Ollama foi encontrado.

### Conectar o Claude na Cora

A Cora tem quatro "cérebros", escolhidos pela variável `CORA_BACKEND`:

| Backend | Como ligar | Precisa de |
|---|---|---|
| Modelo próprio (padrão) | *(nada)* | só o Python |
| Gemma local | `CORA_BACKEND=ollama` | Ollama aberto |
| Claude via API | `CORA_BACKEND=claude` | chave `ANTHROPIC_API_KEY` (pago por uso) |
| Claude Code | `CORA_BACKEND=claude-code` | Claude Code instalado e logado neste PC |

Exemplos:

```bash
# Claude Code instalado no PC (usa seu login/assinatura)
npm install -g @anthropic-ai/claude-code
claude   # faça login uma vez
CORA_BACKEND=claude-code python Cora-5.0.py

# API da Anthropic
ANTHROPIC_API_KEY=sua-chave CORA_BACKEND=claude python Cora-5.0.py
```

No Windows (PowerShell), defina as variáveis assim antes de abrir:
`$env:CORA_BACKEND = "claude-code"; python Cora-5.0.py`

O modelo do Claude pode ser trocado com `CORA_CLAUDE_MODELO`.
Atenção: nos modos Claude, a conversa sai do seu PC e vai para a
Anthropic. No modelo próprio e na Gemma local, tudo fica no computador.

### Usar outro modelo da Gemma

Defina a variável de ambiente `CORA_MODELO` antes de abrir a Cora:

```bash
# Linux/macOS
CORA_MODELO=gemma3:4b python Cora-5.0.py

# Windows (PowerShell)
$env:CORA_MODELO = "gemma3:4b"; python Cora-5.0.py
```

## O que a Cora guarda no seu PC

- **`memoria.json`** — até 24 mensagens recentes da conversa. O botão
  **Limpar memória** apaga esse histórico (os ensinamentos ficam).
- **`ensinamentos-cora.json`** — o que você ensinou na janela
  **Ensinar a Cora**:
  - **Jeito de falar:** preferências para as respostas.
  - **Correções:** exemplos no formato `Pergunta => resposta certa`, um por
    linha. Perguntas iguais a uma correção (ignorando acentos e maiúsculas)
    recebem a resposta cadastrada na hora.
  - **Coisas pra lembrar:** fatos escritos por você, um por linha. A Cora
    prioriza os fatos mais parecidos com a pergunta atual.

Esses arquivos podem conter informações pessoais, por isso ficam fora do
repositório (veja o `.gitignore`). Evite compartilhá-los sem revisar.

A exportação de exemplos em JSONL **não treina o modelo automaticamente**:
os ensinamentos servem como contexto e exemplos de resposta.

## Para quem quer mexer no código

- `cora_modelo.py` — o modelo de IA próprio (TF-IDF, intenções, Markov e
  aprendizado), em Python puro.
- `cora_core.py` — memória, ensinamentos e o modo opcional Gemma/Ollama.
- `Cora-5.0.py` — a janela do aplicativo.
- `tests/test_cora_core.py` — testes automáticos do núcleo:

```bash
python -m unittest discover -s tests
```

## Contato

Se você criar um servidor para a Cora, compartilhe os detalhes por e-mail:
mysteryfp43@gmail.com.
