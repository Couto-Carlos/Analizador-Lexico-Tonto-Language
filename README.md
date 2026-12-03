# Compilador para a linguagem TONTO

Projeto da disciplina de Compiladores, 6º período, UFERSA.
Equipe: Carlos Eduardo Couto de Castro e Adriam Keven Ferreira de Sousa.

O programa lê um arquivo `.tonto` e os arquivos que ele importa, e executa análise léxica (PLY `lex`), análise sintática (PLY `yacc`, LALR) com preenchimento da tabela de símbolos, análise semântica de Padrões de Projeto de Ontologias (ODPs) e geração de um relatório no terminal e da imagem `arvore_compilacao.png`.

## 1. Execução

```bash
git clone https://github.com/Couto-Carlos/Analizador-Lexico-Tonto-Language
cd Analizador-Lexico-Tonto-Language

pip install ply 
python main.py testes/Hospital.tonto #exemplo
```

| Arquivo | Função |
|---|---|
| `analisador_lexico.py` | tokens, expressões regulares, palavras reservadas |
| `analisador_sintatico.py` | gramática e ações que preenchem a tabela |
| `carregador.py` | lê o arquivo principal e os `import`s (um `.tonto` por pacote importado, na mesma pasta) |
| `tabela_simbolos.py` | tabelas de símbolos encadeadas por escopo |
| `analisador_semantico.py` | validação dos ODPs, coerção, sobrecarregamento e dedução |
| `gerador_arvore.py` | árvore gráfica das tabelas |
| `main.py` | execução, relatório e aviso de imports não resolvidos |

## 2. Análise léxica

Os identificadores são distinguidos pela forma do lexema: maiúscula inicial para classes, pacotes e gensets; minúscula inicial para atributos, relações e palavras reservadas; final em dígito para indivíduos de enum; final em `DataType` para novos tipos.

| Token | Expressão regular | Exemplo |
|---|---|---|
| `NUMBER` | `\d+` | `1` |
| `INSTANCE_NAME` | `[a-zA-Z][a-zA-Z_]*[0-9]+` | `Blue1` |
| `NEW_TYPE` | `[a-zA-Z]+DataType` | `AddressDataType` |
| `CLASS_NAME` | `[A-Z][a-zA-Z_]*` | `Person` |
| `RELATION_NAME` | `functional\-complexes\|[a-z][a-zA-Z_]*` | `birthDate` |
| `RANGE` | `\.\.` | `..` |
| `REL_BI_DIR` / `REL_UNI_DIR` / `ASSOCIATION_LINE` | `<>--` / `--<>` / `\-\-` | |
| `LBRACE RBRACE LPAREN RPAREN LBRACKET RBRACKET STAR AT COLON` | `\{ \} \( \) \[ \] \* @ :` | |

Ignorados: espaço, tab, `\r`, vírgula e comentários `//...`.

**Prioridade.** O `re` do Python escolhe a primeira alternativa que casa, não a mais longa. As funções valem na ordem do arquivo (`NUMBER`, `INSTANCE_NAME`, `NEW_TYPE`, `CLASS_NAME`, `RELATION_NAME`); as regras em string são ordenadas pelo tamanho da regex, com empate pela ordem de declaração. Por isso `REL_UNI_DIR` é declarada antes de `ASSOCIATION_LINE`.

**Palavras reservadas.** Todo lexema minúsculo casa em `RELATION_NAME`; a função consulta o dicionário `reserved` e troca o tipo do token quando a palavra está nele.

