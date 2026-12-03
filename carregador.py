# carregador.py
import os
from analisador_sintatico import ambiente, erros_sintaticos, analisar


def _achar_arquivo(pasta, nome):
    alvo = f"{nome}.tonto".lower()
    for f in os.listdir(pasta):
        if f.lower() == alvo:
            return os.path.join(pasta, f)
    return None


def carregar(caminho_principal):
    ambiente.resetar()
    erros_sintaticos.clear()

    caminho_principal = os.path.abspath(caminho_principal)
    pasta = os.path.dirname(caminho_principal)
    ambiente.arquivo_principal = os.path.basename(caminho_principal)

    fila = [caminho_principal]
    ja_lidos = set()

    while fila:
        caminho = fila.pop(0)
        if caminho in ja_lidos:
            continue
        ja_lidos.add(caminho)

        nome_arq = os.path.basename(caminho)
        ambiente.atual = ambiente.raiz
        ambiente.carregados.append(nome_arq)

        with open(caminho, encoding='utf-8') as f:
            ok = analisar(f.read(), nome_arquivo=nome_arq, resetar=False)
        if not ok:
            return False

        for imp in [i for i in ambiente.importados if i['arquivo'] == nome_arq]:
            achado = _achar_arquivo(pasta, imp['nome'])
            if achado is None:
                if imp not in ambiente.nao_resolvidos:
                    ambiente.nao_resolvidos.append(imp)
            elif achado not in ja_lidos:
                fila.append(achado)

    ambiente.arquivo_atual = ambiente.arquivo_principal
    ambiente.verificar_usos()
    return True