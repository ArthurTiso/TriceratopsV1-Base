"""T1 — Análise: lê os CSVs brutos de todas as execuções e gera os resumos.

    python validacao/t1_rf/analisar_t1.py                 # só execuções reais
    python validacao/t1_rf/analisar_t1.py --com-simulacoes

Entrada : validacao/dados/T1/*/metadados.json e linhas.csv (não são alterados)
Saída   : validacao/resumos/T1/  (CSV e Markdown, refeitos a cada execução)

Definições (as mesmas escritas em RESUMO_T1.md):

* enviados               = TOTAL_QUADROS da execução (parâmetro do transmissor)
* aceitos                = linhas que passaram pelo filtro do SerialReceiver e
                           pelo ProtocolDecoder
* entregues              = números de sequência distintos, entre 1 e N, aceitos
* taxa de entrega (%)    = entregues / enviados × 100
* perdidos               = enviados − entregues
* lacuna                 = trecho contínuo de sequências que não chegaram
* duplicata              = quadro aceito cuja sequência já tinha chegado
* fora de ordem          = sequência nova menor que a maior já recebida
* divergente (CM/CA)     = quadro aceito cujo CM ou CA difere do valor esperado
                           para aquela sequência (gerador com a mesma semente)
* intervalo entre chegadas = diferença entre os instantes de chegada de dois
                           quadros aceitos sucessivos (sem duplicatas); a versão
                           "consecutivos" usa só pares com sequência n e n+1
"""

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

PASTA_T1 = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA_T1.parent))
sys.path.insert(0, str(PASTA_T1))

import gerador_t1  # noqa: E402
from comum import metadados  # noqa: E402
from comum.registro import ler_csv  # noqa: E402
from comum.tabelas import (  # noqa: E402
    arredondar, desvio, gravar_csv, gravar_markdown, media, numero, tabela_markdown,
)

PASTA_ENTRADA = metadados.PASTA_DADOS / "T1"
PASTA_SAIDA = metadados.PASTA_RESUMOS / "T1"

METRICAS = [
    "taxa_entrega_pct", "perdidos", "n_lacunas", "maior_lacuna", "duplicatas",
    "fora_de_ordem", "rejeitados_decoder", "descartadas_filtro", "seq_fora_da_faixa",
    "divergentes_cm_ca", "divergentes_outros_campos",
    "intervalo_medio_ms", "intervalo_dp_ms", "intervalo_max_ms",
    "intervalo_consec_medio_ms", "intervalo_consec_dp_ms",
]

TITULOS = {
    "execucao": "Execução", "cenario": "Cenário", "distancia_m": "Distância (m)",
    "repeticao": "Rep.", "antena_tx": "Antena TX", "antena_rx": "Antena RX",
    "n_repeticoes": "n", "enviados": "Enviados", "linhas": "Linhas",
    "aceitos": "Aceitos", "entregues": "Entregues", "taxa_entrega_pct": "Entrega (%)",
    "perdidos": "Perdidos", "n_lacunas": "Lacunas", "maior_lacuna": "Maior lacuna",
    "duplicatas": "Duplicatas", "fora_de_ordem": "Fora de ordem",
    "rejeitados_decoder": "Rejeitados (decoder)", "descartadas_filtro": "Descartadas (filtro)",
    "seq_fora_da_faixa": "Seq. fora da faixa", "divergentes_cm_ca": "CM/CA divergentes",
    "divergentes_outros_campos": "Outros campos divergentes",
    "intervalo_medio_ms": "Intervalo médio (ms)", "intervalo_dp_ms": "Intervalo DP (ms)",
    "intervalo_max_ms": "Intervalo máx. (ms)", "intervalo_consec_medio_ms": "Interv. consec. médio (ms)",
    "intervalo_consec_dp_ms": "Interv. consec. DP (ms)",
}

LINHAS_DE_INICIALIZACAO = ("Receptor SPINO pronto", "ERRO: radio RH_ASK nao inicializou")


def categoria_motivo(motivo: str) -> str:
    """Agrupa as mensagens do ProtocolDecoder por tipo (sem os números variáveis)."""
    if motivo.startswith("Checksum inválido"):
        return "Checksum inválido"
    if "flag" in motivo:
        return "Pacote inválido: flag fora do protocolo"
    return motivo


