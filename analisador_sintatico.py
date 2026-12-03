# analisador_sintatico.py

import ply.yacc as yacc
from analisador_lexico import tokens, lexer, find_column
from tabela_simbolos import Ambiente

ambiente = Ambiente()
erros_sintaticos = []


class ErroSintatico(Exception):
    """Interrompe a análise no primeiro erro sintático."""


def analisar(codigo, nome_arquivo=None, resetar=True):
    """Roda léxico + sintático (as ações semânticas montam as tabelas).
    Devolve True se não houve erro sintático.
    Com resetar=False, acumula no ambiente atual (usado pelo carregador de imports);
    nesse caso verificar_usos() é chamado pelo carregador, depois de todos os arquivos."""
    if resetar:
        ambiente.resetar()
        erros_sintaticos.clear()
    ambiente.arquivo_atual = nome_arquivo
    lexer.lineno = 1
    lexer.ultimo_inicio_linha = 0
    try:
        parser.parse(codigo, lexer=lexer)
    except ErroSintatico:
        ambiente.atual = ambiente.raiz
        return False
    if resetar:
        ambiente.verificar_usos()
    return True


def p_program(p):
    '''program : import_list package_list
               | package_list
               | empty'''


def p_import_list(p):
    '''import_list : import_list import_decl
                   | import_decl'''


def p_import_decl(p):
    '''import_decl : IMPORT_KW CLASS_NAME'''
    ambiente.importados.append({'nome': p[2], 'linha': p.lineno(2),
                                'arquivo': ambiente.arquivo_atual})


def p_package_list(p):
    '''package_list : package_list package_decl
                    | package_decl'''


def p_package_head(p):
    '''package_head : PACKAGE_KW CLASS_NAME
                    | PACKAGE_KW RELATION_NAME'''
    simbolo = {'categoria': 'package', 'nome': p[2], 'linha': p.lineno(2)}
    ambiente.declarar(p[2], simbolo)
    ambiente.entrar(simbolo)
    p[0] = simbolo


def p_package_decl(p):
    '''package_decl : package_head LBRACE statement_list RBRACE
                    | package_head LBRACE RBRACE
                    | package_head statement_list
                    | package_head'''
    ambiente.sair()


def p_statement_list(p):
    '''statement_list : statement_list statement
                      | statement'''


def p_statement(p):
    '''statement : class_decl
                 | datatype_decl
                 | enum_decl
                 | genset_decl
                 | external_relation'''


def p_open_block(p):
    '''open_block :'''
    ambiente.entrar(p[-2])


def p_class_list(p):
    '''class_list : class_list CLASS_NAME
                  | CLASS_NAME'''
    p[0] = p[1] + [p[2]] if len(p) == 3 else [p[1]]


def p_of_opt(p):
    '''of_opt : OF_KW RESERVED_WORD
              | OF_KW RELATION_NAME
              | empty'''
    p[0] = p[2] if len(p) == 3 else None


def p_specializes_opt(p):
    '''specializes_opt : SPECIALIZES class_list
                       | empty'''
    p[0] = p[2] if len(p) == 3 else []


def p_class_head(p):
    '''class_head : STEREOTYPE_CLASS CLASS_NAME of_opt specializes_opt'''
    nome, linha = p[2], p.lineno(2)
    simbolo = {'categoria': 'class', 'nome': nome, 'estereotipo': p[1],
               'natureza': p[3], 'especializa': p[4], 'linha': linha}
    ambiente.declarar(nome, simbolo)
    for base in p[4]:
        ambiente.usar(base, linha, f"classe base de '{nome}'")
    p[0] = simbolo


def p_class_decl(p):
    '''class_decl : class_head LBRACE open_block class_member_list RBRACE
                  | class_head LBRACE open_block RBRACE
                  | class_head'''
    if len(p) > 2:
        ambiente.sair()


def p_class_member_list(p):
    '''class_member_list : class_member_list class_member
                         | class_member'''


def p_class_member(p):
    '''class_member : attribute_decl
                    | internal_relation'''


def p_attribute_decl(p):
    '''attribute_decl : attr_name COLON type_ref opt_card opt_meta'''
    nome, linha = p[1]
    tipo, nativo = p[3]
    ambiente.declarar(nome, {'categoria': 'attribute', 'nome': nome,
                             'tipo_dado': tipo, 'cardinalidade': p[4],
                             'meta': p[5], 'linha': linha})
    if not nativo:
        ambiente.usar(tipo, linha, f"tipo do atributo '{nome}'")


