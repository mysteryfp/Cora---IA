"""Cora 3.0 | Conversa local com Gemma 3 e memória em JSON."""
import json
import queue
import threading
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import customtkinter as ctk

ARQUIVO = Path(__file__).with_name("memoria.json")
MODELO = "gemma3:1b"
INSTRUCOES = (
    "Você é a Cora. Converse em português do Brasil, de forma natural, direta e amigável. "
    "Acompanhe o assunto que a pessoa escolher. Não mude de assunto para programação por conta própria. "
    "Se não souber algo, diga com sinceridade. Não diga que realizou ações fora desta conversa."
)


class SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def carregar(arquivo):
    if not arquivo.exists():
        return []
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    if not isinstance(dados, list):
        raise ValueError("Formato de memória inválido.")
    return [m for m in dados if isinstance(m, dict)
            and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)][-12:]


def salvar(arquivo, historico):
    temporario = arquivo.with_suffix(".json.tmp")
    temporario.write_text(json.dumps(historico[-12:], ensure_ascii=False, indent=2), encoding="utf-8")
    temporario.replace(arquivo)


def responder(mensagens, ensino=None):
    instrucoes=INSTRUCOES
    if ensino and any(ensino.values()):
        instrucoes+=montar_contexto(ensino,mensagens[-1]["content"])
    contexto=[{"role":m["role"],"content":m["content"][-700:]} for m in mensagens[-7:-1]]
    contexto.append(mensagens[-1])
    dados = {"model": MODELO, "stream": False, "keep_alive": "2m",
             "options": {"num_ctx": 4096, "num_predict": 240},
             "messages": [{"role": "system", "content": instrucoes}, *contexto]}
    req = Request("http://127.0.0.1:11434/api/chat", data=json.dumps(dados).encode("utf-8"),
                  headers={"Content-Type": "application/json"})
    try:
        with build_opener(ProxyHandler({}), SemRedirecionamento()).open(req, timeout=120) as resp:
            resposta = json.load(resp).get("message", {}).get("content", "").strip()
    except HTTPError as exc:
        if exc.code == 404:
            raise RuntimeError("Gemma não encontrada. No terminal, rode: ollama pull gemma3:1b") from None
        raise RuntimeError(f"O Ollama retornou o erro {exc.code}.") from None
    except (URLError, TimeoutError):
        raise RuntimeError("Ollama indisponível ou demorando demais. Abra o Ollama pelo menu Iniciar e tente de novo.") from None
    if not resposta:
        raise RuntimeError("A Gemma não devolveu texto. Tente de novo.")
    return resposta


import re
import unicodedata
from tkinter import filedialog

ENSINAMENTOS = Path(__file__).with_name("ensinamentos-cora.json")
CHAVES = ("estilo", "correcoes", "fatos")

def ler_ensino(arquivo):
    if not arquivo.exists():
        return dict.fromkeys(CHAVES, "")
    dado=json.loads(arquivo.read_text(encoding="utf-8"))
    if not isinstance(dado,dict) or any(not isinstance(dado.get(k,""),str) for k in CHAVES):
        raise ValueError("Arquivo de ensinamentos com formato inesperado.")
    return {k:dado.get(k,"") for k in CHAVES}

def pares(texto):
    lista=[]
    for linha in texto.splitlines():
        if not linha.strip():
            continue
        a, separador, b=linha.partition("=>")
        if not separador or not a.strip() or not b.strip():
            raise ValueError("Em Correções, use uma linha por exemplo: Pergunta => resposta certa")
        lista.append((a.strip(), b.strip()))
    return lista

def normal(texto):
    s=unicodedata.normalize("NFKD",texto.lower())
    return " ".join(re.findall(r"\w+", "".join(c for c in s if not unicodedata.combining(c))))

def correcao_exata(ensino, texto):
    try: exemplos=pares(ensino["correcoes"])
    except ValueError: return None
    chave=normal(texto)
    if chave:
        for pergunta,resposta in reversed(exemplos):
            if normal(pergunta)==chave: return resposta
    return None

def montar_contexto(ensino, texto):
    palavras=set(normal(texto).split())
    def prioridade(linha):
        return len(palavras & set(normal(linha).split()))
    try: exemplos=pares(ensino["correcoes"])
    except ValueError: exemplos=[]
    exemplos=sorted(exemplos,key=lambda p:prioridade(p[0]),reverse=True)
    fatos=sorted(ensino["fatos"].splitlines(),key=prioridade,reverse=True)
    return ("\nPreferências explícitas de estilo:\n"+ensino["estilo"][:450]+
            "\nFatos de referência ensinados pela pessoa:\n"+"\n".join(fatos)[:650]+
            "\nExemplos de perguntas e respostas aprovadas:\n"+
            "\n".join(f"{p} => {r}" for p,r in exemplos[:6])[:850])