def lacunas(faltando):
    """[3, 4, 5, 9] -> [(3, 5), (9, 9)]"""
    trechos = []
    for seq in sorted(faltando):
        if trechos and seq == trechos[-1][1] + 1:
            trechos[-1][1] = seq
        else:
            trechos.append([seq, seq])
    return [tuple(t) for t in trechos]


def analisar_execucao(pasta: Path, meta: dict):
    p = meta["parametros"]
    total = int(p["total_quadros"])
    esperados = gerador_t1.quadros_esperados(int(p["semente"]), total, int(p["bat_fixo"]), int(p["def_fixo"]))
    linhas = ler_csv(pasta / "linhas.csv")
    nome = pasta.name

    descartadas = [l for l in linhas if l["filtro_serial"] == "descartada"]
    inicializacao = [l for l in descartadas if l["linha_bruta"].strip() in LINHAS_DE_INICIALIZACAO]
    rejeitados = [l for l in linhas if l["decoder"] == "rejeitado"]
    aceitos = [l for l in linhas if l["decoder"] == "aceito"]

    vistos, chegadas, divergencias = set(), [], []
    duplicatas = fora_de_ordem = fora_da_faixa = div_cm_ca = div_outros = 0
    corretos = set()
    maior = 0
    for l in aceitos:
        seq = int(l["dec_tempo"])
        if not 1 <= seq <= total:
            fora_da_faixa += 1
            continue
        if seq in vistos:
            duplicatas += 1
        else:
            if seq < maior:
                fora_de_ordem += 1
            vistos.add(seq)
            chegadas.append((float(l["t_mono_s"]), seq))
        maior = max(maior, seq)

        e = esperados[seq]
        recebido = {
            "cm": round(float(l["dec_peso_max"]) * 10), "ca": round(float(l["dec_peso_atual"]) * 10),
            "bat": int(l["dec_bateria"]), "def": int(l["dec_angulo"]), "flag": int(l["dec_flag"]),
        }
        diferentes = [c for c in recebido if recebido[c] != e[c]]
        for campo in diferentes:
            divergencias.append({"execucao": nome, "seq": seq, "campo": campo,
                                 "esperado": e[campo], "recebido": recebido[campo], "quadro": l["quadro"]})
        if {"cm", "ca"} & set(diferentes):
            div_cm_ca += 1
        if {"bat", "def", "flag"} & set(diferentes):
            div_outros += 1
        if not diferentes and l["quadro"] == e["quadro"]:
            corretos.add(seq)

    faltando = set(range(1, total + 1)) - vistos
    trechos = lacunas(faltando)

    intervalos = [(b[0] - a[0]) * 1000 for a, b in zip(chegadas, chegadas[1:])]
    consecutivos = [(b[0] - a[0]) * 1000 for a, b in zip(chegadas, chegadas[1:]) if b[1] == a[1] + 1]

    c = meta["condicoes"]
    resumo = {
        "execucao": nome,
        "cenario": c.get("cenario"),
        "distancia_m": numero(c.get("distancia_m")),
        "repeticao": c.get("repeticao"),
        "antena_tx": c.get("antena_tx"),
        "antena_rx": c.get("antena_rx"),
        "enviados": total,
        "linhas": len(linhas),
        "aceitos": len(aceitos),
        "entregues": len(vistos),
        "entregues_corretos": len(corretos),
        "taxa_entrega_pct": 100 * len(vistos) / total,
        "taxa_entrega_corretos_pct": 100 * len(corretos) / total,
        "perdidos": len(faltando),
        "n_lacunas": len(trechos),
        "maior_lacuna": max((b - a + 1 for a, b in trechos), default=0),
        "primeira_seq": min(vistos) if vistos else None,
        "ultima_seq": max(vistos) if vistos else None,
        "duplicatas": duplicatas,
        "fora_de_ordem": fora_de_ordem,
        "rejeitados_decoder": len(rejeitados),
        "descartadas_filtro": len(descartadas) - len(inicializacao),
        "linhas_inicializacao": len(inicializacao),
        "seq_fora_da_faixa": fora_da_faixa,
        "divergentes_cm_ca": div_cm_ca,
        "divergentes_outros_campos": div_outros,
        "intervalo_medio_ms": media(intervalos),
        "intervalo_dp_ms": desvio(intervalos),
        "intervalo_min_ms": min(intervalos, default=None),
        "intervalo_max_ms": max(intervalos, default=None),
        "intervalo_consec_medio_ms": media(consecutivos),
        "intervalo_consec_dp_ms": desvio(consecutivos),
        "intervalo_consec_max_ms": max(consecutivos, default=None),
        "motivo_fim": meta.get("motivo_fim"),
    }
    motivos = Counter(categoria_motivo(l["motivo_rejeicao"]) for l in rejeitados)
    lista_lacunas = [{"execucao": nome, "cenario": c.get("cenario"), "inicio_seq": a, "fim_seq": b,
                      "tamanho": b - a + 1} for a, b in trechos]
    outras_descartadas = [{"execucao": nome, "linha_bruta": l["linha_bruta"]}
                          for l in descartadas if l not in inicializacao]
    return resumo, motivos, divergencias, lista_lacunas, outras_descartadas