| Tipo | Palavras |
|---|---|
| `STEREOTYPE_CLASS` | `event situation process category mixin phaseMixin roleMixin historicalRoleMixin kind collective quantity quality mode intrisicMode extrinsicMode subkind phase role historicalRole relator` |
| `STEREOTYPE_RELATION` | `material derivation comparative mediation characterization externalDependence componentOf memberOf subCollectionOf subQualityOf instantiation termination participational participation historicalDependence creation manifestation bringsAbout triggers composition aggregation inherence value formal constitution` |
| estruturais | `package import datatype enum of specializes relation genset where general specifics` |
| `GENSET_MOD` | `disjoint complete overlapping incomplete` |
| `NATIVE_TYPE` | `number int string boolean date time datetime` |
| `META_ATTRIBUTE` | `ordered const derived subsets redefines` |
| `RESERVED_WORD` | `functional-complexes` |

**Erros léxicos.** `t_error` imprime linha, caractere e sugestão, e descarta o caractere (`skip(1)`). A análise continua depois do erro.

## 3. Análise sintática

Gramática LALR com 94 produções (numeradas em `parser.out`, gerado por `debug=True`):

```
program      ::= import* package+ | ε
package      ::= 'package' CLASS_NAME ( '{' statement* '}' | statement* )
statement    ::= class | datatype | enum | genset | external_rel
class        ::= STEREOTYPE_CLASS CLASS_NAME ('of' (RESERVED_WORD|RELATION_NAME))?
                 ('specializes' CLASS_NAME+)? ( '{' member* '}' )?
member       ::= attribute | internal_rel
attribute    ::= attr_name ':' type_ref card? ( '{' meta+ '}' )?
card         ::= '[' bound ('..' bound)? ']'      bound ::= NUMBER | '*'
rel_tail     ::= rel_symbol card? CLASS_NAME
               | rel_symbol RELATION_NAME rel_symbol card? CLASS_NAME
internal_rel ::= '@' STEREOTYPE_RELATION card? rel_tail | rel_tail
external_rel ::= ('@' STEREOTYPE_RELATION)? 'relation' CLASS_NAME card? rel_tail
datatype     ::= 'datatype' (CLASS_NAME|NEW_TYPE) ( '{' attribute* '}' )?
enum         ::= 'enum' (CLASS_NAME|NEW_TYPE) ( '{' instance* '}' )?
genset       ::= GENSET_MOD* 'genset' CLASS_NAME
                 ( '{' ('general' CLASS_NAME | 'specifics' CLASS_NAME+)+ '}'
                 | 'where' CLASS_NAME+ 'specializes' CLASS_NAME )
```

Detalhes do dialeto: chaves de pacote e de classe são opcionais; a cardinalidade de origem vem antes do símbolo e a de destino depois (`@mediation [1..*] -- [1] Student`); relações nomeadas usam `-- nome --`; estereótipos e tipos nativos podem ser nomes de atributo.

**Erros sintáticos.** O primeiro erro encerra a análise e informa arquivo, linha, coluna, token e sugestão (que varia conforme o escopo em que o erro ocorreu).

## 4. Imports

`import Nome` carrega o arquivo `Nome.tonto`, que deve estar na mesma pasta do arquivo principal (maiúsculas e minúsculas são ignoradas no nome do arquivo). O `package` declarado dentro dele deve ter o mesmo nome usado no `import`, porque é por esse nome que as classes importadas são localizadas.

O `carregador.py` funciona assim:

1. reinicia o `Ambiente` e começa pelo arquivo principal;
2. lê cada arquivo com o mesmo `Ambiente`, de modo que todos os pacotes ficam na mesma tabela global;
3. a cada arquivo lido, registra os seus `import`s e enfileira os arquivos correspondentes;
4. cada arquivo é lido uma única vez, então imports repetidos ou circulares não causam laço infinito;
5. se um `.tonto` importado não existe, o import vai para `ambiente.nao_resolvidos` e o `main.py` imprime um aviso (`AVISO: ... import 'Nome' não resolvido`);
6. um erro sintático em qualquer arquivo interrompe o carregamento;
7. só depois de ler todos os arquivos é executado `verificar_usos()`.

## 5. Tabela de símbolos

