"""T4 — Análise das execuções contínuas (desempenho, envios e data.json).

    python validacao/t4_desempenho/analisar_t4.py

Entrada: validacao/dados/T4/*/ (processos.csv e sistema.csv do monitor;
envios.csv, http.csv e linhas_arduino.csv do M2 registrado).
Saída  : validacao/resumos/T4/

Medidas por execução:

* CPU (%)                 média, percentil 95 e máximo de cada programa (100% = um núcleo inteiro);
* memória RSS (MB)        média do 1º e do último minuto, máximo e inclinação da reta
                          ajustada (MB por hora) — o "crescimento" da memória;
* data.json               tamanho no início, quando o histórico atingiu LIMITE_HISTORICO
                          pontos, máximo e no fim; maior número de pontos observado;
* envios ao M3            quantidade por evento e taxa (envios por minuto) durante o ensaio;
                          respostas 2xx e tempo de resposta HTTP;
* latência linha → envio  da chegada da linha do Arduino que gerou a amostra até a resposta
                          2xx do Módulo 3 a essa amostra (mesmo processo, mesmo relógio).
"""

import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "validacao"))

from comum import metadados  # noqa: E402
from comum.registro import ler_csv  # noqa: E402
from comum.tabelas import (  # noqa: E402
    arredondar, gravar_csv, gravar_markdown, media, numero, percentil, tabela_markdown,
)

PASTA_ENTRADA = metadados.PASTA_DADOS / "T4"
PASTA_SAIDA = metadados.PASTA_RESUMOS / "T4"


DURACAO_MINIMA_TENDENCIA_S = 600   # tendência de memória só com 10 min ou mais de dados


def inclinacao_por_hora(pontos):
    """Coeficiente angular (unidade por hora) da reta de mínimos quadrados."""
    if len(pontos) < 3 or pontos[-1][0] - pontos[0][0] < DURACAO_MINIMA_TENDENCIA_S:
        return None
    xs = [x / 3600 for x, _ in pontos]
    ys = [y for _, y in pontos]
    if len(set(xs)) < 2:
        return None
    return statistics.linear_regression(xs, ys).slope


def analisar_processos(linhas, t0):
    por_programa = defaultdict(list)
    for l in linhas:
        por_programa[l["programa"]].append((float(l["t_mono_s"]) - t0, numero(l["cpu_pct"]),
                                            numero(l["rss_mb"])))
    resumo = []
    for programa, pontos in sorted(por_programa.items()):
        cpus = [c for _, c, _ in pontos]
        rss = [(t, r) for t, _, r in pontos]
        inicio = [r for t, r in rss if t <= rss[0][0] + 60]
        fim = [r for t, r in rss if t >= rss[-1][0] - 60]
        resumo.append({
            "programa": programa, "amostras": len(pontos),
            "cpu_media_pct": media(cpus), "cpu_p95_pct": percentil(cpus, 95), "cpu_max_pct": max(cpus),
            "rss_1o_min_mb": media(inicio), "rss_ultimo_min_mb": media(fim),
            "rss_max_mb": max(r for _, r in rss), "rss_inclinacao_mb_h": inclinacao_por_hora(rss),
        })
    return resumo


