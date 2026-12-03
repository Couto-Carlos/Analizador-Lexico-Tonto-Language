# gerador_arvore.py
import os
import re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

# (cor de fundo, cor do texto) por categoria de símbolo
CORES = {
    "global":    ("#1E293B", "#FFFFFF"),
    "package":   ("#0369A1", "#FFFFFF"),
    "class":     ("#0F766E", "#FFFFFF"),
    "datatype":  ("#7C3AED", "#FFFFFF"),
    "enum":      ("#B45309", "#FFFFFF"),
    "attribute": ("#CCFBF1", "#134E4A"),
    "relation":  ("#E2E8F0", "#0F172A"),
    "instance":  ("#FEF3C7", "#78350F"),
    "genset":    ("#FEF3C7", "#78350F"),
}
MAX_FOLHAS = 8


class GeradorArvoreGrafica:
    def __init__(self, nome_arquivo, ambiente, resultado_semantico):
        self.nome_arquivo = os.path.basename(nome_arquivo)
        self.raiz_tabelas = ambiente.raiz
        self.resultado = resultado_semantico

    def _medir_caixa(self, titulo):
        linhas = titulo.split("\n")
        max_chars = max(len(linha) for linha in linhas)
        largura = max(2.2, max_chars * 0.115)
        altura = 0.55 + len(linhas) * 0.28
        return largura, altura

    # árvore de tabelas
    def _no_tabela(self, escopo, simbolo=None):
        """Nó de uma tabela: filhos = tabelas aninhadas + símbolos simples."""
        tipo = escopo.tipo
        cor, texto = CORES.get(tipo, ("#334155", "#FFFFFF"))
        if tipo == "global":
            titulo = f"Tabela global\n[{self.nome_arquivo}]"
        else:
            titulo = f"Tabela: {escopo.nome}\n<{tipo}>"
            if simbolo and simbolo.get("estereotipo"):
                titulo = f"Tabela: {escopo.nome}\n<<{simbolo['estereotipo']}>>"
        no = {"titulo": titulo, "cor": cor, "texto": texto, "filhos": []}

        folhas = []
        for chave, s in escopo.tabela.items():
            if "escopo" in s:
                no["filhos"].append(self._no_tabela(s["escopo"], s))
            else:
                folhas.append(s)

        for s in folhas[:MAX_FOLHAS]:
            cor_f, texto_f = CORES.get(s["categoria"], ("#E2E8F0", "#0F172A"))
            rotulo = s.get("nome") or s.get("estereotipo") or "(relação)"
            detalhe = s.get("tipo_dado") or s.get("estereotipo") or s["categoria"]
            if s["categoria"] == "relation" and s.get("alvo"):
                detalhe = f"-> {s['alvo']}"
            no["filhos"].append({"titulo": f"{rotulo}\n({detalhe})",
                                 "cor": cor_f, "texto": texto_f, "filhos": []})
        if len(folhas) > MAX_FOLHAS:
            no["filhos"].append({"titulo": f"+{len(folhas) - MAX_FOLHAS}\nsímbolos",
                                 "cor": "#F1F5F9", "texto": "#475569", "filhos": []})
        return no

    # ramo da semântica
    @staticmethod
    def _rotulo(texto, prefixo):
        """Rótulo do nó: tipo da mensagem + elemento citado entre aspas."""
        tag = texto.split(":")[0].replace(f"{prefixo} ", f"{prefixo}\n")
        alvo = re.search(r"'([^']+)'", texto)
        if alvo:
            tag += f"\n{alvo.group(1)}"
        return tag

    def _no_semantica(self):
        padroes = self.resultado.get("padroes", [])
        filhos = []
        for p in padroes:
            linha = f" (L.{p['linha']})" if p.get("linha") else ""
            if p["completo"]:
                marca, cor, texto = ("✔ coerção" if p["coagido"] else "✔ completo"), "#DCFCE7", "#14532D"
            else:
                marca, cor, texto = "~ incompleto", "#FFEDD5", "#7C2D12"
            filhos.append({"titulo": f"{p['padrao']}\n{p['elemento']}{linha}\n{marca}",
                           "cor": cor, "texto": texto, "filhos": []})
        for c in self.resultado.get("coercoes", []):
            filhos.append({"titulo": self._rotulo(c, "Coerção"),
                           "cor": "#FEE2E2", "texto": "#7F1D1D", "filhos": []})
        for d in self.resultado.get("deducoes", []):
            filhos.append({"titulo": self._rotulo(d, "Dedução"),
                           "cor": "#FEF9C3", "texto": "#713F12", "filhos": []})
        erros = self.resultado.get("erros", [])
        if erros:
            filhos.append({"titulo": f"Erros\n({len(erros)})", "cor": "#FECACA",
                           "texto": "#7F1D1D", "filhos": []})
        return {"titulo": f"Semântica ODPs\n({len(padroes)} padrões)",
                "cor": "#6D28D9", "texto": "#FFFFFF", "filhos": filhos}

    def _construir_estrutura(self):
        raiz = self._no_tabela(self.raiz_tabelas)
        raiz["filhos"].append(self._no_semantica())
        return raiz

    # layout
    def _largura_subarvore(self, no, margem=0.65):
        largura_propria, _ = self._medir_caixa(no["titulo"])
        if not no["filhos"]:
            no["_largura_sub"] = largura_propria + margem
            return no["_largura_sub"]
        soma_filhos = sum(self._largura_subarvore(f, margem=margem) for f in no["filhos"])
        no["_largura_sub"] = max(largura_propria + margem, soma_filhos)
        return no["_largura_sub"]

    def _posicionar_nos(self, no, x_esquerda, nivel, espacamento_y, posicoes, arestas):
        largura_sub = no["_largura_sub"]
        x_centro = x_esquerda + largura_sub / 2.0
        y = -nivel * espacamento_y
        posicoes.append((x_centro, y, no, nivel))

        if no["filhos"]:
            soma_filhos = sum(f["_largura_sub"] for f in no["filhos"])
            cursor = x_esquerda + (largura_sub - soma_filhos) / 2.0
            y_filho = -(nivel + 1) * espacamento_y
            for filho in no["filhos"]:
                x_filho = cursor + filho["_largura_sub"] / 2.0
                arestas.append(((x_centro, y), (x_filho, y_filho)))
                self._posicionar_nos(filho, cursor, nivel + 1, espacamento_y, posicoes, arestas)
                cursor += filho["_largura_sub"]

    def gerar_imagem(self, caminho_saida="arvore_compilacao.png", abrir=True):
        raiz = self._construir_estrutura()
        largura_total = self._largura_subarvore(raiz, margem=0.75)

        posicoes, arestas = [], []
        espacamento_y = 2.4
        self._posicionar_nos(raiz, 0.0, 0, espacamento_y, posicoes, arestas)
        max_nivel = max(n for _, _, _, n in posicoes)

        fig_w = max(18, largura_total * 0.72)
        fig_h = max(7, (max_nivel + 1) * 2.2 + 1.5)
        fig, ax = plt.subplots(figsize=(fig_w, fig_h), dpi=150)
        ax.set_facecolor("#F8FAFC")
        fig.patch.set_facecolor("#F8FAFC")

        for (x1, y1), (x2, y2) in arestas:
            ym = (y1 + y2) / 2.0
            ax.plot([x1, x1, x2, x2], [y1, ym, ym, y2],
                    color="#94A3B8", linewidth=1.5, zorder=1)

        min_y = 0.0
        for x, y, no, _ in posicoes:
            box_w, box_h = self._medir_caixa(no["titulo"])
            min_y = min(min_y, y - box_h / 2.0)
            ax.add_patch(FancyBboxPatch(
                (x - box_w / 2.0, y - box_h / 2.0), box_w, box_h,
                boxstyle="round,pad=0.06,rounding_size=0.12",
                facecolor=no["cor"], edgecolor="#475569", linewidth=1.1, zorder=2))
            ax.text(x, y, no["titulo"], ha="center", va="center",
                    fontsize=8.0, fontweight="bold", color=no["texto"], zorder=3)

        ax.set_xlim(-0.8, largura_total + 0.8)
        ax.set_ylim(min_y - 0.6, 1.3)
        ax.axis("off")
        plt.title(f"Árvore de Tabelas de Símbolos TONTO — {self.nome_arquivo}",
                  fontsize=13, fontweight="bold", color="#0F172A", pad=14)
        plt.tight_layout()
        plt.savefig(caminho_saida, bbox_inches="tight")
        plt.close(fig)

        print(f"\n Árvore gráfica gerada com sucesso em: {os.path.abspath(caminho_saida)}")
        if abrir and os.name == "nt":
            os.startfile(caminho_saida)