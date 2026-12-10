"""T2 — Análise: compara a carga de ruptura em todo o caminho e resume os envios.

    python validacao/t2_usb/analisar_t2.py

Entrada (não é alterada):
    validacao/dados/T2/*/            uma pasta por execução do M2 registrado
    validacao/dados/M3_mock/*/       registros do mock do Módulo 3
    validacao/dados/T2/m3_real_export.csv   (opcional) cargas do M3 real:
                                     colunas run_id,carga_registrada_kg

Saída: validacao/resumos/T2/

Para cada ENSAIO (trecho em que o M2 esteve com em_ensaio = 1):

* pico_arduino_kg       PICO_ABS_KG da última linha de medida do Arduino
                        recebida ANTES do comando de confirmação ("fim");
* peso_max_m2_kg        carga máxima do M2 no instante do comando;
* carga_csv_kg          carga_ruptura_kg gravada no resultados.csv;
* carga_enviada_kg      load_grams / 1000 do POST "completed";
* carga_m3_kg           carga registrada pelo Módulo 3 (mock ou exportação real);
* dif_*_kg              diferença em relação ao pico_arduino_kg;
* latencia_confirmacao_ms  tempo entre o comando "fim" e a resposta 2xx do
                        Módulo 3 ao "completed" (mesmo relógio, mesmo processo);
* envios_*              registros enviados pelo M2 naquele ensaio, por evento;
* m3_leituras_aceitas   leituras do ensaio que o mock aceitou.
"""

import csv
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "validacao"))

from protocol.balanca import ErroSensor, Medida, TaraConcluida, TaraIniciada, interpretar_linha  # noqa: E402

from comum import metadados  # noqa: E402
from comum.registro import ler_csv  # noqa: E402
from comum.tabelas import arredondar, gravar_csv, gravar_markdown, media, numero, tabela_markdown  # noqa: E402

PASTA_T2 = metadados.PASTA_DADOS / "T2"
PASTA_MOCK = metadados.PASTA_DADOS / "M3_mock"
ARQUIVO_M3_REAL = PASTA_T2 / "m3_real_export.csv"
PASTA_SAIDA = metadados.PASTA_RESUMOS / "T2"

COMO_TERMINOU = {
    "BROKEN": "ruptura confirmada no M2",
    "FINALIZADO": "encerrado/cancelado no M3",
}

COLUNAS = [
    "execucao", "cenario", "ensaio", "equipe", "modo", "run_id", "inicio", "duracao_s",
    "como_terminou", "mensagem_final", "n_ruptura_detectada", "n_colapso_desfeito",
    "n_inactive", "n_erro_sensor", "status_na_confirmacao",
    "pico_arduino_kg", "peso_max_m2_kg", "carga_csv_kg", "registro_modulo3_csv",
    "carga_enviada_kg", "carga_m3_kg", "dif_m2_kg", "dif_csv_kg", "dif_enviada_kg", "dif_m3_kg",
    "latencia_confirmacao_ms", "tentativas_completed", "status_http_completed",
    "envios_started", "envios_sample", "envios_completed", "envios_total",
    "envios_confirmados_2xx", "envios_sem_confirmacao", "m3_leituras_aceitas",
    "s_ate_m2_perceber_acao_m3",
]

TITULOS = {
    "execucao": "Execução", "cenario": "Cenário", "ensaio": "Ensaio", "equipe": "Equipe",
    "modo": "Modo", "duracao_s": "Duração (s)", "como_terminou": "Como terminou",
    "n_ruptura_detectada": "Rupturas detectadas", "n_colapso_desfeito": "Avisos desfeitos",
    "n_inactive": "INACTIVE", "pico_arduino_kg": "PICO_ABS_KG Arduino (kg)",
    "peso_max_m2_kg": "Máx. M2 (kg)", "carga_csv_kg": "resultados.csv (kg)",
    "carga_enviada_kg": "Enviada completed (kg)", "carga_m3_kg": "Registrada M3 (kg)",
    "latencia_confirmacao_ms": "Confirmação → resposta M3 (ms)",
    "envios_total": "Envios", "envios_confirmados_2xx": "Envios 2xx",
    "m3_leituras_aceitas": "Aceitas no M3", "registro_modulo3_csv": "Registro (resultados.csv)",
    "s_ate_m2_perceber_acao_m3": "Ação no M3 → M2 percebe (s)",
}