Cada bloco (global, pacote, classe, datatype, enum) tem sua tabela, ligada à do bloco externo por `prev`. `put` recusa nomes repetidos no mesmo escopo; `get` busca do escopo mais interno para o mais externo. O `Ambiente` guarda o ponteiro para a tabela atual (`entrar` / `sair`).

Os usos de nomes são anotados durante o parsing e consultados no final (`verificar_usos`), o que permite citar classes declaradas mais adiante. Relações sem nome usam a chave `<relacaoN>` e gensets usam `genset:Nome`.

Com imports, cada símbolo guarda o `arquivo` em que foi declarado, e `verificar_usos` roda depois de carregar todos os arquivos. Um uso que não é resolvido pela cadeia `prev` é procurado nas classes, tipos e enums dos pacotes importados pelo arquivo que contém o uso. Um pacote não resolve o uso de uma classe de mesmo nome.

## 6. Análise semântica

O tratamento de erros tem duas partes: a implementação interna (coerção e sobrecarregamento, que alteram a tabela de símbolos em memória) e a exibição ao usuário (o relatório do `main.py`, que mostra o que foi encontrado, deduzido e corrigido). O arquivo `.tonto` nunca é modificado.

| Padrão | Verificação | Tratamento |
|---|---|---|
| Subkind | ancestral `kind`; genset `disjoint` | coerção força `disjoint`; sem genset, cria genset `disjoint` implícito |
| Role | ancestral kind; genset sem disjoint (exceto o genset cujo geral é um roleMixin) | erro e coerção removem `disjoint` |
| Phase | ancestral `kind`; phase irmã; genset `disjoint` | coerção força `disjoint`; sem genset, cria genset `disjoint` implícito |
| Relator | ao menos duas `@mediation`; `@material` entre os mediados | coerção cria a material implícita; sobrecarregamento promove a classe com `@mediation` a `relator` |
| Mode | `@characterization` e `@externalDependence` | erro por relação ausente; sobrecarregamento promove a classe a `mode` |
| RoleMixin | ao menos duas roles de kinds diferentes; o genset do mixin pode ser disjoint | erro |

- **Coerção:** correção aplicada à tabela em memória (remover ou forçar `disjoint`, criar `@material` implícita, criar genset implícito).
- **Sobrecarregamento:** a classe usa o comportamento de um padrão sem declarar o estereótipo (por exemplo, `@mediation` em um `kind`). O estereótipo é inferido e alterado na tabela, e o padrão passa a ser validado normalmente. O relatório informa o estereótipo original.
- **Dedução:** registro do que foi inferido (genset implícito, estereótipo inferido). Também é usada quando um ancestral vem de um import não resolvido e a verificação não é possível.
- **Escopo da validação:** os padrões são validados apenas para os elementos do arquivo principal. As classes dos arquivos importados servem de contexto (ancestrais, kinds, gensets).

O relatório tem cinco seções: [1] padrões completos, [2] padrões identificados por sobrecarregamento, [3] padrões incompletos, [4] deduções e [5] erros semânticos e coerções.

## 7. Testes

Arquivos em `testes/`.

### 7.1 Teste sem import: `Hospital.tonto`

