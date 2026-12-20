# Cora 3.0

A Cora é um aplicativo de conversa em português que usa o modelo Gemma 3 localmente por meio do Ollama. Ela tem uma interface gráfica, memória de conversas e uma área para ensinar preferências, correções e fatos.

## Requisitos

- Python 3.7 ou mais recente, com Tkinter disponível.
- A biblioteca Python [CustomTkinter](https://customtkinter.tomschimansky.com/).
- [Ollama](https://ollama.com/) versão 0.6 ou mais recente, em execução no computador.
- O modelo `gemma3:1b` disponível no Ollama.
- Permissão para gravar na pasta onde está o script, caso queira salvar a memória e os ensinamentos.

Não é necessário instalar a biblioteca Python do Ollama: a Cora se comunica com o serviço local pela API.

## Como executar

Se ainda não tiver a biblioteca CustomTkinter, instale-a usando o mesmo Python que vai executar a Cora:

```bash
python -m pip install customtkinter
```

Se o modelo ainda não estiver disponível no Ollama, baixe-o:

```bash
ollama pull gemma3:1b
```

Com o Ollama em execução e na pasta que contém o arquivo, inicie a Cora:

```bash
python Cora-3.0.py
```

Em alguns sistemas, o comando do Python pode ser `python3` em vez de `python`. O download inicial do modelo precisa de conexão com a internet; a conversa usa o Ollama local em `127.0.0.1:11434`.

## Memória local

A Cora suporta memória local no arquivo **`memoria.json`**, sem acento, ao lado do script. Esse arquivo não acompanha o repositório, pois pode conter conversas pessoais.

Se o arquivo não existir, a Cora começa com o histórico vazio e tenta criá-lo após a primeira resposta bem-sucedida. Ela mantém até **12 mensagens recentes** de usuário e assistente, não 12 conversas completas. Se não conseguir gravar, ela avisa na interface. Se não conseguir ler uma memória existente, procura preservá-la sem sobrescrevê-la.

## Ensinar a Cora

No botão **Ensinar a Cora**, é possível registrar:

- **Jeito de falar:** preferências para as respostas.
- **Correções:** exemplos no formato `Pergunta => resposta certa`, um por linha.
- **Coisas pra lembrar:** fatos escritos pela pessoa, um por linha.

Ao salvar, esses ensinamentos ficam no arquivo local `ensinamentos-cora.json`, também ao lado do script. Perguntas que correspondem exatamente a uma correção, após a normalização do texto, recebem a resposta cadastrada; em outros casos, a Cora pode incluir ensinamentos no contexto enviado ao modelo.

A área permite exportar exemplos de correções em JSONL. Isso **não treina o modelo automaticamente**: os ensinamentos servem como contexto e exemplos de resposta, e o arquivo exportado é apenas um conjunto de exemplos.

## Privacidade

`memoria.json` e `ensinamentos-cora.json` podem conter informações pessoais. Evite publicá-los ou compartilhá-los sem revisar o conteúdo. A Cora usa um serviço Ollama local para as respostas; o acesso e a proteção dos arquivos no computador dependem das configurações do sistema.

## Contato

Se você criar um servidor para a Cora, compartilhe os detalhes por e-mail: mysteryfp43@gmail.com.