def inteiro(texto):
    valor = numero(texto)
    return None if valor is None else int(valor)


def hora(texto):
    return datetime.fromisoformat(texto) if texto else None


# ---------------------------------------------------------------------------
# Dados do Módulo 3 (mock e exportação real opcional)
# ---------------------------------------------------------------------------
def carregar_m3():
    cargas, leituras, acoes = {}, Counter(), []
    for pasta in sorted(PASTA_MOCK.glob("*/")):
        if (pasta / "m3_rupturas.csv").exists():
            for l in ler_csv(pasta / "m3_rupturas.csv"):
                cargas[l["run_id"]] = numero(l["carga_registrada_g"]) / 1000
        if (pasta / "m3_leituras.csv").exists():
            leituras.update(l["run_id"] for l in ler_csv(pasta / "m3_leituras.csv"))
        if (pasta / "m3_admin.csv").exists():
            acoes += [(hora(l["data_hora"]), l["acao"]) for l in ler_csv(pasta / "m3_admin.csv")]
    if ARQUIVO_M3_REAL.exists():
        for l in ler_csv(ARQUIVO_M3_REAL):
            cargas[l["run_id"]] = numero(l["carga_registrada_kg"])
    return cargas, leituras, sorted(acoes)


# ---------------------------------------------------------------------------
# Uma execução do M2
# ---------------------------------------------------------------------------
def ler_resultados(pasta, meta):
    """Resultados gravados pelo M2 DURANTE esta execução (linhas novas do resultados.csv)."""
    arquivo = pasta / "resultados_m2.csv"
    if not arquivo.exists():
        return []
    with open(arquivo, encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.DictReader(f, delimiter=";"))
    return linhas[int(meta.get("resultados_csv_linhas_antes") or 0):]


def segmentar_ensaios(estados):
    """Divide a execução em ensaios: de em_ensaio 0→1 até 1→0."""
    ensaios, atual, anterior = [], None, None
    for e in estados:
        em_ensaio = e["em_ensaio"] == "1"
        if em_ensaio and atual is None:
            atual = {"inicio": e, "estados": [], "fim": None}
        if atual is not None:
            atual["estados"].append(e)
            if anterior is not None and anterior["status"] == "RUPTURA_DETECTADA" and e["status"] == "RUNNING":
                atual["desfeitos"] = atual.get("desfeitos", 0) + 1  # aviso de ruptura desfeito
            if not em_ensaio:
                atual["fim"] = e
                ensaios.append(atual)
                atual = None
        anterior = e
    if atual is not None:
        ensaios.append(atual)  # ainda em andamento quando o registro terminou
    return ensaios


