"""Cora 5.0 | Modelo próprio, Gemma local ou Claude, você escolhe.

Novidades da 5.0:
- Claude conectado: CORA_BACKEND=claude (API da Anthropic) ou
  CORA_BACKEND=claude-code (Claude Code instalado no PC).

Novidades da 4.0:
- Resposta em streaming: o texto aparece enquanto a Cora "digita".
- Indicador de status do Ollama no topo da janela.
- Botões para limpar a memória e exportar a conversa.
- Lógica separada em cora_core.py, com testes em tests/.
- Modelo configurável pela variável de ambiente CORA_MODELO.
"""

import json
import os
import queue
import time
import threading
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

import cora_core as core
from cora_modelo import ModeloCora

PASTA = Path(__file__).parent
ARQUIVO = PASTA / "memoria.json"
ENSINAMENTOS = PASTA / "ensinamentos-cora.json"
MODELO_ARQUIVO = PASTA / "modelo-cora.json"
# Backend padrão: modelo próprio da Cora (Python puro, sem Ollama).
# Outras opções: CORA_BACKEND=ollama (Gemma local),
# CORA_BACKEND=claude (API da Anthropic, precisa ANTHROPIC_API_KEY) e
# CORA_BACKEND=claude-code (Claude Code instalado neste PC).
BACKEND = os.environ.get("CORA_BACKEND", "proprio")


