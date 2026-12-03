# tabela_simbolos.py


class TabelaSimbolos:
    def __init__(self, prev=None, nome="global", tipo="global"):
        self.tabela = {}
        self.prev = prev
        self.nome = nome
        self.tipo = tipo
        self.filhos = []

    def put(self, chave, simbolo):
        if chave in self.tabela:
            return False
        self.tabela[chave] = simbolo
        return True

    def get(self, chave):
        st = self
        while st is not None:
            if chave in st.tabela:
                return st.tabela[chave]
            st = st.prev
        return None

    def novo_escopo(self, nome, tipo):
        filho = TabelaSimbolos(prev=self, nome=nome, tipo=tipo)
        self.filhos.append(filho)
        return filho


def percorrer(escopo):
    for s in escopo.tabela.values():
        yield s
        if 'escopo' in s:
            yield from percorrer(s['escopo'])


def imprimir_arvore(escopo, nivel=0):
    recuo = "    " * nivel
    print(f"{recuo}[tabela {escopo.tipo}: {escopo.nome}]")
    for chave, s in escopo.tabela.items():
        print(f"{recuo}  - {chave} ({s['categoria']})")
        if 'escopo' in s:
            imprimir_arvore(s['escopo'], nivel + 1)


class Ambiente:
    def __init__(self):
        self.resetar()

    def resetar(self):
        self.raiz = TabelaSimbolos()
        self.atual = self.raiz
        self.usos = []
        self.erros = []
        self.importados = []
        self.nao_resolvidos = []
        self.carregados = []
        self.arquivo_atual = None
        self.arquivo_principal = None

    def entrar(self, simbolo):
        filho = self.atual.novo_escopo(simbolo['nome'], simbolo['categoria'])
        simbolo['escopo'] = filho
        self.atual = filho

    def sair(self):
        if self.atual.prev is not None:
            self.atual = self.atual.prev

    def declarar(self, chave, simbolo):
        simbolo.setdefault('arquivo', self.arquivo_atual)
        if not self.atual.put(chave, simbolo):
            self.erros.append({
                'mensagem': f"{self.arquivo_atual}, linha {simbolo.get('linha')}: "
                            f"'{simbolo['nome']}' já foi declarado em '{self.atual.nome}'.",
                'sugestao': "Renomeie um dos elementos."})

    def usar(self, nome, linha, descricao):
        self.usos.append((self.atual, nome, linha, descricao, self.arquivo_atual))

    def verificar_usos(self):
        por_pacote = {}
        for pac in self.raiz.tabela.values():
            if pac['categoria'] == 'package' and 'escopo' in pac:
                por_pacote[pac['nome']] = {
                    s['nome'] for s in percorrer(pac['escopo'])
                    if s['categoria'] in ('class', 'datatype', 'enum')}

        visiveis = {}
        for i in self.importados:
            visiveis.setdefault(i['arquivo'], set()).add(i['nome'])

        for escopo, nome, linha, desc, arquivo in self.usos:
            achado = escopo.get(nome)
            if achado is not None and achado['categoria'] != 'package':
                continue
            if any(nome in por_pacote.get(p, ()) for p in visiveis.get(arquivo, ())):
                continue
            self.erros.append({
                'mensagem': f"{arquivo}, linha {linha}: '{nome}' não foi declarado ({desc}).",
                'sugestao': "Declare a classe/tipo no pacote, importe o pacote que a contém "
                            "ou corrija a grafia."})

    def obter_resumo(self):
        simbolos = list(percorrer(self.raiz))

        def nomes(*categorias):
            return [s['nome'] or s['estereotipo'] or '(sem nome)'
                    for s in simbolos if s['categoria'] in categorias]

        return {
            'Pacotes': nomes('package'),
            'Classes': nomes('class'),
            'Atributos': nomes('attribute'),
            'Relações': nomes('relation'),
            'Tipos': nomes('datatype', 'enum'),
            'Indivíduos': nomes('instance'),
            'Gensets': nomes('genset'),
        }