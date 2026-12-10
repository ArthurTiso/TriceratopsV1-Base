"""T2-RF — Análise: o que o M1 emulado transmitiu × o que o M2 e o M3 registraram.

    python validacao/t2_rf/analisar_t2_rf.py

Entrada (não é alterada):
    validacao/dados/T2RF/*/       execuções do M2 (commit 50b1ae6) registrado
    validacao/dados/M3_mock_rf/*/ registros do mock do M3 da mesma época
Saída: validacao/resumos/T2RF/

Os quadros esperados de cada perfil vêm de perfis_m1.py (mesma lógica inteira
do m1_emulado_rf.ino). Cada ensaio que o M2 abriu (evento "started") é
associado ao perfil da maioria dos seus quadros que só existem naquele perfil.

Medidas por perfil:

* transmitidos / recebidos   quadros que o Uno enviou / que o M2 aceitou;
* cm_esperado_kg             CM do quadro de colapso (carga máxima do M1 emulado);
* pico_perfil_kg             maior carga instantânea do perfil (antes da média de 2 s do M1);
* m2_max_no_colapso_kg       carga máxima do M2 no quadro em que decidiu enviar "completed";
* maior_enviada_kg           maior load_grams enviado pelo M2 naquele ensaio;
* m3_registrada_kg           carga de ruptura registrada pelo mock (maior load_grams da equipe);
* atraso_deteccao_s          do 1º quadro de colapso recebido até o M2 decidir o "completed";
* latencia_completed_ms      da decisão do "completed" até a resposta 2xx do mock;
* dif_*_kg                   diferença em relação ao cm_esperado_kg.
"""

import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

PASTA_T2RF = Path(__file__).resolve().parent
sys.path.insert(0, str(PASTA_T2RF.parent))
sys.path.insert(0, str(PASTA_T2RF))

import perfis_m1  # noqa: E402
from comum import metadados  # noqa: E402
from comum.registro import ler_csv  # noqa: E402
from comum.tabelas import arredondar, gravar_csv, gravar_markdown, numero, tabela_markdown  # noqa: E402

PASTA_ENTRADA = metadados.PASTA_DADOS / "T2RF"
PASTA_MOCK = metadados.PASTA_DADOS / "M3_mock_rf"
PASTA_SAIDA = metadados.PASTA_RESUMOS / "T2RF"

COL_PERFIL = [
    "execucao", "cenario", "distancia_m", "perfil", "nome", "transmitidos", "recebidos", "entrega_pct",
    "ensaios_m2", "colapso_recebido", "completed_enviado", "pico_perfil_kg", "cm_esperado_kg",
    "m2_max_no_colapso_kg", "m2_max_final_kg", "maior_enviada_kg", "completed_load_kg", "m3_registrada_kg",
    "dif_m2_kg", "dif_enviada_kg", "dif_m3_kg", "atraso_deteccao_s", "latencia_completed_ms",
    "envios_started", "envios_sample", "envios_completed", "envios_2xx",
]
TITULOS = {
    "execucao": "Execução", "cenario": "Cenário", "perfil": "Perfil", "nome": "Nome",
    "transmitidos": "Transmitidos", "recebidos": "Recebidos", "entrega_pct": "Entrega (%)",
    "ensaios_m2": "Ensaios no M2", "completed_enviado": "Completed", "pico_perfil_kg": "Pico do perfil (kg)",
    "cm_esperado_kg": "CM do M1 (kg)", "m2_max_no_colapso_kg": "M2 no colapso (kg)",
    "maior_enviada_kg": "Maior enviada (kg)", "m3_registrada_kg": "M3 registrou (kg)",
    "atraso_deteccao_s": "Atraso detecção (s)", "latencia_completed_ms": "Completed → 2xx (ms)",
    "distancia_m": "Distância (m)",
}


def eh_sim(texto):
    return str(texto).strip().lower() in ("sim", "s", "true", "1", "yes")


def segmentar(quadros):
    """Divide os quadros nos ensaios abertos pelo M2 (cada 'started' abre um)."""
    segmentos = []
    for q in quadros:
        if "started" in q["envios"].split() or not segmentos:
            segmentos.append({"quadros": [], "aberto_por_started": "started" in q["envios"].split()})
        segmentos[-1]["quadros"].append(q)
    return segmentos