def analisar_execucao(pasta, limite):
    meta = metadados.ler(pasta)
    sistema = ler_csv(pasta / "sistema.csv")
    processos = ler_csv(pasta / "processos.csv")
    envios = ler_csv(pasta / "envios.csv")
    http = ler_csv(pasta / "http.csv")
    if not sistema:
        return None, [], []
    t0 = float(sistema[0]["t_mono_s"])
    duracao_min = (float(sistema[-1]["t_mono_s"]) - t0) / 60

    tamanhos = [(float(s["t_mono_s"]) - t0, numero(s["data_json_bytes"]), numero(s["historico_pontos"]))
                for s in sistema if s["data_json_bytes"]]
    no_limite = next(((t, b) for t, b, p in tamanhos if p is not None and p >= limite), None)

    # Envios e respostas
    contagem = Counter(e["event"] for e in envios)
    ok_por_envio = {}
    duracoes_http = []
    for h in http:
        if h["metodo"] != "POST":
            continue
        if h["duracao_ms"]:
            duracoes_http.append(float(h["duracao_ms"]))
        if (numero(h["status_http"]) or 0) // 100 == 2:
            ok_por_envio.setdefault((h["test_run_id"], h["sequence"]), float(h["t_fim_mono_s"]))
    latencias = []
    for e in envios:
        if e["event"] == "sample" and e["t_ultima_linha"]:
            t_ok = ok_por_envio.get((e["test_run_id"], e["sequence"]))
            if t_ok is not None:
                latencias.append((t_ok - float(e["t_ultima_linha"])) * 1000)
    samples = [float(e["t_mono_s"]) for e in envios if e["event"] == "sample"]
    janela_min = (max(samples) - min(samples)) / 60 if len(samples) > 1 else None

    condicoes = meta.get("condicoes", {})
    resumo = {
        "execucao": pasta.name, "maquina": condicoes.get("maquina"),
        "painel_aberto_em": condicoes.get("painel_aberto_em"),
        "duracao_min": duracao_min,
        "data_json_inicio_kb": tamanhos[0][1] / 1024 if tamanhos else None,
        "data_json_no_limite_kb": no_limite[1] / 1024 if no_limite else None,
        "min_ate_limite": no_limite[0] / 60 if no_limite else None,
        "data_json_max_kb": max(b for _, b, _ in tamanhos) / 1024 if tamanhos else None,
        "data_json_fim_kb": tamanhos[-1][1] / 1024 if tamanhos else None,
        "historico_max_pontos": max((p for _, _, p in tamanhos if p is not None), default=None),
        "limite_historico": limite,
        "envios_started": contagem["started"], "envios_sample": contagem["sample"],
        "envios_completed": contagem["completed"],
        "samples_por_min": contagem["sample"] / janela_min if janela_min else None,
        "posts_2xx": len(ok_por_envio), "posts_total": len(duracoes_http),
        "http_medio_ms": media(duracoes_http), "http_p95_ms": percentil(duracoes_http, 95),
        "latencia_media_ms": media(latencias), "latencia_mediana_ms": percentil(latencias, 50),
        "latencia_p95_ms": percentil(latencias, 95), "latencia_max_ms": max(latencias, default=None),
        "latencias_medidas": len(latencias),
    }

    progs = analisar_processos(processos, t0)
    for p in progs:
        p["execucao"] = pasta.name

    # Série por minuto (para gráficos no TCC)
    serie = defaultdict(lambda: defaultdict(list))
    for l in processos:
        minuto = int((float(l["t_mono_s"]) - t0) // 60)
        serie[minuto][f"cpu_{l['programa']}"].append(numero(l["cpu_pct"]))
        serie[minuto][f"rss_{l['programa']}"].append(numero(l["rss_mb"]))
    for s in sistema:
        minuto = int((float(s["t_mono_s"]) - t0) // 60)
        serie[minuto]["data_json_kb"].append((numero(s["data_json_bytes"]) or 0) / 1024)
        serie[minuto]["historico_pontos"].append(numero(s["historico_pontos"]))
        serie[minuto]["cpu_total"].append(numero(s["cpu_total_pct"]))
        serie[minuto]["temperatura_c"].append(numero(s["temperatura_c"]))
    for e in envios:
        if e["event"] == "sample":
            minuto = int((float(e["t_mono_s"]) - t0) // 60)
            serie[minuto]["samples"].append(1)
    linhas_serie = []
    for minuto in sorted(serie):
        linha = {"minuto": minuto}
        for chave, valores in serie[minuto].items():
            linha[chave] = len(valores) if chave == "samples" else arredondar(media(valores), 2)
        linhas_serie.append(linha)
    return resumo, progs, linhas_serie


def main():
    pastas = sorted(p.parent for p in PASTA_ENTRADA.glob("*/sistema.csv"))
    if not pastas:
        print(f"Nenhuma execução com sistema.csv em {PASTA_ENTRADA}")
        return 1
    resumos, todos_programas = [], []
    for pasta in pastas:
        monitor = json.loads((pasta / "monitor.json").read_text(encoding="utf-8"))
        resumo, programas, serie = analisar_execucao(pasta, monitor["limite_historico"])
        if resumo is None:
            continue
        resumos.append({k: arredondar(v, 2) for k, v in resumo.items()})
        todos_programas += [{k: arredondar(v, 2) for k, v in p.items()} for p in programas]
        colunas_serie = ["minuto"] + sorted({c for l in serie for c in l if c != "minuto"})
        gravar_csv(PASTA_SAIDA / f"t4_serie_por_minuto_{pasta.name}.csv", serie, colunas_serie)

    col_res = list(resumos[0].keys())
    col_prog = ["execucao", "programa", "amostras", "cpu_media_pct", "cpu_p95_pct", "cpu_max_pct",
                "rss_1o_min_mb", "rss_ultimo_min_mb", "rss_max_mb", "rss_inclinacao_mb_h"]
    gravar_csv(PASTA_SAIDA / "t4_resumo.csv", resumos, col_res)
    gravar_csv(PASTA_SAIDA / "t4_processos.csv", todos_programas, col_prog)

    titulos = {
        "execucao": "Execução", "maquina": "Máquina", "duracao_min": "Duração (min)",
        "programa": "Programa", "cpu_media_pct": "CPU média (%)", "cpu_p95_pct": "CPU p95 (%)",
        "cpu_max_pct": "CPU máx. (%)", "rss_1o_min_mb": "RAM 1º min (MB)",
        "rss_ultimo_min_mb": "RAM último min (MB)", "rss_max_mb": "RAM máx. (MB)",
        "rss_inclinacao_mb_h": "Tendência RAM (MB/h)", "data_json_inicio_kb": "data.json início (KB)",
        "data_json_no_limite_kb": "data.json no limite (KB)", "min_ate_limite": "Min. até o limite",
        "data_json_max_kb": "data.json máx. (KB)", "data_json_fim_kb": "data.json fim (KB)",
        "historico_max_pontos": "Pontos máx.", "samples_por_min": "Samples/min",
        "posts_2xx": "POST 2xx", "posts_total": "POST total", "http_medio_ms": "HTTP médio (ms)",
        "latencia_media_ms": "Latência média (ms)", "latencia_p95_ms": "Latência p95 (ms)",
        "latencia_max_ms": "Latência máx. (ms)",
    }
    gravar_markdown(PASTA_SAIDA / "RESUMO_T4.md", "T4 — Desempenho e operação contínua", [
        ("Programas", tabela_markdown(todos_programas, col_prog, titulos)),
        ("data.json", tabela_markdown(resumos, ["execucao", "maquina", "duracao_min", "data_json_inicio_kb",
                                                "min_ate_limite", "data_json_no_limite_kb",
                                                "data_json_max_kb", "data_json_fim_kb",
                                                "historico_max_pontos"], titulos)),
        ("Envios ao Módulo 3", tabela_markdown(resumos, ["execucao", "samples_por_min", "posts_2xx",
                                                         "posts_total", "http_medio_ms",
                                                         "latencia_media_ms", "latencia_p95_ms",
                                                         "latencia_max_ms"], titulos)),
        ("Arquivos", "- `t4_resumo.csv`, `t4_processos.csv`: todas as medidas.\n"
                     "- `t4_serie_por_minuto_<execução>.csv`: médias por minuto, para gráficos."),
        ("Definições", __doc__.split("Medidas por execução:")[1].strip()),
    ])
    print(tabela_markdown(todos_programas, col_prog, titulos))
    print(f"\nResumos em {PASTA_SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