```
package Hospital

kind Unidade_Basica_De_Saude
kind Pessoa {
    nome : string [1]
    endereco : string [1]
    cpf : string [1]
    data_nascimento : date [1]
}
kind Vacina {
    tipo_De_Vacina : Tipo_De_Vacina
}

phase Crianca specializes Pessoa
phase Adolescente specializes Pessoa
phase Adulto specializes Pessoa
phase Idoso specializes Pessoa

role FuncionarioDaUBS specializes Pessoa 
role Enfermeiro specializes FuncionarioDaUBS
role Medico specializes FuncionarioDaUBS {
    especialidade : Especialidade
}
role Paciente specializes Pessoa {
    tipo_Sanguineo : TipoSanguineo
    numero_Prontuario : number
    numero_CNS : string
}

enum Especialidade {
    Clinico_Geral01,
    Pediatra02,
    Ginecologista03,
    Dentista04
}
enum TipoSanguineo {
    A_Plus01,
    A_Minus02,
    B_Plus03,
    B_Minus04,
    AB_Plus05,
    AB_Minus06, 
    O_Plus07,
    O_Minus08
}
enum Tipo_De_Consulta {
    Acompanhamento_Pediatrico01,
    Atendimento_Pre-Natal02,
    Atendimento_Odontologico03,
    Consulta_Clinica_Geral04
}
enum Tipo_De_Vacina {
    Covid01,
    FebreAmarela02,
    Tetano03,
    Influenza04
}
enum Tipo_De_Vinculo {
    Estatuario01,
    CLT02,
    Temporario03
}

disjoint complete genset CargosNaUBS {
    general FuncionarioDaUBS
    specifics Enfermeiro, Medico
}
disjoint complete genset Paciente_E_Funcionario {
    general Pessoa
    specifics Paciente, FuncionarioDaUBS
}

@material relation Paciente [1..*] -- consultado_Por -- [1..*] Medico

relator Consulta_Medica {
    tipo_De_Consulta : Tipo_De_Consulta

    @mediation [1..*] -- [1] Paciente
    @mediation [1..*] -- [1] Medico
}

@material relation Enfermeiro [1..*] -- verifica -- [1..*] Vacina
@material relation Paciente [1..*] -- vacinado_Por -- [1..*] Enfermeiro
@material relation Paciente [1..*] -- imunizado_Com -- [1..*] Vacina

relator Vacinacao {
    @mediation [1..*] -- [1] Enfermeiro
    @mediation [1..*] -- [1] Paciente
    @mediation [1..*] -- [1..*] Vacina
}

@material relation Paciente [1..*] -- atendido_Em --  [1..*] Unidade_Basica_De_Saude

relator Servico_Basico_De_Saude {
    @mediation [1..*] -- [1..*] Unidade_Basica_De_Saude
    @mediation [1..*] -- [1..*] Paciente
}

@material relation FuncionarioDaUBS [1..*] -- trabalha_Em -- [1] Unidade_Basica_De_Saude

relator Vinculo_Empregaticio {
    tipo_De_Vinculo : Tipo_De_Vinculo
    
    @mediation [1..*] -- [1] Unidade_Basica_De_Saude
    @mediation [1..*] -- [1..*] FuncionarioDaUBS
}
```

O hífen em `Atendimento_Pre-Natal02` é proposital: o lexema não é aceito pela regex de `INSTANCE_NAME`, então este teste também exercita o tratamento de erro léxico (o caractere `-` é descartado e a análise continua).

As quatro phases não têm genset: o analisador cria um genset `disjoint` implícito (coerção). Os gensets de roles chegam com `disjoint`, que é removido.

`Saída`

