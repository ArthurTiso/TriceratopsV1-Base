"""Estatística simples e gravação das tabelas de resumo (CSV e Markdown).

Só usa a biblioteca padrão (módulo statistics). Os resumos ficam em
validacao/resumos/<TESTE>/ e são gerados de novo a cada análise; os dados
brutos nunca são alterados.
"""

import csv
import math
import statistics
from pathlib import Path


def media(valores):
    valores = [v for v in valores if v is not None]
    return statistics.mean(valores) if valores else None


def desvio(valores):
    """Desvio padrão amostral (n - 1). Vazio com menos de 2 valores."""
    valores = [v for v in valores if v is not None]
    return statistics.stdev(valores) if len(valores) >= 2 else None


def percentil(valores, p):
    """Percentil p (0 a 100) por interpolação linear, como o Excel (PERCENTIL.INC)."""
    valores = sorted(v for v in valores if v is not None)
    if not valores:
        return None
    posicao = (len(valores) - 1) * p / 100
    baixo, alto = math.floor(posicao), math.ceil(posicao)
    return valores[baixo] + (valores[alto] - valores[baixo]) * (posicao - baixo)


def numero(texto):
    """Converte o texto de uma célula em número (aceita vírgula decimal); vazio -> None."""
    if texto is None:
        return None
    texto = str(texto).strip().replace(",", ".")
    if texto == "":
        return None
    try:
        return float(texto)
    except ValueError:
        return None


def arredondar(valor, casas=3):
    if valor is None:
        return None
    if isinstance(valor, float):
        return round(valor, casas)
    return valor


def gravar_csv(caminho, linhas, colunas):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=colunas, extrasaction="ignore")
        escritor.writeheader()
        for linha in linhas:
            escritor.writerow({c: "" if linha.get(c) is None else linha.get(c) for c in colunas})


def _celula_md(valor, casas):
    if valor is None or valor == "":
        return "—"
    if isinstance(valor, bool):
        return "sim" if valor else "não"
    if isinstance(valor, float):
        return f"{valor:.{casas}f}".replace(".", ",")
    return str(valor).replace("|", "\\|").replace("\n", " ")


def tabela_markdown(linhas, colunas, titulos=None, casas=2) -> str:
    """Tabela Markdown com vírgula decimal (para colar no texto do TCC)."""
    titulos = titulos or {}
    cabecalho = "| " + " | ".join(titulos.get(c, c) for c in colunas) + " |"
    separador = "|" + "|".join("---" for _ in colunas) + "|"
    corpo = ["| " + " | ".join(_celula_md(l.get(c), casas) for c in colunas) + " |" for l in linhas]
    return "\n".join([cabecalho, separador, *corpo])


def gravar_markdown(caminho, titulo, secoes):
    """secoes: lista de (subtítulo, texto). Grava um arquivo .md simples."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    partes = [f"# {titulo}", ""]
    for subtitulo, texto in secoes:
        if subtitulo:
            partes += [f"## {subtitulo}", ""]
        partes += [texto, ""]
    caminho.write_text("\n".join(partes), encoding="utf-8")