def por_cenario(execucoes):
    grupos = defaultdict(list)
    for r in execucoes:
        grupos[r["cenario"]].append(r)
    linhas = []
    for cenario, reps in grupos.items():
        linha = {
            "cenario": cenario,
            "distancia_m": " / ".join(sorted({_fmt(r["distancia_m"]) for r in reps})),
            "antena_tx": " / ".join(sorted({str(r["antena_tx"]) for r in reps})),
            "antena_rx": " / ".join(sorted({str(r["antena_rx"]) for r in reps})),
            "n_repeticoes": len(reps),
            "enviados_total": sum(r["enviados"] for r in reps),
        }
        for m in METRICAS:
            valores = [r[m] for r in reps]
            linha[f"{m}_media"] = arredondar(media(valores))
            linha[f"{m}_dp"] = arredondar(desvio(valores))
        linhas.append(linha)
    linhas.sort(key=lambda l: (numero(l["distancia_m"].split(" / ")[0]) or 0, l["cenario"]))
    return linhas


def _fmt(valor):
    return "" if valor is None else f"{valor:g}"


def main():
    p = argparse.ArgumentParser(description="T1 — análise dos dados brutos")
    p.add_argument("--com-simulacoes", action="store_true", help="inclui as execuções simuladas")
    args = p.parse_args()

    execucoes, divergencias, todas_lacunas, descartadas = [], [], [], []
    motivos_por_cenario = defaultdict(Counter)
    for arquivo in sorted(PASTA_ENTRADA.glob("*/metadados.json")):
        pasta = arquivo.parent
        meta = metadados.ler(pasta)
        if meta.get("simulacao") and not args.com_simulacoes:
            continue
        if not (pasta / "linhas.csv").exists():
            print(f"(sem linhas.csv, ignorada) {pasta.name}")
            continue
        resumo, motivos, div, lac, desc = analisar_execucao(pasta, meta)
        execucoes.append(resumo)
        motivos_por_cenario[resumo["cenario"]].update(motivos)
        divergencias += div
        todas_lacunas += lac
        descartadas += desc

    if not execucoes:
        print(f"Nenhuma execução encontrada em {PASTA_ENTRADA}")
        return 1

    execucoes.sort(key=lambda r: (r["distancia_m"] or 0, r["cenario"] or "", r["execucao"]))
    for r in execucoes:
        for chave, valor in r.items():
            r[chave] = arredondar(valor)
    cenarios = por_cenario(execucoes)

    col_exec = ["execucao", "cenario", "distancia_m", "repeticao", "antena_tx", "antena_rx",
                "enviados", "linhas", "aceitos", "entregues", "entregues_corretos",
                "taxa_entrega_pct", "taxa_entrega_corretos_pct", "perdidos", "n_lacunas",
                "maior_lacuna", "primeira_seq", "ultima_seq", "duplicatas", "fora_de_ordem",
                "rejeitados_decoder", "descartadas_filtro", "linhas_inicializacao",
                "seq_fora_da_faixa", "divergentes_cm_ca", "divergentes_outros_campos",
                "intervalo_medio_ms", "intervalo_dp_ms", "intervalo_min_ms", "intervalo_max_ms",
                "intervalo_consec_medio_ms", "intervalo_consec_dp_ms", "intervalo_consec_max_ms",
                "motivo_fim"]
    gravar_csv(PASTA_SAIDA / "t1_por_execucao.csv", execucoes, col_exec)

    col_cen = ["cenario", "distancia_m", "antena_tx", "antena_rx", "n_repeticoes", "enviados_total"]
    for m in METRICAS:
        col_cen += [f"{m}_media", f"{m}_dp"]
    gravar_csv(PASTA_SAIDA / "t1_por_cenario.csv", cenarios, col_cen)

    motivos = [{"cenario": c, "motivo": m, "quantidade": n}
               for c, cont in motivos_por_cenario.items() for m, n in sorted(cont.items())]
    gravar_csv(PASTA_SAIDA / "t1_rejeicoes_por_motivo.csv", motivos, ["cenario", "motivo", "quantidade"])
    gravar_csv(PASTA_SAIDA / "t1_lacunas.csv", todas_lacunas,
               ["execucao", "cenario", "inicio_seq", "fim_seq", "tamanho"])
    gravar_csv(PASTA_SAIDA / "t1_divergencias.csv", divergencias,
               ["execucao", "seq", "campo", "esperado", "recebido", "quadro"])
    gravar_csv(PASTA_SAIDA / "t1_linhas_descartadas.csv", descartadas, ["execucao", "linha_bruta"])

    # ---- Markdown ----
    tab_cen = []
    for l in cenarios:
        linha = {k: l[k] for k in ("cenario", "distancia_m", "antena_tx", "n_repeticoes")}
        linha["distancia_m"] = linha["distancia_m"].replace(".", ",")
        for m in METRICAS:
            mu, dp = l[f"{m}_media"], l[f"{m}_dp"]
            linha[m] = "—" if mu is None else (
                f"{mu:.2f}".replace(".", ",") + ("" if dp is None else " ± " + f"{dp:.2f}".replace(".", ",")))
        tab_cen.append(linha)
    col_md_cen = ["cenario", "distancia_m", "antena_tx", "n_repeticoes", "taxa_entrega_pct", "perdidos",
                  "n_lacunas", "maior_lacuna", "duplicatas", "fora_de_ordem", "rejeitados_decoder",
                  "divergentes_cm_ca", "intervalo_medio_ms", "intervalo_dp_ms", "intervalo_max_ms"]
    col_md_exec = ["execucao", "cenario", "distancia_m", "repeticao", "entregues", "taxa_entrega_pct",
                   "perdidos", "n_lacunas", "maior_lacuna", "duplicatas", "fora_de_ordem",
                   "rejeitados_decoder", "divergentes_cm_ca", "intervalo_medio_ms", "intervalo_max_ms"]
    texto_motivos = tabela_markdown(motivos, ["cenario", "motivo", "quantidade"],
                                    {"cenario": "Cenário", "motivo": "Motivo", "quantidade": "Quantidade"}) \
        if motivos else "Nenhum quadro rejeitado pelo ProtocolDecoder."
    gravar_markdown(PASTA_SAIDA / "RESUMO_T1.md", "T1 — Enlace RF com o quadro do protocolo", [
        ("Por cenário (média ± desvio padrão entre repetições)",
         tabela_markdown(tab_cen, col_md_cen, TITULOS)),
        ("Por execução", tabela_markdown(execucoes, col_md_exec, TITULOS)),
        ("Rejeições do ProtocolDecoder por motivo", texto_motivos),
        ("Outros arquivos",
         "- `t1_por_execucao.csv` e `t1_por_cenario.csv`: todas as métricas, com ponto decimal.\n"
         "- `t1_lacunas.csv`: cada trecho de sequências perdidas.\n"
         "- `t1_divergencias.csv`: quadros aceitos com campo diferente do esperado.\n"
         "- `t1_linhas_descartadas.csv`: linhas ignoradas pelo filtro do SerialReceiver "
         "(exceto a mensagem de inicialização do receptor)."),
        ("Definições", __doc__.split("Definições (as mesmas escritas em RESUMO_T1.md):")[1].strip()),
    ])

    print(tabela_markdown(tab_cen, ["cenario", "distancia_m", "n_repeticoes", "taxa_entrega_pct",
                                    "perdidos", "rejeitados_decoder", "divergentes_cm_ca",
                                    "intervalo_medio_ms"], TITULOS))
    print(f"\n{len(execucoes)} execuções analisadas. Resumos em {PASTA_SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
