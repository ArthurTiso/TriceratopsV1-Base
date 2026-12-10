"""T4 — Monitor de CPU, memória e data.json durante uma execução contínua do M2.

Ordem de uso (cada um em um terminal, a partir da raiz do repositório):

    1. python validacao/t2_usb/mock_m3_registrado.py
    2. python validacao/t2_usb/executar_m2_registrado.py --teste T4 --simulador
    3. python -m streamlit run dashboard/app.py
    4. python validacao/t4_desempenho/monitorar_t4.py

O monitor encontra a execução do T4 em andamento (arquivo EM_EXECUCAO criado
pelo passo 2) e grava, na mesma pasta, a cada INTERVALO_S segundos:

    processos.csv  CPU (%) e memória RSS (MB) do M2, do painel e do mock
    sistema.csv    CPU e memória da máquina, temperatura (se houver) e o
                   tamanho e o número de pontos do data.json

Ele para sozinho quando o M2 é encerrado (comando "sair" no passo 2).
Precisa do psutil (validacao/requirements-validacao.txt).
"""

import json
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "validacao"))

try:
    import psutil
except ImportError:
    sys.exit("Falta o psutil: pip install -r validacao/requirements-validacao.txt")

from app.config import ARQUIVO_ESTADO  # noqa: E402
from core.system_state import LIMITE_HISTORICO  # noqa: E402

from comum import metadados  # noqa: E402
from comum.registro import RegistroCSV, instante, proxima_ordem  # noqa: E402

# ---------------------------------------------------------------------------
# PARÂMETROS
# ---------------------------------------------------------------------------
INTERVALO_S = 1.0             # intervalo entre amostras
ESPERA_EXECUCAO_S = 120.0     # quanto esperar o passo 2 começar
AVISO_A_CADA_S = 60.0         # linha de acompanhamento no terminal

# Como reconhecer cada programa pela linha de comando
PROGRAMAS = {
    "m2": ("executar_m2_registrado.py", "app.main"),
    "painel": ("dashboard",),           # streamlit run dashboard/app.py
    "mock": ("mock_m3_registrado.py", "mock_modulo3_server"),
}


def achar_execucao():
    """Pasta do T4 com o arquivo EM_EXECUCAO (a mais recente)."""
    pastas = sorted((metadados.PASTA_DADOS / "T4").glob("*/EM_EXECUCAO"))
    return pastas[-1].parent if pastas else None


def programa_de(processo):
    try:
        linha = " ".join(processo.cmdline())
    except (psutil.Error, OSError):
        return None
    if "monitorar_t4" in linha or "python" not in linha.lower() and "streamlit" not in linha.lower():
        return None
    for nome, marcas in PROGRAMAS.items():
        if any(m in linha for m in marcas):
            if nome == "painel" and "streamlit" not in linha:
                continue
            return nome
    return None