def parear_http(envios, posts):
    """O ApiSender envia em ordem (fila única): associa a cada envio as tentativas HTTP dele."""
    j = 0
    for e in envios:
        e["tentativas"] = []
        while j < len(posts) and all(posts[j][c] == e[c] for c in ("event", "elapsed_ms", "load_grams")):
            e["tentativas"].append(posts[j])
            j += 1
            if (numero(posts[j - 1]["status_http"]) or 0) // 100 == 2:
                break
        ok = [t for t in e["tentativas"] if (numero(t["status_http"]) or 0) // 100 == 2]
        e["ok"] = ok[0] if ok else None


def rupturas_do_mock():
    lista = []
    for arquivo in PASTA_MOCK.glob("*/m3_rupturas.csv"):
        for r in ler_csv(arquivo):
            lista.append((datetime.fromisoformat(r["data_hora"]), r["equipe"], numero(r["carga_registrada_g"])))
    return sorted(lista)


def analisar_execucao(pasta, meta, rupturas_mock):
    c = meta["condicoes"]
    esperados = perfis_m1.ensaios_esperados(corrigido=eh_sim(c.get("firmware_corrigido")))
    indice = defaultdict(set)
    for e in esperados:
        for _, _, q in e["quadros"]:
            indice[q].add(e["perfil"])

    quadros = ler_csv(pasta / "quadros.csv")
    linhas = ler_csv(pasta / "linhas_serial.csv")
    envios = ler_csv(pasta / "envios.csv")
    posts = [h for h in ler_csv(pasta / "http.csv") if h["metodo"] == "POST"]
    parear_http(envios, posts)

    aceitos = [q for q in quadros if q["decoder"] == "aceito"]
    segmentos = segmentar(quadros)
    for s in segmentos:
        votos = Counter(next(iter(indice[q["quadro"]])) for q in s["quadros"]
                        if q["decoder"] == "aceito" and len(indice.get(q["quadro"], ())) == 1)
        s["perfil"] = votos.most_common(1)[0][0] if votos else None
        primeira = int(s["quadros"][0]["ordem"])
        s["inicio_ordem"] = primeira
    for i, s in enumerate(segmentos):
        fim = segmentos[i + 1]["inicio_ordem"] if i + 1 < len(segmentos) else 10 ** 12
        s["envios"] = [e for e in envios if s["inicio_ordem"] <= int(e["ordem"]) < fim]

    linhas_saida = []
    for e in esperados:
        segs = [s for s in segmentos if s["perfil"] == e["perfil"]]
        recebidos = [q for s in segs for q in s["quadros"] if q["decoder"] == "aceito"]
        envs = [x for s in segs for x in s["envios"]]
        cm = perfis_m1.campo(e["cm_final_g"]) / 10
        linha = {
            "execucao": pasta.name, "cenario": c.get("cenario"), "distancia_m": numero(c.get("distancia_m")),
            "perfil": e["perfil"], "nome": e["nome"], "transmitidos": len(e["quadros"]),
            "recebidos": len(recebidos), "entrega_pct": 100 * len(recebidos) / len(e["quadros"]),
            "ensaios_m2": len(segs),
            "colapso_recebido": sum(1 for q in recebidos if q["quadro"] == e["quadro_final"]),
            "pico_perfil_kg": e["pico_perfil_g"] / 1000, "cm_esperado_kg": cm,
            "m2_max_final_kg": numero(recebidos[-1]["peso_max_depois"]) if recebidos else None,
        }
        completed = next((q for q in recebidos if "completed" in q["envios"].split()), None)
        linha["completed_enviado"] = completed is not None
        if completed is not None:
            linha["m2_max_no_colapso_kg"] = numero(completed["peso_max_depois"])
            primeiro_colapso = next((q for q in recebidos if q["quadro"] == e["quadro_final"]), None)
            if primeiro_colapso is not None:
                linha["atraso_deteccao_s"] = float(completed["t_mono_s"]) - float(primeiro_colapso["t_mono_s"])
        cargas = [numero(x["load_grams"]) for x in envs if x["load_grams"]]
        if cargas:
            linha["maior_enviada_kg"] = max(cargas) / 1000
        env_completed = next((x for x in envs if x["event"] == "completed"), None)
        if env_completed is not None:
            linha["completed_load_kg"] = numero(env_completed["load_grams"]) / 1000
            if env_completed["ok"] is not None:
                linha["latencia_completed_ms"] = (float(env_completed["ok"]["t_fim_mono_s"])
                                                  - float(completed["t_mono_s"])) * 1000 if completed else None
                hora = datetime.fromisoformat(env_completed["ok"]["data_hora"])
                candidatos = [r for r in rupturas_mock if r[1] == env_completed["team_code"]
                              and abs((r[0] - hora).total_seconds()) <= 5]
                if candidatos:
                    linha["m3_registrada_kg"] = min(candidatos, key=lambda r: abs((r[0] - hora).total_seconds()))[2] / 1000
        contagem = Counter(x["event"] for x in envs)
        linha.update(envios_started=contagem["started"], envios_sample=contagem["sample"],
                     envios_completed=contagem["completed"], envios_2xx=sum(1 for x in envs if x["ok"]))
        for campo, chave in (("dif_m2_kg", "m2_max_no_colapso_kg"), ("dif_enviada_kg", "maior_enviada_kg"),
                             ("dif_m3_kg", "m3_registrada_kg")):
            if linha.get(chave) is not None:
                linha[campo] = linha[chave] - cm
        linhas_saida.append(linha)

    transmitidos = sum(len(e["quadros"]) for e in esperados)
    resumo = {
        "execucao": pasta.name, "cenario": c.get("cenario"), "distancia_m": numero(c.get("distancia_m")),
        "firmware_corrigido": c.get("firmware_corrigido"), "linhas_serial": len(linhas),
        "transmitidos": transmitidos, "aceitos": len(aceitos), "entrega_pct": 100 * len(aceitos) / transmitidos,
        "rejeitados": sum(1 for q in quadros if q["decoder"] == "rejeitado"),
        "inesperados": sum(1 for q in aceitos if q["quadro"] not in indice),
        "ensaios_abertos_m2": sum(1 for s in segmentos if s["aberto_por_started"]),
        "completed_enviados": sum(1 for x in envios if x["event"] == "completed"),
        "envios_total": len(envios), "envios_2xx": sum(1 for x in envios if x["ok"]),
    }
    return linhas_saida, resumo


def main():
    pastas = sorted(p.parent for p in PASTA_ENTRADA.glob("*/quadros.csv"))
    if not pastas:
        print(f"Nenhuma execução em {PASTA_ENTRADA}")
        return 1
    rupturas_mock = rupturas_do_mock()
    por_perfil, por_execucao = [], []
    for pasta in pastas:
        linhas, resumo = analisar_execucao(pasta, metadados.ler(pasta), rupturas_mock)
        por_perfil += [{k: arredondar(v, 3) for k, v in l.items()} for l in linhas]
        por_execucao.append({k: arredondar(v, 2) for k, v in resumo.items()})

    gravar_csv(PASTA_SAIDA / "t2rf_por_perfil.csv", por_perfil, COL_PERFIL)
    gravar_csv(PASTA_SAIDA / "t2rf_por_execucao.csv", por_execucao, list(por_execucao[0]))
    col_md = ["cenario", "perfil", "recebidos", "transmitidos", "completed_enviado", "pico_perfil_kg",
              "cm_esperado_kg", "m2_max_no_colapso_kg", "maior_enviada_kg", "m3_registrada_kg",
              "atraso_deteccao_s", "latencia_completed_ms"]
    gravar_markdown(PASTA_SAIDA / "RESUMO_T2RF.md", "T2-RF — Configuração RF ponta a ponta (M1 emulado)", [
        ("Por perfil", tabela_markdown(por_perfil, col_md, TITULOS, casas=1)),
        ("Por execução", tabela_markdown(por_execucao, list(por_execucao[0]), {})),
        ("Arquivos", "- `t2rf_por_perfil.csv`: todas as colunas (inclui as diferenças dif_*_kg).\n"
                     "- `t2rf_por_execucao.csv`: totais de cada execução."),
        ("Definições", __doc__.split("Medidas por perfil:")[1].strip()),
    ])
    print(tabela_markdown(por_perfil, ["cenario", "perfil", "recebidos", "transmitidos", "cm_esperado_kg",
                                       "m2_max_no_colapso_kg", "m3_registrada_kg", "atraso_deteccao_s"],
                          TITULOS, casas=1))
    print(f"\n{len(pastas)} execuções. Resumos em {PASTA_SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