class Escola(ctk.CTkToplevel):
    """Janela 'Ensinar a Cora': estilo, correções e fatos."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title("Ensinar a Cora")
        self.geometry("650x490")
        self.minsize(480, 420)
        self.transient(app)
        ctk.CTkLabel(self, text="Ensinar a Cora",
                     font=("Segoe UI", 24, "bold")).pack(anchor="w", padx=18, pady=(12, 3))
        ctk.CTkLabel(self, text="Só o que você escrever aqui será usado como ensinamento.",
                     wraplength=430, justify="left").pack(anchor="w", padx=18)
        self.status = ctk.CTkLabel(self, text="", anchor="w", wraplength=450, justify="left")
        self.status.pack(side="bottom", fill="x", padx=18, pady=(0, 10))
        botoes = ctk.CTkFrame(self, fg_color="transparent")
        botoes.pack(side="bottom", fill="x", padx=18, pady=6)
        ctk.CTkButton(botoes, text="Salvar ensinamentos",
                      command=self.salvar).pack(side="left", padx=(0, 8))
        ctk.CTkButton(botoes, text="Exportar exemplos (.jsonl)",
                      command=self.exportar).pack(side="left")
        tabs = ctk.CTkTabview(self)
        tabs.pack(fill="both", expand=True, padx=18, pady=8)
        self.campos = {}
        for chave, nome, dica in (
            ("estilo", "Jeito de falar",
             "Ex.: Use frases curtas e um tom divertido. Pode escrever várias regras."),
            ("correcoes", "Correções",
             "Use uma linha por exemplo: Qual é a cor do céu? => Azul."),
            ("fatos", "Coisas pra lembrar",
             "Um fato por linha. Ex.: Meu jogo favorito se chama Fazenda 3D."),
        ):
            tab = tabs.add(nome)
            ctk.CTkLabel(tab, text=dica, wraplength=420,
                         justify="left").pack(anchor="w", padx=8, pady=(7, 3))
            box = ctk.CTkTextbox(tab, wrap="word", height=72)
            box.pack(fill="both", expand=True, padx=8, pady=(0, 8))
            box.insert("1.0", app.ensino[chave])
            self.campos[chave] = box
        if not app.ensino_ok:
            self.status.configure(
                text="Não consegui ler o arquivo anterior; ele não será sobrescrito.")

    def dados(self):
        dado = {k: box.get("1.0", "end-1c").strip() for k, box in self.campos.items()}
        if len(dado["estilo"]) > 450:
            raise ValueError("Use até 450 caracteres na aba Jeito de falar.")
        if any(len(v) > 18000 for v in dado.values()):
            raise ValueError("Aba muito grande. Use exemplos mais curtos.")
        core.pares(dado["correcoes"])  # valida o formato
        return dado

    def salvar(self):
        try:
            if not self.app.ensino_ok:
                raise ValueError(
                    "O arquivo anterior será preservado. Renomeie-o primeiro.")
            dado = self.dados()
            core.gravar_ensino(self.app.ensino_path, dado)
        except (OSError, ValueError) as exc:
            self.status.configure(text=str(exc))
            return
        self.app.ensino = dado
        self.app.modelo.treinar_com_ensino(dado)
        self.status.configure(text="Salvo! Meu modelo já aprendeu com isso.")

    def exportar(self):
        try:
            dado = self.dados()
            exemplos = core.pares(dado["correcoes"])
            if not exemplos:
                raise ValueError(
                    "Escreva pelo menos uma pergunta => resposta na aba Correções.")
        except ValueError as exc:
            self.status.configure(text=str(exc))
            return
        nome = filedialog.asksaveasfilename(
            parent=self, initialfile="exemplos-cora.jsonl",
            defaultextension=".jsonl", filetypes=[("JSONL", "*.jsonl")])
        if not nome:
            return
        sistema = core.INSTRUCOES + (
            "\nEstilo: " + dado["estilo"] if dado["estilo"] else "")
        linhas = [
            json.dumps({"messages": [
                {"role": "system", "content": sistema},
                {"role": "user", "content": p},
                {"role": "assistant", "content": r},
            ]}, ensure_ascii=False)
            for p, r in exemplos
        ]
        try:
            Path(nome).write_text("\n".join(linhas) + "\n", encoding="utf-8")
        except OSError as exc:
            self.status.configure(text=str(exc))
            return
        self.status.configure(
            text=f"{len(linhas)} exemplo(s) exportado(s), sem incluir o histórico.")


class Cora(ctk.CTk):
    def __init__(self, arquivo=ARQUIVO, ensino_path=ENSINAMENTOS):
        ctk.set_appearance_mode("dark")
        super().__init__()
        self.arquivo, self.ensino_path = arquivo, ensino_path
        self.resultados = queue.Queue()
        self.ocupada = False
        self.escola = None
        self.ensino_ok = True
        try:
            self.ensino = core.ler_ensino(ensino_path)
        except (OSError, ValueError):
            self.ensino = dict.fromkeys(core.CHAVES_ENSINO, "")
            self.ensino_ok = False
        self.modelo = ModeloCora(MODELO_ARQUIVO)
        self.modelo.treinar_com_ensino(self.ensino)
        self.memoria_valida = True
        try:
            self.historico = core.carregar_memoria(arquivo)
        except (OSError, ValueError):
            self.historico = []
            self.memoria_valida = False

        self.title("Cora 5.0")
        self.geometry("820x610")
        self.minsize(520, 420)
        self.configure(fg_color="#10101e")

        header = ctk.CTkFrame(self, fg_color="#201c35", corner_radius=20)
        header.pack(fill="x", padx=20, pady=(18, 12))
        botoes = ctk.CTkFrame(header, fg_color="transparent")
        botoes.pack(side="right", padx=15, pady=10)
        ctk.CTkButton(botoes, text="Ensinar a Cora", width=126,
                      command=self.abrir_escola).pack(side="left", padx=(0, 8))
        ctk.CTkButton(botoes, text="Exportar conversa", width=136,
                      command=self.exportar_conversa).pack(side="left", padx=(0, 8))
        ctk.CTkButton(botoes, text="Limpar memória", width=126,
                      fg_color="#5a2d43", hover_color="#743a56",
                      command=self.limpar_memoria).pack(side="left")
        ctk.CTkLabel(header, text="Cora   5.0", text_color="#f9efff",
                     font=("Segoe UI", 30, "bold")).pack(anchor="w", padx=20, pady=(12, 1))
        self.subtitulo = ctk.CTkLabel(
            header, text={
                "ollama": f"Chat local • {core.MODELO_PADRAO} • verificando o Ollama…",
                "claude": f"Claude via API • {core.MODELO_CLAUDE}",
                "claude-code": "Claude Code neste PC",
            }.get(BACKEND, "Chat local • modelo próprio da Cora • sem internet"),
            text_color="#c8b7e8", font=("Segoe UI", 13))
        self.subtitulo.pack(anchor="w", padx=20, pady=(0, 13))

        rodape = ctk.CTkFrame(self, fg_color="transparent")
        rodape.pack(side="bottom", fill="x", padx=20, pady=(1, 14))
        self.status = ctk.CTkLabel(rodape, text="Pronta pra conversar.",
                                   text_color="#c8b7e8", anchor="w",
                                   justify="left", wraplength=700)
        self.status.pack(fill="x", pady=(0, 4))
        campo = ctk.CTkFrame(rodape, fg_color="transparent")
        campo.pack(fill="x")
        self.entrada = ctk.CTkEntry(
            campo, height=44, placeholder_text="Escreva sua mensagem aqui…",
            font=("Segoe UI", 14), fg_color="#211c35", border_color="#8469c6")
        self.entrada.pack(side="left", fill="x", expand=True)
        self.entrada.bind("<Return>", self.enviar)
        self.botao = ctk.CTkButton(campo, text="Enviar", width=88, height=44,
                                   fg_color="#7550ca", hover_color="#8c6add",
                                   command=self.enviar)
        self.botao.pack(side="left", padx=(9, 0))

        self.texto = ctk.CTkTextbox(self, wrap="word", corner_radius=16,
                                    fg_color="#181629", text_color="#fff3ff",
                                    font=("Segoe UI", 14), state="disabled")
        self.texto.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        if self.historico:
            for m in self.historico:
                self.linha("Você" if m["role"] == "user" else "Cora", m["content"])
        else:
            self.linha("Cora", "Oi! Sobre o que você quer conversar?")
        if not self.memoria_valida:
            self.status.configure(
                text="Não consegui ler a memória antiga. Não vou sobrescrever esse arquivo.")

        if BACKEND == "ollama":
            threading.Thread(target=self._checar_ollama, daemon=True).start()
        self.after(60, self.checar)
        self.after_idle(self.entrada.focus_set)

    # ------------------------------------------------------------- exibição
    def _acrescentar(self, texto):
        self.texto.configure(state="normal")
        self.texto.insert("end", texto)
        self.texto.configure(state="disabled")
        self.texto.see("end")

    def linha(self, autor, texto):
        self._acrescentar(f"{autor}\n{texto}\n\n")

    # --------------------------------------------------------------- ações
    def abrir_escola(self):
        if self.escola is not None and self.escola.winfo_exists():
            self.escola.lift()
            self.escola.focus_set()
        else:
            self.escola = Escola(self)

    def limpar_memoria(self):
        if self.ocupada:
            return
        if not messagebox.askyesno(
                "Limpar memória",
                "Apagar o histórico da conversa salvo neste PC?\n"
                "Os ensinamentos não serão apagados.", parent=self):
            return
        try:
            self.arquivo.unlink(missing_ok=True)
        except OSError as exc:
            self.status.configure(text=f"Não consegui apagar a memória: {exc}")
            return
        self.historico = []
        self.modelo = ModeloCora(MODELO_ARQUIVO)
        self.modelo.treinar_com_ensino(self.ensino)
        self.memoria_valida = True
        self.texto.configure(state="normal")
        self.texto.delete("1.0", "end")
        self.texto.configure(state="disabled")
        self.linha("Cora", "Memória limpa! Sobre o que você quer conversar?")
        self.status.configure(text="Histórico apagado deste PC.")

    def exportar_conversa(self):
        if not self.historico:
            self.status.configure(text="Ainda não há conversa para exportar.")
            return
        nome = filedialog.asksaveasfilename(
            parent=self, initialfile="conversa-cora.md",
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("Texto", "*.txt")])
        if not nome:
            return
        linhas = ["# Conversa com a Cora\n"]
        for m in self.historico:
            autor = "Você" if m["role"] == "user" else "Cora"
            linhas.append(f"**{autor}:** {m['content']}\n")
        try:
            Path(nome).write_text("\n".join(linhas), encoding="utf-8")
        except OSError as exc:
            self.status.configure(text=str(exc))
            return
        self.status.configure(text="Conversa exportada.")

    # -------------------------------------------------------------- conversa
    def _checar_ollama(self):
        self.resultados.put(("ollama", core.ollama_disponivel()))

    def enviar(self, _=None):
        if self.ocupada:
            return
        texto = self.entrada.get().strip()
        if not texto:
            return
        self.entrada.delete(0, "end")
        self.linha("Você", texto)
        self.ocupada = True
        self.botao.configure(state="disabled")
        self.status.configure(text="Cora está pensando…")
        mensagens = self.historico[-core.MAX_HISTORICO:] + [
            {"role": "user", "content": texto}]
        ensino = dict(self.ensino)

        def trabalho():
            try:
                aprovada = core.correcao_exata(ensino, texto)
                if aprovada is not None:
                    self.resultados.put(("inicio", "Cora · correção ensinada"))
                    self.resultados.put(("pedaco", aprovada))
                    self.resultados.put(("fim", mensagens, aprovada))
                    return
                self.resultados.put(("inicio", "Cora"))
                if BACKEND in ("ollama", "claude"):
                    stream = (core.responder_stream if BACKEND == "ollama"
                              else core.responder_claude_stream)
                    completa = ""
                    for pedaco in stream(mensagens, ensino):
                        completa += pedaco
                        self.resultados.put(("pedaco", pedaco))
                    self.resultados.put(("fim", mensagens, completa.strip()))
                elif BACKEND == "claude-code":
                    resposta = core.responder_claude_code(mensagens, ensino)
                    for palavra in resposta.split(" "):
                        self.resultados.put(("pedaco", palavra + " "))
                        time.sleep(0.02)
                    self.resultados.put(("fim", mensagens, resposta))
                else:
                    resposta = self.modelo.responder(texto)
                    for palavra in resposta.split(" "):
                        self.resultados.put(("pedaco", palavra + " "))
                        time.sleep(0.03)  # efeito de digitação
                    self.resultados.put(("fim", mensagens, resposta))
            except Exception as exc:  # mostra o erro e devolve o texto digitado
                self.resultados.put(("erro", mensagens, str(exc)))

        threading.Thread(target=trabalho, daemon=True).start()

    def checar(self):
        try:
            while True:
                evento = self.resultados.get_nowait()
                tipo = evento[0]
                if tipo == "ollama":
                    estado = "Ollama conectado" if evento[1] else "Ollama não encontrado"
                    self.subtitulo.configure(
                        text=f"Chat local • {core.MODELO_PADRAO} • {estado}")
                elif tipo == "inicio":
                    self._acrescentar(f"{evento[1]}\n")
                elif tipo == "pedaco":
                    self._acrescentar(evento[1])
                    self.status.configure(text="Cora está respondendo…")
                elif tipo == "fim":
                    _, mensagens, resposta = evento
                    self._acrescentar("\n\n")
                    self.ocupada = False
                    self.botao.configure(state="normal")
                    self.historico = (
                        mensagens + [{"role": "assistant", "content": resposta}]
                    )[-core.MAX_HISTORICO:]
                    try:
                        if not self.memoria_valida:
                            raise OSError("Memória antiga preservada")
                        core.salvar_memoria(self.arquivo, self.historico)
                    except OSError:
                        self.status.configure(
                            text="Resposta recebida. Não consegui gravar a memória.")
                    else:
                        self.status.configure(text="Conversa salva neste PC.")
                    self.entrada.focus_set()
                elif tipo == "erro":
                    _, mensagens, erro = evento
                    self._acrescentar("\n\n")
                    self.ocupada = False
                    self.botao.configure(state="normal")
                    self.status.configure(text=erro)
                    if not self.entrada.get():
                        self.entrada.insert(0, mensagens[-1]["content"])
        except queue.Empty:
            pass
        self.after(60, self.checar)


if __name__ == "__main__":
    Cora().mainloop()
