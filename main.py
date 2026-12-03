# main.py
import os
import sys
from analisador_sintatico import ambiente, erros_sintaticos
from carregador import carregar
from analisador_semantico import AnalisadorSemantico
from gerador_arvore import GeradorArvoreGrafica

# marca que o analisador semântico coloca no detalhe de um padrão inferido
# por sobrecarregamento (classe sem o estereótipo, com estereótipo deduzido)
MARCA_INFERIDO = "estereótipo inferido"


def linha_de(p):
    return f" (linha {p['linha']})" if p.get('linha') else ""


def inferido(p):
    return MARCA_INFERIDO in p['detalhes']


def imprimir_padrao_completo(p):
    marca = "  [completo após coerção]" if p['coagido'] else ""
    print(f"  ✔ {p['padrao']} -> '{p['elemento']}'{linha_de(p)}{marca}")
    print(f"      {p['detalhes']}")


def imprimir_relatorio(res):
    padroes = res['padroes']
    sobrecarga = [p for p in padroes if inferido(p)]
    completos = [p for p in padroes if p['completo'] and not inferido(p)]
    incompletos = [p for p in padroes if not p['completo'] and not inferido(p)]

    print("\n" + "=" * 70)
    print("RELATÓRIO DA ANÁLISE SEMÂNTICA (ODPs)")
    print("=" * 70)

    print(f"\n[1] Padrões completos identificados ({len(completos)}):")
    if not completos:
        print("  (nenhum)")
    for p in completos:
        imprimir_padrao_completo(p)

    print(f"\n[2] Padrões identificados por sobrecarregamento ({len(sobrecarga)}):")
    if not sobrecarga:
        print("  (nenhum)")
    for p in sobrecarga:
        if p['completo']:
            imprimir_padrao_completo(p)
        else:
            print(f"  ~ {p['padrao']} -> '{p['elemento']}'{linha_de(p)}  [incompleto]")
            print(f"      {p['detalhes']}")
            print(f"      Faltando: {', '.join(p['faltando'])}")

    print(f"\n[3] Padrões incompletos ({len(incompletos)}):")
    if not incompletos:
        print("  (nenhum)")
    for p in incompletos:
        print(f"  ~ {p['padrao']} -> '{p['elemento']}'{linha_de(p)}")
        print(f"      {p['detalhes']}")
        print(f"      Faltando: {', '.join(p['faltando'])}")

    print(f"\n[4] Deduções ({len(res['deducoes'])}):")
    if not res['deducoes']:
        print("  (nenhuma)")
    for d in res['deducoes']:
        print(f"  {d}")

    print("\n[5] Erros semânticos e tratamento por coerção:")
    if not (res['erros'] or res['coercoes'] or ambiente.erros):
        print("  Nenhum erro semântico detectado.")
    for e in ambiente.erros:
        print(f"  [Declaração] {e['mensagem']}\n       Sugestão: {e['sugestao']}")
    for e in res['erros']:
        print(f"  {e['tipo']} (linha {e['linha']}): {e['mensagem']}")
    for c in res['coercoes']:
        print(f"  {c}")
    print("=" * 70)


def analisar_arquivo(caminho_arquivo):
    if not os.path.exists(caminho_arquivo):
        print(f"ERRO: Arquivo '{caminho_arquivo}' não encontrado.")
        return

    print(f"\n=== COMPILANDO: {caminho_arquivo} ===")

    if not carregar(caminho_arquivo):
        for err in erros_sintaticos:
            coluna = f", coluna {err['coluna']}" if err['coluna'] else ""
            print(f"\n Erro sintático ({err.get('arquivo')}, linha {err['linha']}{coluna}): {err['mensagem']}")
            print(f"   Sugestão: {err['sugestao']}")
        return
    print(f"Arquivos carregados: {', '.join(ambiente.carregados)}")

    for imp in ambiente.nao_resolvidos:
        print(f"AVISO: {imp['arquivo']}, linha {imp['linha']}: import '{imp['nome']}' "
              f"não resolvido (arquivo '{imp['nome']}.tonto' não encontrado na pasta).")

    resultado = AnalisadorSemantico(ambiente).analisar()
    imprimir_relatorio(resultado)

    GeradorArvoreGrafica(caminho_arquivo, ambiente, resultado).gerar_imagem(
        caminho_saida="arvore_compilacao.png", abrir=True)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Uso: python main.py <caminho_para_arquivo.tonto>")
        sys.exit(1)
    analisar_arquivo(sys.argv[1])