def p_attr_name(p):
    '''attr_name : RELATION_NAME
                 | NATIVE_TYPE
                 | STEREOTYPE_CLASS
                 | STEREOTYPE_RELATION'''
    p[0] = (p[1], p.lineno(1))


def p_type_ref(p):
    '''type_ref : NATIVE_TYPE
                | CLASS_NAME
                | NEW_TYPE'''
    p[0] = (p[1], p.slice[1].type == 'NATIVE_TYPE')


def p_opt_card(p):
    '''opt_card : cardinality
                | empty'''
    p[0] = p[1]


def p_opt_meta(p):
    '''opt_meta : LBRACE meta_list RBRACE
                | empty'''
    p[0] = p[2] if len(p) == 4 else []


def p_meta_list(p):
    '''meta_list : meta_list meta_item
                 | meta_item'''
    p[0] = p[1] + [p[2]] if len(p) == 3 else [p[1]]


def p_meta_item(p):
    '''meta_item : META_ATTRIBUTE
                 | META_ATTRIBUTE RELATION_NAME'''
    p[0] = p[1] if len(p) == 2 else f"{p[1]} {p[2]}"


def p_cardinality(p):
    '''cardinality : LBRACKET bound RBRACKET
                   | LBRACKET bound RANGE bound RBRACKET'''
    p[0] = p[2] if len(p) == 4 else f"{p[2]}..{p[4]}"


def p_bound(p):
    '''bound : NUMBER
             | STAR'''
    p[0] = str(p[1])


def p_rel_symbol(p):
    '''rel_symbol : ASSOCIATION_LINE
                  | REL_BI_DIR
                  | REL_UNI_DIR'''
    p[0] = p[1]


def p_rel_tail(p):
    '''rel_tail : rel_symbol opt_card CLASS_NAME
                | rel_symbol RELATION_NAME rel_symbol opt_card CLASS_NAME'''
    if len(p) == 4:
        p[0] = {'nome': None, 'card_origem': None, 'simbolo': p[1],
                'card_alvo': p[2], 'alvo': p[3], 'linha': p.lineno(3)}
    else:
        p[0] = {'nome': p[2], 'card_origem': None, 'simbolo': p[1],
                'card_alvo': p[4], 'alvo': p[5], 'linha': p.lineno(5)}


def p_rel_spec(p):
    '''rel_spec : opt_card rel_tail'''
    p[2]['card_origem'] = p[1]
    p[0] = p[2]


def registrar_relacao(estereotipo, origem, spec, externa, linha_origem=None):
    nome = spec['nome']
    chave = nome if nome else f"<relacao{len(ambiente.atual.tabela)}>"
    ambiente.declarar(chave, {
        'categoria': 'relation', 'nome': nome, 'estereotipo': estereotipo,
        'origem': origem, 'alvo': spec['alvo'],
        'card_origem': spec['card_origem'], 'card_alvo': spec['card_alvo'],
        'simbolo': spec['simbolo'], 'externa': externa, 'linha': spec['linha']})
    rotulo = f"relação '{nome}'" if nome else f"relação de '{origem}'"
    if externa:
        ambiente.usar(origem, linha_origem, f"origem da {rotulo}")
    ambiente.usar(spec['alvo'], spec['linha'], f"alvo da {rotulo}")


def p_internal_relation(p):
    '''internal_relation : AT STEREOTYPE_RELATION rel_spec
                         | rel_tail'''
    # dentro de uma classe a origem é a própria classe (tabela atual)
    if len(p) == 4:
        registrar_relacao(p[2], ambiente.atual.nome, p[3], False)
    else:
        registrar_relacao(None, ambiente.atual.nome, p[1], False)


def p_external_relation(p):
    '''external_relation : AT STEREOTYPE_RELATION RELATION_KW CLASS_NAME rel_spec
                         | RELATION_KW CLASS_NAME rel_spec'''
    if len(p) == 6:
        registrar_relacao(p[2], p[4], p[5], True, p.lineno(4))
    else:
        registrar_relacao(None, p[2], p[3], True, p.lineno(2))


def p_type_name(p):
    '''type_name : CLASS_NAME
                 | NEW_TYPE'''
    p[0] = (p[1], p.lineno(1))


def p_datatype_head(p):
    '''datatype_head : DATATYPE_KW type_name'''
    nome, linha = p[2]
    simbolo = {'categoria': 'datatype', 'nome': nome, 'linha': linha}
    ambiente.declarar(nome, simbolo)
    p[0] = simbolo