```
$ python3 main.py testes/Hospital.tonto

=== COMPILANDO: testes/Hospital.tonto ===
ERRO: Linha 48: caractere inválido '-'. verifique se o símbolo pertence à linguagem e, se não, exclua-o.
Arquivos carregados: Hospital.tonto

======================================================================
RELATÓRIO DA ANÁLISE SEMÂNTICA (ODPs)
======================================================================

[1] Padrões completos identificados (12):
  ✔ Role Pattern -> 'FuncionarioDaUBS' (linha 19)  [completo após coerção]
      kind: Pessoa; genset: Paciente_E_Funcionario
  ✔ Role Pattern -> 'Enfermeiro' (linha 20)  [completo após coerção]
      kind: Pessoa; genset: CargosNaUBS
  ✔ Role Pattern -> 'Medico' (linha 21)  [completo após coerção]
      kind: Pessoa; genset: CargosNaUBS
  ✔ Role Pattern -> 'Paciente' (linha 24)  [completo após coerção]
      kind: Pessoa; genset: Paciente_E_Funcionario
  ✔ Phase Pattern -> 'Crianca' (linha 14)  [completo após coerção]
      kind: Pessoa; irmãs: Adolescente, Adulto, Idoso; genset: Pessoa_Phase_implicito
  ✔ Phase Pattern -> 'Adolescente' (linha 15)  [completo após coerção]
      kind: Pessoa; irmãs: Crianca, Adulto, Idoso; genset: Pessoa_Phase_implicito
  ✔ Phase Pattern -> 'Adulto' (linha 16)  [completo após coerção]
      kind: Pessoa; irmãs: Crianca, Adolescente, Idoso; genset: Pessoa_Phase_implicito
  ✔ Phase Pattern -> 'Idoso' (linha 17)  [completo após coerção]
      kind: Pessoa; irmãs: Crianca, Adolescente, Adulto; genset: Pessoa_Phase_implicito
  ✔ Relator Pattern -> 'Consulta_Medica' (linha 75)
      mediações: Paciente, Medico; material: sim
  ✔ Relator Pattern -> 'Vacinacao' (linha 86)
      mediações: Enfermeiro, Paciente, Vacina; material: sim
  ✔ Relator Pattern -> 'Servico_Basico_De_Saude' (linha 94)
      mediações: Unidade_Basica_De_Saude, Paciente; material: sim
  ✔ Relator Pattern -> 'Vinculo_Empregaticio' (linha 101)
      mediações: Unidade_Basica_De_Saude, FuncionarioDaUBS; material: sim

[2] Padrões identificados por sobrecarregamento (0):
  (nenhum)

[3] Padrões incompletos (0):
  (nenhum)

[4] Deduções (1):
  Dedução [Phase]: Crianca, Adolescente, Adulto, Idoso sem genset explícito sob 'Pessoa'.

[5] Erros semânticos e tratamento por coerção:
  Erro Semântico [Role Pattern] (linha 68): O genset 'Paciente_E_Funcionario' contém roles, mas 'disjoint' não se aplica a roles.
  Erro Semântico [Role Pattern] (linha 64): O genset 'CargosNaUBS' contém roles, mas 'disjoint' não se aplica a roles.
  Coerção [Role]: removido 'disjoint' do genset 'Paciente_E_Funcionario'.
  Coerção [Role]: removido 'disjoint' do genset 'CargosNaUBS'.
  Coerção [Phase]: criado genset 'disjoint' implícito 'Pessoa_Phase_implicito' (Pessoa -> Crianca, Adolescente, Adulto, Idoso).
======================================================================
```

### 7.2 Teste com import: `Vacinacao.tonto`

`Vacinacao.tonto` importa `Paciente` e `FuncionarioDaUBS`; ambos importam `Pessoa`. Os quatro arquivos ficam em `testes/`, e cada um declara um `package` com o mesmo nome do arquivo.

```
import Paciente
import FuncionarioDaUBS

package Vacinacao

kind Vacina {
    tipo_De_Vacina : Tipo_De_Vacina
}

enum Tipo_De_Vacina {
    Covid01,
    FebreAmarela02,
    Tetano03,
    Influenza04
}

@material relation Enfermeiro [1..*] -- verifica -- [1..*] Vacina
@material relation Paciente [1..*] -- vacinado_Por -- [1..*] Enfermeiro
@material relation Paciente [1..*] -- imunizado_Com -- [1..*] Vacina

relator Vacinacao {
    @mediation [1..*] -- [1] Enfermeiro
    @mediation [1..*] -- [1] Paciente
    @mediation [1..*] -- [1..*] Vacina
}
```

`Enfermeiro` é declarado em `FuncionarioDaUBS.tonto` e `Paciente` em `Paciente.tonto`, e por isso as referências a eles são resolvidas pelos imports.

`Saída`

