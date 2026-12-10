"""T3 — Resumo da cobertura por pacote (lê o cobertura.json mais recente).

    python validacao/t3_cobertura/analisar_t3.py

Para cada pacote (receiver, protocol, core, sender, app, dashboard), soma os
números do coverage.py de todos os seus arquivos:

* cobertura de linhas (%)   = linhas executadas / linhas executáveis × 100
* cobertura de desvios (%)  = desvios (if/else, laços) percorridos / desvios possíveis × 100
* cobertura combinada (%)   = (linhas executadas + desvios percorridos) /
                              (linhas executáveis + desvios possíveis) × 100
                              (é o número "Cover" do relatório do coverage)

Saída: validacao/resumos/T3/ (t3_por_pacote, t3_por_arquivo, t3_testes_por_modulo, RESUMO_T3.md)
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "validacao"))

from comum import metadados  # noqa: E402
from comum.registro import ler_csv  # noqa: E402
from comum.tabelas import gravar_csv, gravar_markdown, tabela_markdown  # noqa: E402

PACOTES = ("receiver", "protocol", "core", "sender", "app", "dashboard")
PASTA_SAIDA = metadados.PASTA_RESUMOS / "T3"

TITULOS = {
    "pacote": "Pacote", "arquivo": "Arquivo", "arquivos": "Arquivos",
    "linhas_executaveis": "Linhas executáveis", "linhas_executadas": "Linhas executadas",
    "cobertura_linhas_pct": "Linhas (%)", "desvios_possiveis": "Desvios possíveis",
    "desvios_percorridos": "Desvios percorridos", "cobertura_desvios_pct": "Desvios (%)",
    "cobertura_combinada_pct": "Combinada (%)", "modulo": "Módulo de teste", "testes": "Testes",
    "ok": "OK", "outros": "Falha/erro/pulado",
}


def pct(parte, total):
    return None if not total else 100 * parte / total


def numeros(resumo):
    return {
        "linhas_executaveis": resumo["num_statements"],
        "linhas_executadas": resumo["covered_lines"],
        "desvios_possiveis": resumo.get("num_branches", 0),
        "desvios_percorridos": resumo.get("covered_branches", 0),
    }


def completar(linha):
    linha["cobertura_linhas_pct"] = pct(linha["linhas_executadas"], linha["linhas_executaveis"])
    linha["cobertura_desvios_pct"] = pct(linha["desvios_percorridos"], linha["desvios_possiveis"])
    linha["cobertura_combinada_pct"] = pct(linha["linhas_executadas"] + linha["desvios_percorridos"],
                                           linha["linhas_executaveis"] + linha["desvios_possiveis"])
    for chave in ("cobertura_linhas_pct", "cobertura_desvios_pct", "cobertura_combinada_pct"):
        if linha[chave] is not None:
            linha[chave] = round(linha[chave], 1)
    return linha


def main():
    execucoes = sorted((metadados.PASTA_DADOS / "T3").glob("*/cobertura.json"))
    if not execucoes:
        print("Nenhum cobertura.json encontrado. Rode antes: python validacao/t3_cobertura/rodar_cobertura.py")
        return 1
    pasta = execucoes[-1].parent
    meta = metadados.ler(pasta)
    relatorio = json.loads((pasta / "cobertura.json").read_text(encoding="utf-8"))

    por_arquivo, soma = [], defaultdict(Counter)
    for caminho, dados in sorted(relatorio["files"].items()):
        arquivo = caminho.replace("\\", "/")
        pacote = arquivo.split("/")[0]
        linha = {"pacote": pacote, "arquivo": arquivo, **numeros(dados["summary"])}
        por_arquivo.append(completar(linha))
        soma[pacote].update(numeros(dados["summary"]))
        soma[pacote]["arquivos"] += 1

    por_pacote = [completar({"pacote": p, **soma[p]}) for p in PACOTES if p in soma]
    total = Counter()
    for p in PACOTES:
        total.update(soma.get(p, Counter()))
    por_pacote.append(completar({"pacote": "TOTAL", **total}))

    testes = ler_csv(pasta / "testes.csv") if (pasta / "testes.csv").exists() else []
    por_modulo = defaultdict(Counter)
    for t in testes:
        modulo = t["modulo_classe"].split(".")[0]
        por_modulo[modulo]["testes"] += 1
        por_modulo[modulo]["ok" if t["resultado"] == "ok" else "outros"] += 1
    linhas_modulo = [{"modulo": m, "testes": c["testes"], "ok": c["ok"], "outros": c["outros"]}
                     for m, c in sorted(por_modulo.items())]

    col_pac = ["pacote", "arquivos", "linhas_executaveis", "linhas_executadas", "cobertura_linhas_pct",
               "desvios_possiveis", "desvios_percorridos", "cobertura_desvios_pct", "cobertura_combinada_pct"]
    col_arq = ["pacote", "arquivo", "linhas_executaveis", "linhas_executadas", "cobertura_linhas_pct",
               "desvios_possiveis", "desvios_percorridos", "cobertura_desvios_pct", "cobertura_combinada_pct"]
    gravar_csv(PASTA_SAIDA / "t3_por_pacote.csv", por_pacote, col_pac)
    gravar_csv(PASTA_SAIDA / "t3_por_arquivo.csv", por_arquivo, col_arq)
    gravar_csv(PASTA_SAIDA / "t3_testes_por_modulo.csv", linhas_modulo, ["modulo", "testes", "ok", "outros"])

    cabecalho = (f"Execução: `{pasta.name}` | testes executados: {meta.get('testes_executados')} | "
                 f"resultado do unittest: {meta.get('resultado_unittest')} | "
                 f"coverage {meta.get('versoes', {}).get('coverage')} | "
                 f"Python {meta.get('sistema', {}).get('python')} | "
                 f"commit {str(meta.get('versao_codigo', {}).get('commit', '?'))[:7]}")
    gravar_markdown(PASTA_SAIDA / "RESUMO_T3.md", "T3 — Cobertura dos testes automatizados", [
        (None, cabecalho),
        ("Por pacote", tabela_markdown(por_pacote, col_pac, TITULOS, casas=1)),
        ("Por arquivo", tabela_markdown(por_arquivo, col_arq, TITULOS, casas=1)),
        ("Testes por módulo", tabela_markdown(linhas_modulo, ["modulo", "testes", "ok", "outros"], TITULOS)),
        ("Definições", __doc__.split("seus arquivos:")[1].split("Saída:")[0].strip()),
    ])
    print(cabecalho + "\n")
    print(tabela_markdown(por_pacote, col_pac, TITULOS, casas=1))
    print(f"\nResumos em {PASTA_SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