def analisar_execucao(pasta, meta, m3_cargas, m3_leituras, m3_acoes):
    nome = pasta.name
    linhas = ler_csv(pasta / "linhas_arduino.csv")
    comandos = ler_csv(pasta / "comandos.csv")
    estados = ler_csv(pasta / "estados.csv")
    envios = ler_csv(pasta / "envios.csv")
    http = ler_csv(pasta / "http.csv")
    resultados = ler_resultados(pasta, meta)

    medidas = []  # (ordem, Medida)
    for l in linhas:
        if l["sentido"] == "M1->M2":
            evento = interpretar_linha(l["texto"])
            if isinstance(evento, Medida):
                medidas.append((int(l["ordem"]), evento))

    posts = defaultdict(list)  # (run_id, sequence) -> tentativas HTTP
    for h in http:
        if h["metodo"] == "POST":
            posts[(h["test_run_id"], h["sequence"])].append(h)

    def resposta_ok(envio):
        tentativas = posts.get((envio["test_run_id"], envio["sequence"]), [])
        ok = [t for t in tentativas if (inteiro(t["status_http"]) or 0) // 100 == 2]
        return tentativas, (ok[0] if ok else None)

    ensaios = segmentar_ensaios(estados)
    linhas_saida = []
    fim_anterior = 0
    for numero_ensaio, ens in enumerate(ensaios, start=1):
        inicio, fim = ens["inicio"], ens["fim"]
        run_id = inicio["run_id"] or None
        ordem_fim = int(fim["ordem"]) if fim else 10 ** 12
        dentro = [e for e in envios if fim_anterior < int(e["ordem"]) <= ordem_fim
                  and run_id and e["test_run_id"] == run_id]
        fim_anterior = ordem_fim

        # Conta ENTRADAS em cada estado (uma linha nova de estados.csv pode
        # repetir o status quando só a mensagem ou o M3 online mudou).
        entradas = Counter()
        status_anterior = None
        for e in ens["estados"]:
            if e["status"] != status_anterior:
                entradas[e["status"]] += 1
            status_anterior = e["status"]
        linha = {
            "execucao": nome, "cenario": meta["condicoes"].get("cenario"), "ensaio": numero_ensaio,
            "equipe": inicio["equipe"], "modo": inicio["modo"], "run_id": run_id,
            "inicio": inicio["data_hora"],
            "duracao_s": None if fim is None else float(fim["t_mono_s"]) - float(inicio["t_mono_s"]),
            "mensagem_final": None if fim is None else fim["mensagem"],
            "n_ruptura_detectada": entradas["RUPTURA_DETECTADA"],
            "n_colapso_desfeito": ens.get("desfeitos", 0),
            "n_inactive": entradas["INACTIVE"],
            "n_erro_sensor": entradas["ERRO_SENSOR"],
        }

        if fim is None:
            linha["como_terminou"] = "em andamento quando o registro terminou"
        elif fim["status"] in COMO_TERMINOU:
            linha["como_terminou"] = COMO_TERMINOU[fim["status"]]
        elif fim["origem"] == "comando":
            linha["como_terminou"] = f"comando '{fim['detalhe']}' no M2"
        elif fim["origem"] == "linha":
            linha["como_terminou"] = "interrompido por tara inesperada (Arduino reiniciado)"
        else:
            linha["como_terminou"] = f"{fim['status']} ({fim['origem']})"

        # Confirmação da ruptura (comando "fim" durante o ensaio)
        confirmacao = next((c for c in comandos if c["comando"] == "fim" and c["em_ensaio_antes"] == "1"
                            and int(inicio["ordem"]) < int(c["ordem"]) <= ordem_fim), None)
        if confirmacao is not None:
            ordem_cmd = int(confirmacao["ordem"])
            anteriores = [m for o, m in medidas if o < ordem_cmd]
            pico = anteriores[-1].pico_kg if anteriores else None
            linha.update(
                status_na_confirmacao=confirmacao["status_antes"],
                pico_arduino_kg=pico,
                peso_max_m2_kg=numero(confirmacao["peso_max_antes"]),
            )
            # resultados.csv: mesmo run_id ou, no modo local, o mais próximo no tempo
            hora_cmd = hora(confirmacao["data_hora"])
            candidatos = [r for r in resultados if r["motivo"] == "ruptura confirmada no Módulo 2"
                          and ((run_id and r["run_id"] == run_id) or (not run_id and not r["run_id"]))]
            candidatos.sort(key=lambda r: abs((datetime.strptime(r["data_hora"], "%d/%m/%Y %H:%M:%S")
                                               - hora_cmd).total_seconds()))
            if candidatos:
                linha["carga_csv_kg"] = numero(candidatos[0]["carga_ruptura_kg"])
                linha["registro_modulo3_csv"] = candidatos[0]["registro_modulo3"]
            completed = next((e for e in dentro if e["event"] == "completed"), None)
            if completed is not None:
                linha["carga_enviada_kg"] = numero(completed["load_grams"]) / 1000
                tentativas, ok = resposta_ok(completed)
                linha["tentativas_completed"] = len(tentativas)
                if tentativas:
                    ultima = tentativas[-1]
                    linha["status_http_completed"] = ultima["status_http"] or ultima["erro"]
                if ok is not None:
                    linha["latencia_confirmacao_ms"] = (float(ok["t_fim_mono_s"])
                                                        - float(confirmacao["t_mono_s"])) * 1000
            if run_id in m3_cargas:
                linha["carga_m3_kg"] = m3_cargas[run_id]
            for campo, chave in (("dif_m2_kg", "peso_max_m2_kg"), ("dif_csv_kg", "carga_csv_kg"),
                                 ("dif_enviada_kg", "carga_enviada_kg"), ("dif_m3_kg", "carga_m3_kg")):
                if pico is not None and linha.get(chave) is not None:
                    linha[campo] = linha[chave] - pico
        elif fim is not None and run_id:
            # Encerrado fora da confirmação: o que ficou no resultados.csv
            r = next((r for r in resultados if r["run_id"] == run_id), None)
            if r is not None:
                linha["carga_csv_kg"] = numero(r["carga_ruptura_kg"])
                linha["registro_modulo3_csv"] = r["registro_modulo3"]

        if fim is not None and fim["status"] == "FINALIZADO":
            acoes = [a for a in m3_acoes if a[0] <= hora(fim["data_hora"])
                     and any(p in a[1] for p in ("encerrar", "cancelar"))]
            if acoes:
                linha["s_ate_m2_perceber_acao_m3"] = (hora(fim["data_hora"]) - acoes[-1][0]).total_seconds()

        contagem = Counter(e["event"] for e in dentro)
        confirmados = sum(1 for e in dentro if resposta_ok(e)[1] is not None)
        linha.update(
            envios_started=contagem["started"], envios_sample=contagem["sample"],
            envios_completed=contagem["completed"], envios_total=len(dentro),
            envios_confirmados_2xx=confirmados, envios_sem_confirmacao=len(dentro) - confirmados,
            m3_leituras_aceitas=m3_leituras.get(run_id) if run_id else None,
        )
        linhas_saida.append(linha)

    linha_do_tempo = montar_linha_do_tempo(linhas, comandos, estados, envios, http)
    return linhas_saida, linha_do_tempo


def montar_linha_do_tempo(linhas, comandos, estados, envios, http):
    """Acontecimentos relevantes em ordem, com o tempo desde o início da execução."""
    itens = []
    for l in linhas:
        if l["sentido"] != "M1->M2":
            itens.append((l, "conexão/comando ao M1", f"{l['sentido']}: {l['texto']}"))
        else:
            evento = interpretar_linha(l["texto"])
            if isinstance(evento, (TaraIniciada, TaraConcluida, ErroSensor)) or evento is None:
                itens.append((l, "linha do Arduino", l["texto"]))
    for c in comandos:
        itens.append((c, "comando do operador", f"{c['texto']} (status {c['status_antes']} → {c['status_depois']}, "
                                                 f"máx. {c['peso_max_antes']} kg)"))
    for e in estados:
        m3 = {"1": "online", "0": "offline", "": "?"}.get(e["m3_online"], e["m3_online"])
        itens.append((e, "estado do M2", f"{e['status']} | M3 {m3} | {e['mensagem']}"))
    for e in envios:
        if e["event"] != "sample":
            itens.append((e, "envio enfileirado", f"{e['event']} carga {e['load_grams']} g seq {e['sequence']}"))
    for h in http:
        status = inteiro(h["status_http"]) or 0
        if h["metodo"] == "POST" and (h["event"] != "sample" or status // 100 != 2):
            itens.append((h, "resposta do M3", f"POST {h['event']} → {h['status_http'] or h['erro']} "
                                               f"({h['duracao_ms']} ms)"))
    if not itens:
        return []
    def instante(r):
        return float(r.get("t_mono_s") or r.get("t_fim_mono_s") or r.get("t_inicio_mono_s"))
    itens.sort(key=lambda i: int(i[0]["ordem"]))
    t0 = min(instante(i[0]) for i in itens)
    return [{"t_s": round(instante(r) - t0, 3), "hora": r["data_hora"][11:23], "tipo": tipo,
             "descricao": texto} for r, tipo, texto in itens]


def main():
    m3_cargas, m3_leituras, m3_acoes = carregar_m3()
    todos = []
    pastas = sorted(p.parent for p in PASTA_T2.glob("*/metadados.json"))
    if not pastas:
        print(f"Nenhuma execução em {PASTA_T2}")
        return 1
    for pasta in pastas:
        meta = metadados.ler(pasta)
        if (pasta / "EM_EXECUCAO").exists():
            print(f"(ainda em execução ou encerrada à força, analisada assim mesmo) {pasta.name}")
        ensaios, linha_do_tempo = analisar_execucao(pasta, meta, m3_cargas, m3_leituras, m3_acoes)
        todos += ensaios
        gravar_markdown(
            PASTA_SAIDA / "linhas_do_tempo" / f"{pasta.name}.md",
            f"Linha do tempo — {pasta.name}",
            [("Condições", "\n".join(f"- **{k}**: {v}" for k, v in meta["condicoes"].items())),
             ("Acontecimentos (amostras aceitas e consultas ao M3 omitidas)",
              tabela_markdown(linha_do_tempo, ["t_s", "hora", "tipo", "descricao"],
                              {"t_s": "t (s)", "hora": "Hora", "tipo": "Tipo", "descricao": "Descrição"},
                              casas=3))],
        )

    for linha in todos:
        for chave, valor in linha.items():
            linha[chave] = arredondar(valor, 3)
    gravar_csv(PASTA_SAIDA / "t2_ensaios.csv", todos, COLUNAS)

    confirmados = [l for l in todos if l.get("pico_arduino_kg") is not None]
    latencias = [l["latencia_confirmacao_ms"] for l in confirmados if l.get("latencia_confirmacao_ms") is not None]
    col_carga = ["execucao", "cenario", "ensaio", "modo", "status_na_confirmacao", "pico_arduino_kg",
                 "peso_max_m2_kg", "carga_csv_kg", "carga_enviada_kg", "carga_m3_kg",
                 "latencia_confirmacao_ms", "registro_modulo3_csv"]
    col_ensaios = ["execucao", "cenario", "ensaio", "equipe", "modo", "duracao_s", "como_terminou",
                   "n_ruptura_detectada", "n_colapso_desfeito", "n_inactive", "envios_total",
                   "envios_confirmados_2xx", "m3_leituras_aceitas", "s_ate_m2_perceber_acao_m3"]
    gravar_markdown(PASTA_SAIDA / "RESUMO_T2.md", "T2 — Configuração USB ponta a ponta", [
        ("Carga de ruptura ao longo do caminho (ensaios confirmados com 'fim')",
         tabela_markdown(confirmados, col_carga, TITULOS, casas=1) if confirmados else "Nenhum ensaio confirmado."),
        ("Tempo entre a confirmação e a resposta do Módulo 3",
         f"n = {len(latencias)}; média = {media(latencias) or 0:.1f} ms; "
         f"mínimo = {min(latencias, default=0):.1f} ms; máximo = {max(latencias, default=0):.1f} ms"
         if latencias else "Sem respostas 2xx a 'completed'."),
        ("Todos os ensaios", tabela_markdown(todos, col_ensaios, TITULOS)),
        ("Arquivos", "- `t2_ensaios.csv`: todas as colunas, uma linha por ensaio.\n"
                     "- `linhas_do_tempo/`: um arquivo por execução, com os acontecimentos em ordem."),
        ("Definições", __doc__.split("Para cada ENSAIO")[1].strip()),
    ])
    print(tabela_markdown(confirmados, ["cenario", "ensaio", "pico_arduino_kg", "carga_csv_kg",
                                        "carga_enviada_kg", "carga_m3_kg", "latencia_confirmacao_ms"],
                          TITULOS, casas=1) if confirmados else "Nenhum ensaio confirmado.")
    print(f"\n{len(pastas)} execuções, {len(todos)} ensaios. Resumos em {PASTA_SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