```
~/Projetos/Analizador-Lexico-Tonto-Language$ python3 main.py testes/Vacinacao.tonto
WARNING: Token 'LPAREN' defined, but not used
WARNING: Token 'RPAREN' defined, but not used
WARNING: There are 2 unused tokens
Generating LALR tables

=== COMPILANDO: testes/Vacinacao.tonto ===
Arquivos carregados: Vacinacao.tonto, Paciente.tonto, FuncionarioDaUBS.tonto, Pessoa.tonto

======================================================================
RELATÓRIO DA ANÁLISE SEMÂNTICA (ODPs)
======================================================================

[1] Padrões completos identificados (1):
  ✔ Relator Pattern -> 'Vacinacao' (linha 29)
      mediações: Enfermeiro, Paciente, Vacina; material: sim

[2] Padrões identificados por sobrecarregamento (0):
  (nenhum)

[3] Padrões incompletos (0):
  (nenhum)

[4] Deduções (0):
  (nenhuma)

[5] Erros semânticos e tratamento por coerção:
  Nenhum erro semântico detectado.
======================================================================

 Árvore gráfica gerada com sucesso em: /home/adriam/Projetos/Analizador-Lexico-Tonto-Language/arvore_compilacao.png
adriam@adriam-IdeaPad-3-15ITL6:~/Projetos/Analizador-Lexico-Tonto-Language$ 
```

Apenas o `Relator Pattern` de `Vacinacao` é validado, pois é o único elemento do arquivo principal que define um padrão. As classes importadas servem de contexto.

### 7.3 Teste de sobrecarregamento: `Vacinacao.tonto` (com kind ao invés de relator)

import Paciente
import FuncionarioDaUBS

package Vacinacao


//=============================================
// DEFINICAO DA CLASSE VACINA

kind Vacina {
    tipo_De_Vacina : Tipo_De_Vacina
}

enum Tipo_De_Vacina {
    Covid01,
    FebreAmarela02,
    Tetano03,
    Influenza04
}
//=============================================

//=============================================
// RELACOES ENTRE PACIENTE, ENFERMEIRO E VACINA

@material relation Enfermeiro [1..*] -- verifica -- [1..*] Vacina
@material relation Paciente [1..*] -- vacinado_Por -- [1..*] Enfermeiro
@material relation Paciente [1..*] -- imunizado_Com -- [1..*] Vacina

kind Vacinacao {
    @mediation [1..*] -- [1] Enfermeiro
    @mediation [1..*] -- [1] Paciente
    @mediation [1..*] -- [1..*] Vacina
}
//=============================================

`saída`

~/Projetos/Analizador-Lexico-Tonto-Language$ python3 main.py testes/Vacinacao.tonto
WARNING: Token 'LPAREN' defined, but not used
WARNING: Token 'RPAREN' defined, but not used
WARNING: There are 2 unused tokens
Generating LALR tables

=== COMPILANDO: testes/Vacinacao.tonto ===
Arquivos carregados: Vacinacao.tonto, Paciente.tonto, FuncionarioDaUBS.tonto, Pessoa.tonto

======================================================================
RELATÓRIO DA ANÁLISE SEMÂNTICA (ODPs)
======================================================================

[1] Padrões completos identificados (0):
  (nenhum)

[2] Padrões identificados por sobrecarregamento (1):
  ✔ Relator Pattern -> 'Vacinacao' (linha 29)  [completo após coerção]
      mediações: Enfermeiro, Paciente, Vacina; material: sim; estereótipo inferido (era 'kind')

[3] Padrões incompletos (0):
  (nenhum)

[4] Deduções (1):
  Dedução [Relator]: 'Vacinacao' faz @mediation mas não é 'relator'; inferido estereótipo 'relator'.

[5] Erros semânticos e tratamento por coerção:
  Coerção [Relator]: estereótipo de 'Vacinacao' alterado de 'kind' para 'relator'.
======================================================================

 Árvore gráfica gerada com sucesso em: ...
 Analizador-Lexico-Tonto-Language/arvore_compilacao.png