def p_datatype_decl(p):
    '''datatype_decl : datatype_head LBRACE open_block attribute_list RBRACE
                     | datatype_head LBRACE open_block RBRACE
                     | datatype_head'''
    if len(p) > 2:
        ambiente.sair()


def p_attribute_list(p):
    '''attribute_list : attribute_list attribute_decl
                      | attribute_decl'''


def p_enum_head(p):
    '''enum_head : ENUM_KW type_name'''
    nome, linha = p[2]
    simbolo = {'categoria': 'enum', 'nome': nome, 'linha': linha}
    ambiente.declarar(nome, simbolo)
    p[0] = simbolo


def p_enum_decl(p):
    '''enum_decl : enum_head LBRACE open_block instance_list RBRACE
                 | enum_head LBRACE open_block RBRACE
                 | enum_head'''
    if len(p) > 2:
        ambiente.sair()


def p_instance_list(p):
    '''instance_list : instance_list instance_item
                     | instance_item'''


def p_instance_item(p):
    '''instance_item : INSTANCE_NAME
                     | CLASS_NAME
                     | RELATION_NAME'''
    ambiente.declarar(p[1], {'categoria': 'instance', 'nome': p[1],
                             'linha': p.lineno(1)})


def p_genset_mods(p):
    '''genset_mods : genset_mods GENSET_MOD
                   | GENSET_MOD'''
    p[0] = p[1] + [p[2]] if len(p) == 3 else [p[1]]


def p_genset_head(p):
    '''genset_head : GENSET_KW CLASS_NAME
                   | genset_mods GENSET_KW CLASS_NAME'''
    if len(p) == 3:
        p[0] = ([], p[2], p.lineno(2))
    else:
        p[0] = (p[1], p[3], p.lineno(3))


def p_genset_body_list(p):
    '''genset_body_list : genset_body_list genset_body_item
                        | genset_body_item'''
    p[0] = p[1] + [p[2]] if len(p) == 3 else [p[1]]


def p_genset_body_item(p):
    '''genset_body_item : GENERAL_KW CLASS_NAME
                        | SPECIFICS_KW class_list'''
    p[0] = (p[1], p[2])


def p_genset_decl(p):
    '''genset_decl : genset_head LBRACE genset_body_list RBRACE
                   | genset_head WHERE_KW class_list SPECIALIZES CLASS_NAME'''
    restricoes, nome, linha = p[1]
    if len(p) == 5:
        geral, especificos, forma = None, [], 'bloco'
        for tipo, valor in p[3]:
            if tipo == 'general':
                geral = valor
            else:
                especificos += valor
        if geral is None or not especificos:
            ambiente.erros.append({
                'mensagem': f"{ambiente.arquivo_atual}, linha {linha}: genset '{nome}' "
                            f"precisa de 'general' e 'specifics'.",
                'sugestao': "Declare 'general Classe' e 'specifics Classe1 Classe2'."})
    else:
        geral, especificos, forma = p[5], p[3], 'where'
    # prefixo evita colisão com uma classe de mesmo nome
    ambiente.declarar(f"genset:{nome}", {
        'categoria': 'genset', 'nome': nome, 'geral': geral,
        'especificos': especificos, 'restricoes': list(restricoes),
        'forma': forma, 'linha': linha})
    if geral:
        ambiente.usar(geral, linha, f"classe geral do genset '{nome}'")
    for e in especificos:
        ambiente.usar(e, linha, f"classe específica do genset '{nome}'")


def p_empty(p):
    '''empty :'''
    p[0] = None


def p_error(p):
    if p is None:
        linha, coluna = lexer.lineno, None
        msg = "fim inesperado do arquivo (EOF)"
        sugestao = "Verifique se faltou algum '}' de fechamento."
    else:
        linha, coluna = p.lineno, find_column(p)
        msg = f"token inesperado '{p.value}' (tipo: {p.type})"
        if ambiente.atual is ambiente.raiz:
            sugestao = "Todo modelo Tonto deve começar com a declaração 'package Nome'."
        elif ambiente.atual.tipo == 'enum':
            sugestao = "Indivíduos de uma classe enumerada devem terminar em número (ex.: Blue1)."
        else:
            sugestao = ("Verifique a sintaxe: estereótipo antes do nome da classe, "
                        "cardinalidades entre colchetes e '--', '<>--' ou '--<>' nas relações.")
    erros_sintaticos.append({'arquivo': ambiente.arquivo_atual, 'linha': linha,
                             'coluna': coluna, 'mensagem': msg, 'sugestao': sugestao})
    raise ErroSintatico(msg)


parser = yacc.yacc(debug=True, write_tables=False)