def gravar_ensino(arquivo, dado):
    tmp=arquivo.with_suffix(".tmp")
    tmp.write_text(json.dumps(dado,ensure_ascii=False,indent=2),encoding="utf-8")
    tmp.replace(arquivo)

class Escola(ctk.CTkToplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app=app
        self.title("Ensinar a Cora")
        self.geometry("650x490")
        self.minsize(480,420)
        self.transient(app)
        ctk.CTkLabel(self,text="Ensinar a Cora",font=("Segoe UI",24,"bold")).pack(anchor="w",padx=18,pady=(12,3))
        ctk.CTkLabel(self,text="Só o que você escrever aqui será usado como ensinamento.",
                     wraplength=430,justify="left").pack(anchor="w",padx=18)
        self.status=ctk.CTkLabel(self,text="",anchor="w",wraplength=450,justify="left")
        self.status.pack(side="bottom",fill="x",padx=18,pady=(0,10))
        b=ctk.CTkFrame(self,fg_color="transparent")
        b.pack(side="bottom",fill="x",padx=18,pady=6)
        ctk.CTkButton(b,text="Salvar ensinamentos",command=self.salvar).pack(side="left",padx=(0,8))
        ctk.CTkButton(b,text="Exportar exemplos (.jsonl)",command=self.exportar).pack(side="left")
        tabs=ctk.CTkTabview(self)
        tabs.pack(fill="both",expand=True,padx=18,pady=8)
        self.campos={}
        for k,nome,dica in (
            ("estilo","Jeito de falar","Ex.: Use frases curtas e um tom divertido. Pode escrever várias regras."),
            ("correcoes","Correções","Use uma linha por exemplo: Qual é a cor do céu? => Azul."),
            ("fatos","Coisas pra lembrar","Um fato por linha. Ex.: Meu jogo favorito se chama Fazenda 3D."),
        ):
            tab=tabs.add(nome)
            ctk.CTkLabel(tab,text=dica,wraplength=420,justify="left").pack(anchor="w",padx=8,pady=(7,3))
            box=ctk.CTkTextbox(tab,wrap="word",height=72)
            box.pack(fill="both",expand=True,padx=8,pady=(0,8))
            box.insert("1.0",app.ensino[k])
            self.campos[k]=box
        if not app.ensino_ok:
            self.status.configure(text="Não consegui ler o arquivo anterior; ele não será sobrescrito.")

    def dados(self):
        dado={k:box.get("1.0","end-1c").strip() for k,box in self.campos.items()}
        if len(dado["estilo"])>450:
            raise ValueError("Use até 450 caracteres na aba Jeito de falar.")
        if any(len(v)>18000 for v in dado.values()):
            raise ValueError("Aba muito grande. Use exemplos mais curtos.")
        pares(dado["correcoes"])
        return dado

    def salvar(self):
        try:
            if not self.app.ensino_ok:
                raise ValueError("O arquivo anterior será preservado. Renomeie-o primeiro para começar outro.")
            dado=self.dados()
            gravar_ensino(self.app.ensino_path,dado)
        except (OSError,ValueError) as exc:
            self.status.configure(text=str(exc))
            return
        self.app.ensino=dado
        self.status.configure(text="Salvo! A próxima mensagem já usa o que você ensinou.")

    def exportar(self):
        try:
            dado=self.dados()
            exemplos=pares(dado["correcoes"])
            if not exemplos: raise ValueError("Escreva pelo menos uma pergunta => resposta na aba Correções.")
        except ValueError as exc:
            self.status.configure(text=str(exc))
            return
        nome=filedialog.asksaveasfilename(parent=self,initialfile="exemplos-cora.jsonl",
                                           defaultextension=".jsonl",filetypes=[("JSONL","*.jsonl")])
        if not nome: return
        sistema=INSTRUCOES + ("\nEstilo: "+dado["estilo"] if dado["estilo"] else "")
        linhas=[json.dumps({"messages":[{"role":"system","content":sistema},
                 {"role":"user","content":p},{"role":"assistant","content":r}]},
                 ensure_ascii=False) for p,r in exemplos]
        try: Path(nome).write_text("\n".join(linhas)+"\n",encoding="utf-8")
        except OSError as exc:
            self.status.configure(text=str(exc))
            return
        self.status.configure(text=f"{len(linhas)} exemplo(s) exportado(s), sem incluir o histórico do chat.")


class Cora(ctk.CTk):
    def __init__(self, arquivo=ARQUIVO, chat=responder, ensino_path=ENSINAMENTOS):
        ctk.set_appearance_mode("dark")
        super().__init__()
        self.arquivo, self.chat = arquivo, chat
        self.ensino_path=ensino_path
        self.ensino_ok=True
        self.escola=None
        try: self.ensino=ler_ensino(ensino_path)
        except (OSError,ValueError):
            self.ensino=dict.fromkeys(CHAVES,"")
            self.ensino_ok=False
        self.resultados = queue.Queue()
        self.ocupada = False
        self.historico = []
        self.memoria_valida = True
        try:
            self.historico = carregar(arquivo)
        except (OSError, ValueError):
            self.memoria_valida = False
        self.title("Cora 3.0")
        self.geometry("820x610")
        self.minsize(520, 420)
        self.configure(fg_color="#10101e")
        header = ctk.CTkFrame(self, fg_color="#201c35", corner_radius=20)
        header.pack(fill="x", padx=20, pady=(18, 12))
        self.ensinar_botao=ctk.CTkButton(header,text="Ensinar a Cora",width=126,command=self.abrir_escola)
        self.ensinar_botao.pack(side="right",padx=15,pady=10)
        ctk.CTkLabel(header, text="Cora   3.0", text_color="#f9efff",
                     font=("Segoe UI", 30, "bold")).pack(anchor="w", padx=20, pady=(12, 1))
        ctk.CTkLabel(header, text="Chat local • Gemma 3 • memória neste PC", text_color="#c8b7e8",
                     font=("Segoe UI", 13)).pack(anchor="w", padx=20, pady=(0, 13))
        rodape = ctk.CTkFrame(self, fg_color="transparent")
        rodape.pack(side="bottom", fill="x", padx=20, pady=(1, 14))
        self.status = ctk.CTkLabel(rodape, text="Pronta pra conversar.", text_color="#c8b7e8",
                                   anchor="w", justify="left", wraplength=460)
        self.status.pack(fill="x", pady=(0, 4))
        campo = ctk.CTkFrame(rodape, fg_color="transparent")
        campo.pack(fill="x")
        self.entrada = ctk.CTkEntry(campo, height=44, placeholder_text="Escreva sua mensagem aqui…",
                                     font=("Segoe UI", 14), fg_color="#211c35", border_color="#8469c6")
        self.entrada.pack(side="left", fill="x", expand=True)
        self.entrada.bind("<Return>", self.enviar)
        self.botao = ctk.CTkButton(campo, text="Enviar", width=88, height=44, fg_color="#7550ca",
                                   hover_color="#8c6add", command=self.enviar)
        self.botao.pack(side="left", padx=(9, 0))
        self.texto = ctk.CTkTextbox(self, wrap="word", corner_radius=16, fg_color="#181629",
                                     text_color="#fff3ff", font=("Segoe UI", 14), state="disabled")
        self.texto.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        if self.historico:
            for m in self.historico:
                self.linha("Você" if m["role"] == "user" else "Cora", m["content"])
        else:
            self.linha("Cora", "Oi! Sobre o que você quer conversar?")
        if not self.memoria_valida:
            self.status.configure(text="Não consegui ler a memória antiga. Não vou sobrescrever esse arquivo.")
        self.after(90, self.checar)
        self.after_idle(self.entrada.focus_set)

    def abrir_escola(self):
        if self.escola is not None and self.escola.winfo_exists():
            self.escola.lift()
            self.escola.focus_set()
        else:
            self.escola=Escola(self)

    def linha(self, autor, texto):
        self.texto.configure(state="normal")
        self.texto.insert("end", f"{autor}\n{texto}\n\n")
        self.texto.configure(state="disabled")
        self.texto.see("end")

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
        mensagens = self.historico[-12:] + [{"role": "user", "content": texto}]

        ensino=dict(self.ensino)
        def trabalho():
            try:
                aprovada=correcao_exata(ensino,texto)
                resposta=aprovada if aprovada is not None else self.chat(mensagens,ensino)
                self.resultados.put((mensagens,resposta,None,aprovada is not None))
            except Exception as exc:
                self.resultados.put((mensagens,None,str(exc),False))

        threading.Thread(target=trabalho, daemon=True).start()

    def checar(self):
        try:
            mensagens, resposta, erro, aprovada = self.resultados.get_nowait()
        except queue.Empty:
            pass
        else:
            self.ocupada = False
            self.botao.configure(state="normal")
            if erro is not None:
                self.status.configure(text=erro)
                if not self.entrada.get():
                    self.entrada.insert(0, mensagens[-1]["content"])
            else:
                self.linha("Cora · correção ensinada" if aprovada else "Cora", resposta)
                self.historico = (mensagens + [{"role": "assistant", "content": resposta}])[-12:]
                try:
                    if not self.memoria_valida:
                        raise OSError("Memória antiga preservada")
                    salvar(self.arquivo, self.historico)
                except OSError:
                    self.status.configure(text="Resposta recebida. Não consegui gravar no arquivo de memória.")
                else:
                    self.status.configure(text="Conversa salva neste PC.")
        self.after(90, self.checar)


if __name__ == "__main__":
    Cora().mainloop()
