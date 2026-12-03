# analisador_semantico.py
from tabela_simbolos import percorrer


class AnalisadorSemantico:
    """Valida os padrões (ODPs) dos elementos do arquivo principal.
    Classes de arquivos importados servem apenas de contexto (ancestrais, kinds).

    Tratamento de erros:
      - coerção: corrige a tabela em memória (disjoint, @material implícita,
        genset implícito);
      - sobrecarregamento: a classe usa o comportamento de um padrão sem declarar
        o estereótipo; o estereótipo é inferido e alterado na tabela, e o padrão
        passa a ser validado normalmente."""

    def __init__(self, ambiente):
        self.ambiente = ambiente
        self.principal = getattr(ambiente, 'arquivo_principal', None)
        self.padroes_encontrados = []
        self.erros_semanticos = []
        self.coercoes_aplicadas = []
        self.deducoes = []
        self._gensets_coagidos = set()  # gensets corrigidos por coerção

    def analisar(self):
        simbolos = list(percorrer(self.ambiente.raiz))
        self.classes = {s['nome']: s for s in simbolos if s['categoria'] == 'class'}
        self.gensets = [s for s in simbolos if s['categoria'] == 'genset']
        self.relacoes = [s for s in simbolos if s['categoria'] == 'relation']

        self._validar_subkind_pattern()
        self._validar_role_pattern()
        self._validar_phase_pattern()
        self._validar_relator_pattern()
        self._validar_mode_pattern()
        self._validar_role_mixin_pattern()

        return {
            'padroes': self.padroes_encontrados,
            'erros': self.erros_semanticos,
            'coercoes': self.coercoes_aplicadas,
            'deducoes': self.deducoes,
        }

    # auxiliares
    def _est(self, nome):
        return self.classes.get(nome, {}).get('estereotipo')

    def _classes_com(self, *estereotipos):
        achadas = [c for c in self.classes.values() if c['estereotipo'] in estereotipos]
        return [c['nome'] for c in sorted(achadas, key=lambda c: c['linha'])]

    def _daqui(self, nomes):
        """Só os elementos declarados no arquivo principal."""
        if not self.principal:
            return nomes
        return [n for n in nomes if self.classes[n].get('arquivo') == self.principal]

    def _do_principal(self, simbolo):
        return not self.principal or simbolo.get('arquivo') == self.principal

    def _pais(self, nome):
        """Pais diretos: 'specializes' da classe + gensets onde ela é específica."""
        pais = list(self.classes.get(nome, {}).get('especializa', []))
        for g in self.gensets:
            if nome in g['especificos'] and g['geral'] and g['geral'] not in pais:
                pais.append(g['geral'])
        return pais

    def _ancestrais(self, nome):
        vistos, fila = [], self._pais(nome)
        while fila:
            c = fila.pop(0)
            if c not in vistos:
                vistos.append(c)
                fila.extend(self._pais(c))
        return vistos

    def _kinds_de(self, nome):
        return [a for a in self._ancestrais(nome) if self._est(a) == 'kind']

    def _gensets_de(self, nome):
        return [g for g in self.gensets if nome in g['especificos']]

    def _relacoes_de(self, nome, estereotipo):
        return [r for r in self.relacoes
                if r['estereotipo'] == estereotipo and nome in (r['origem'], r['alvo'])]

    def _externos(self, nome):
        """Ancestrais que não puderam ser carregados (só existem se algum import
        não foi resolvido). Com todos os imports resolvidos, devolve []."""
        if not self.ambiente.nao_resolvidos:
            return []
        return [a for a in self._ancestrais(nome) if a not in self.classes]

    @staticmethod
    def _outro_extremo(rel, nome):
        return rel['alvo'] if rel['origem'] == nome else rel['origem']

    def _padrao(self, padrao, elemento, faltando, detalhes, coagido=False):
        self.padroes_encontrados.append({
            'padrao': padrao, 'elemento': elemento,
            'linha': self.classes[elemento]['linha'] if elemento in self.classes else None,
            'completo': not faltando, 'coagido': coagido and not faltando,
            'faltando': faltando, 'detalhes': detalhes})

    def _erro(self, padrao, linha, mensagem):
        self.erros_semanticos.append({
            'tipo': f'Erro Semântico [{padrao}]', 'linha': linha, 'mensagem': mensagem})

    def _coagir(self, padrao, mensagem):
        self.coercoes_aplicadas.append(f"Coerção [{padrao}]: {mensagem}")

    def _deduzir(self, padrao, mensagem):
        self.deducoes.append(f"Dedução [{padrao}]: {mensagem}")

    def _exigir_kind(self, nome, curto, rotulo, kinds, faltando, linha):
        """Restrição do enunciado: precisa de classe-mãe kind.
        Se um import não foi resolvido, não dá para verificar: vira dedução."""
        if kinds:
            return
        ext = self._externos(nome)
        if ext:
            self._deduzir(curto, f"'{nome}' herda de {', '.join(ext)} (import não resolvido); "
                                 f"classe-mãe kind não verificável.")
        else:
            faltando.append("classe-mãe do tipo kind")
            self._erro(f'{curto} Pattern', linha,
                       f"{rotulo} '{nome}' não tem classe-mãe do tipo kind.")

    def _exigir_disjoint(self, g, padrao):
        """Coerção: garante 'disjoint' no genset. Devolve True se alterou."""
        alterou = False
        if 'overlapping' in g['restricoes']:
            g['restricoes'].remove('overlapping')
            self._coagir(padrao, f"'overlapping' removido do genset '{g['nome']}' (conflita com disjoint).")
            alterou = True
        if 'disjoint' not in g['restricoes']:
            g['restricoes'].append('disjoint')
            self._coagir(padrao, f"adicionado 'disjoint' ao genset '{g['nome']}'.")
            alterou = True
        if alterou:
            self._gensets_coagidos.add(g['nome'])
        return alterou

    def _genset_implicito(self, padrao, candidatas):
        """Coerção: cria um genset 'disjoint' implícito para as classes sem genset,
        agrupando as que têm a mesma classe-mãe. Só age se ao menos uma das
        classes do grupo é do arquivo principal."""
        grupos = {}
        for c in candidatas:
            if self._gensets_de(c):
                continue
            pais = self._pais(c)
            if pais:
                grupos.setdefault(pais[0], []).append(c)
        for geral, membros in grupos.items():
            if not self._daqui(membros):
                continue
            nome = f"{geral}_{padrao}_implicito"
            self.gensets.append({
                'categoria': 'genset', 'nome': nome, 'geral': geral,
                'especificos': list(membros), 'restricoes': ['disjoint'],
                'forma': 'implicito', 'implicito': True,
                'linha': self.classes[membros[0]]['linha']})
            self._gensets_coagidos.add(nome)
            self._deduzir(padrao, f"{', '.join(membros)} sem genset explícito sob '{geral}'.")
            self._coagir(padrao, f"criado genset 'disjoint' implícito '{nome}' "
                                 f"({geral} -> {', '.join(membros)}).")

    def _promover(self, padrao, cand, novo, motivo, promovidos):
        """Sobrecarregamento tratado: a classe usa o comportamento de um padrão sem
        declarar o estereótipo. Altera o estereótipo na tabela (em memória)."""
        if cand in promovidos or cand not in self.classes or not self._daqui([cand]):
            return
        antigo = self.classes[cand]['estereotipo']
        self.classes[cand]['estereotipo'] = novo
        promovidos[cand] = antigo
        self._deduzir(padrao, f"'{cand}' {motivo}; inferido estereótipo '{novo}'.")
        self._coagir(padrao, f"estereótipo de '{cand}' alterado de '{antigo}' para '{novo}'.")

    @staticmethod
    def _lista(itens):
        return ', '.join(itens) if itens else '-'

    # Subkind Pattern
    def _validar_subkind_pattern(self):
        subkinds = self._classes_com('subkind')
        self._genset_implicito('Subkind', subkinds)
        for s in self._daqui(subkinds):
            linha, faltando = self.classes[s]['linha'], []
            kinds, gs = self._kinds_de(s), self._gensets_de(s)
            self._exigir_kind(s, 'Subkind', 'O subkind', kinds, faltando, linha)
            if not gs:
                faltando.append("genset disjoint")
            for g in gs:
                self._exigir_disjoint(g, 'Subkind')
            coagido = any(g['nome'] in self._gensets_coagidos for g in gs)
            self._padrao('Subkind Pattern', s, faltando,
                         f"kind: {self._lista(kinds)}; genset: {self._lista([g['nome'] for g in gs])}",
                         coagido)

    # Role Pattern
    def _validar_role_pattern(self):
        for r in self._daqui(self._classes_com('role')):
            linha, faltando = self.classes[r]['linha'], []
            kinds, gs = self._kinds_de(r), self._gensets_de(r)
            self._exigir_kind(r, 'Role', 'A role', kinds, faltando, linha)
            for g in gs:
                # genset cujo geral é roleMixin pertence ao RoleMixin Pattern,
                # onde 'disjoint' é permitido
                if self._est(g['geral']) == 'roleMixin':
                    continue
                if 'disjoint' in g['restricoes']:
                    self._erro('Role Pattern', g['linha'],
                               f"O genset '{g['nome']}' contém roles, mas 'disjoint' não se aplica a roles.")
                    g['restricoes'].remove('disjoint')
                    self._coagir('Role', f"removido 'disjoint' do genset '{g['nome']}'.")
                    self._gensets_coagidos.add(g['nome'])
            coagido = any(g['nome'] in self._gensets_coagidos for g in gs)
            self._padrao('Role Pattern', r, faltando,
                         f"kind: {self._lista(kinds)}; genset: {self._lista([g['nome'] for g in gs])}",
                         coagido)

    # Phase Pattern
    def _validar_phase_pattern(self):
        fases = self._classes_com('phase')
        self._genset_implicito('Phase', fases)
        for f in self._daqui(fases):
            linha, faltando = self.classes[f]['linha'], []
            kinds, gs = self._kinds_de(f), self._gensets_de(f)
            irmas = [q for q in fases if q != f and set(self._pais(q)) & set(self._pais(f))]
            self._exigir_kind(f, 'Phase', 'A phase', kinds, faltando, linha)
            if not irmas:
                faltando.append("ao menos uma phase irmã")
                self._erro('Phase Pattern', linha, f"A phase '{f}' não tem nenhuma phase irmã.")
                self._deduzir('Phase', f"inferida phase complementar implícita para '{f}'.")
            if not gs:
                faltando.append("genset disjoint")
            for g in gs:
                self._exigir_disjoint(g, 'Phase')
            coagido = any(g['nome'] in self._gensets_coagidos for g in gs)
            self._padrao('Phase Pattern', f, faltando,
                         f"kind: {self._lista(kinds)}; irmãs: {self._lista(irmas)}; "
                         f"genset: {self._lista([g['nome'] for g in gs])}", coagido)

    # Relator Pattern
    def _validar_relator_pattern(self):
        # sobrecarregamento: @mediation em classe que não é relator -> promove a relator
        promovidos = {}
        for m in self.relacoes:
            if (m['estereotipo'] == 'mediation' and self._do_principal(m)
                    and self._est(m['origem']) != 'relator'
                    and self._est(m['alvo']) != 'relator'):
                self._promover('Relator', m['origem'], 'relator',
                               "faz @mediation mas não é 'relator'", promovidos)

        for r in self._daqui(self._classes_com('relator')):
            linha, faltando, coagido = self.classes[r]['linha'], [], r in promovidos
            mediados = []
            for m in self._relacoes_de(r, 'mediation'):
                alvo = self._outro_extremo(m, r)
                if alvo not in mediados:
                    mediados.append(alvo)
            if len(mediados) < 2:
                faltando.append("ao menos duas mediações")
                self._erro('Relator Pattern', linha,
                           f"O relator '{r}' tem {len(mediados)} mediação(ões); são exigidas ao menos duas.")
            materiais = [m for m in self.relacoes if m['estereotipo'] == 'material'
                         and {m['origem'], m['alvo']} <= set(mediados)]
            if not materiais:
                self._erro('Relator Pattern', linha,
                           f"O relator '{r}' não tem relação @material entre os elementos mediados.")
                if len(mediados) >= 2:
                    a, b = mediados[0], mediados[1]
                    self.relacoes.append({'categoria': 'relation', 'nome': None,
                                          'estereotipo': 'material', 'origem': a, 'alvo': b,
                                          'linha': linha, 'implicita': True})
                    self._coagir('Relator', f"adicionada relação @material implícita entre '{a}' e '{b}' "
                                            f"(derivada do relator '{r}').")
                    coagido = True
                else:
                    faltando.append("relação material")
            detalhes = (f"mediações: {self._lista(mediados)}; "
                        f"material: {'sim' if materiais else ('implícita' if coagido else 'não')}")
            if r in promovidos:
                detalhes += f"; estereótipo inferido (era '{promovidos[r]}')"
            self._padrao('Relator Pattern', r, faltando, detalhes, coagido)

    # Mode Pattern
    def _validar_mode_pattern(self):
        # sobrecarregamento: @characterization/@externalDependence em classe que não é mode
        tipos_mode = ('mode', 'extrinsicMode', 'intrisicMode', 'quality')
        promovidos = {}
        for r in self.relacoes:
            if (r['estereotipo'] in ('characterization', 'externalDependence')
                    and self._do_principal(r)
                    and self._est(r['origem']) not in tipos_mode
                    and self._est(r['alvo']) not in tipos_mode):
                self._promover('Mode', r['origem'], 'mode',
                               f"usa @{r['estereotipo']} mas não é 'mode'", promovidos)

        for m in self._daqui(self._classes_com('mode', 'extrinsicMode', 'intrisicMode')):
            linha, faltando = self.classes[m]['linha'], []
            carac = self._relacoes_de(m, 'characterization')
            ext = self._relacoes_de(m, 'externalDependence')
            if not carac:
                faltando.append("@characterization")
                self._erro('Mode Pattern', linha, f"O mode '{m}' não tem @characterization.")
            if not ext:
                faltando.append("@externalDependence")
                self._erro('Mode Pattern', linha, f"O mode '{m}' não tem @externalDependence.")
            detalhes = (f"characterization: {self._lista([self._outro_extremo(r, m) for r in carac])}; "
                        f"externalDependence: {self._lista([self._outro_extremo(r, m) for r in ext])}")
            if m in promovidos:
                detalhes += f"; estereótipo inferido (era '{promovidos[m]}')"
            self._padrao('Mode Pattern', m, faltando, detalhes, coagido=m in promovidos)

    # RoleMixin Pattern
    def _validar_role_mixin_pattern(self):
        for rm in self._daqui(self._classes_com('roleMixin')):
            faltando = []
            roles = [r for r in self._classes_com('role') if rm in self._ancestrais(r)]
            conjuntos = {frozenset(self._kinds_de(r)) for r in roles if self._kinds_de(r)}
            if len(roles) < 2:
                faltando.append("ao menos duas roles")
                self._erro('RoleMixin Pattern', self.classes[rm]['linha'],
                           f"O roleMixin '{rm}' generaliza {len(roles)} role(s); são exigidas ao menos duas.")
            elif len(conjuntos) < 2:
                if any(self._externos(r) for r in roles):
                    self._deduzir('RoleMixin', f"roles de '{rm}' herdam de classe não carregada; "
                                               f"diferença de kinds não verificável.")
                else:
                    faltando.append("roles de kinds diferentes")
                    self._erro('RoleMixin Pattern', self.classes[rm]['linha'],
                               f"As roles do roleMixin '{rm}' herdam todas do mesmo kind.")
            self._padrao('RoleMixin Pattern', rm, faltando,
                         "roles: " + self._lista([f"{r} ({self._lista(self._kinds_de(r))})" for r in roles]))