def ler_data_json():
    try:
        tamanho = os.path.getsize(ARQUIVO_ESTADO)
        dados = json.loads(Path(ARQUIVO_ESTADO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}  # arquivo sendo trocado pelo M2 neste instante: fica para a próxima amostra
    historico = dados.get("historico") or []
    return {
        "data_json_bytes": tamanho,
        "historico_pontos": len(historico),
        "historico_t_inicio": historico[0][0] if historico else None,
        "historico_t_fim": historico[-1][0] if historico else None,
        "status": dados.get("status"),
        "em_ensaio": dados.get("em_ensaio"),
    }


def temperatura():
    try:
        sensores = psutil.sensors_temperatures()
    except (AttributeError, OSError):
        return None  # Windows: não disponível pelo psutil
    for nome in ("cpu_thermal", "coretemp", "k10temp", "acpitz"):
        if sensores.get(nome):
            return sensores[nome][0].current
    return None


def main():
    pasta = achar_execucao()
    inicio_espera = time.monotonic()
    while pasta is None:
        if time.monotonic() - inicio_espera > ESPERA_EXECUCAO_S:
            sys.exit("Nenhuma execução do T4 em andamento. Inicie antes:\n"
                     "  python validacao/t2_usb/executar_m2_registrado.py --teste T4 --simulador")
        print("Aguardando o M2 do T4 começar...")
        time.sleep(2)
        pasta = achar_execucao()

    nucleos = psutil.cpu_count() or 1
    (pasta / "monitor.json").write_text(json.dumps({
        "inicio": metadados.agora_texto(), "intervalo_s": INTERVALO_S, "nucleos_cpu": nucleos,
        "memoria_total_mb": round(psutil.virtual_memory().total / 2**20),
        "limite_historico": LIMITE_HISTORICO, "psutil": psutil.__version__,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    processos = RegistroCSV(pasta / "processos.csv",
                            ["ordem", "t_mono_s", "data_hora", "programa", "pids", "cpu_pct",
                             "cpu_pct_da_maquina", "rss_mb", "threads"])
    sistema = RegistroCSV(pasta / "sistema.csv",
                          ["ordem", "t_mono_s", "data_hora", "cpu_total_pct", "mem_usada_pct",
                           "mem_usada_mb", "temperatura_c", "data_json_bytes", "historico_pontos",
                           "historico_t_inicio", "historico_t_fim", "status", "em_ensaio"])
    print(f"Monitorando {pasta.name} a cada {INTERVALO_S:g} s (Ctrl+C para parar antes do M2).")

    conhecidos = {}  # pid -> psutil.Process (precisa ser o mesmo objeto para medir CPU)
    psutil.cpu_percent(None)
    t_inicio = time.monotonic()
    proximo_aviso = t_inicio + AVISO_A_CADA_S
    try:
        while (pasta / "EM_EXECUCAO").exists():
            time.sleep(INTERVALO_S)
            t, data_hora = instante()
            grupos = {nome: [] for nome in PROGRAMAS}
            for p in psutil.process_iter():
                if p.pid not in conhecidos:
                    nome = programa_de(p)
                    if nome is None:
                        continue
                    conhecidos[p.pid] = (nome, p)
                    try:
                        p.cpu_percent(None)  # primeira leitura só inicia a medição
                    except psutil.Error:
                        pass
                    continue
                grupos[conhecidos[p.pid][0]].append(conhecidos[p.pid][1])

            linha_aviso = []
            for nome, lista in grupos.items():
                cpu = rss = threads = 0.0
                pids = []
                # No Windows, o python.exe do .venv (e o streamlit.exe) é só um lançador que
                # abre o Python de verdade como processo filho: conta só o filho.
                do_grupo = {p.pid for p in lista}
                for p in list(lista):
                    try:
                        if any(filho.pid in do_grupo for filho in p.children()):
                            lista.remove(p)
                    except psutil.Error:
                        pass
                for p in lista:
                    try:
                        cpu += p.cpu_percent(None)
                        rss += p.memory_info().rss / 2**20
                        threads += p.num_threads()
                        pids.append(str(p.pid))
                    except psutil.Error:
                        conhecidos.pop(p.pid, None)
                if pids:
                    processos.gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora, programa=nome,
                                     pids=" ".join(pids), cpu_pct=round(cpu, 2),
                                     cpu_pct_da_maquina=round(cpu / nucleos, 2), rss_mb=round(rss, 2),
                                     threads=int(threads))
                    linha_aviso.append(f"{nome}: CPU {cpu:4.1f}% RAM {rss:5.1f} MB")

            memoria = psutil.virtual_memory()
            estado = ler_data_json()
            sistema.gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                           cpu_total_pct=psutil.cpu_percent(None), mem_usada_pct=memoria.percent,
                           mem_usada_mb=round(memoria.used / 2**20, 1), temperatura_c=temperatura(),
                           **estado)

            if time.monotonic() >= proximo_aviso:
                proximo_aviso += AVISO_A_CADA_S
                minutos = (time.monotonic() - t_inicio) / 60
                print(f"[{minutos:5.1f} min] " + " | ".join(linha_aviso)
                      + f" | data.json {estado.get('data_json_bytes', 0) / 1024:.0f} KB, "
                        f"{estado.get('historico_pontos', 0)} pontos")
    except KeyboardInterrupt:
        print("\nMonitor interrompido.")
    finally:
        processos.fechar()
        sistema.fechar()
    print(f"M2 encerrado. Dados em {pasta}")
    print("Análise: python validacao/t4_desempenho/analisar_t4.py")


if __name__ == "__main__":
    main()
