# Novidades da Cora

## 5.0

- **Claude conectado na Cora**: `CORA_BACKEND=claude` usa a API da
  Anthropic (com `ANTHROPIC_API_KEY`) e `CORA_BACKEND=claude-code` usa o
  Claude Code instalado no PC, com seu login. O modelo próprio continua
  sendo o padrão, e a Gemma local segue disponível com
  `CORA_BACKEND=ollama`.
- Arquivo principal agora é o `Cora-5.0.py`.

## 4.0

- **Modelo de IA próprio** (`cora_modelo.py`), desenvolvido do zero em
  Python puro: recuperação TF-IDF, intenções (contas, horas, piadas),
  geração por cadeia de Markov e aprendizado salvo em `modelo-cora.json`.
  Não precisa mais de Ollama nem de internet. O modo Gemma continua
  disponível com `CORA_BACKEND=ollama`.

- Resposta em streaming: o texto aparece enquanto a Cora responde, em vez de
  esperar a resposta inteira ficar pronta.
- Indicador no topo da janela mostrando se o Ollama está conectado.
- Botão **Limpar memória**, com confirmação, sem apagar os ensinamentos.
- Botão **Exportar conversa** em Markdown ou texto.
- Memória maior: até 24 mensagens recentes (antes eram 12).
- Código separado em `cora_core.py` (lógica) e `Cora-4.0.py` (interface),
  com testes automáticos em `tests/`.
- Modelo configurável sem editar o código: variável de ambiente
  `CORA_MODELO` (padrão `gemma3:1b`) e endereço do Ollama em
  `CORA_OLLAMA_URL`.
- `requirements.txt` para instalar as dependências com um comando só.

## 3.0

- Interface gráfica com CustomTkinter.
- Memória local em `memoria.json`.
- Janela **Ensinar a Cora**: jeito de falar, correções e fatos.
- Exportação de exemplos de correções em JSONL.
