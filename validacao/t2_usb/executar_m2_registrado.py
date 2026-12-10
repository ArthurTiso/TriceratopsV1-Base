"""T2 (e T4) — Executa o M2 da versão final NORMALMENTE, registrando tudo em CSV.

O código do M2 não é alterado. Antes de chamar app.main.main(), este script
troca, APENAS NA MEMÓRIA deste processo, algumas classes por subclasses que
fazem exatamente o mesmo e, além disso, gravam um registro:

    Classe original (M2)            Subclasse daqui               Arquivo gravado
    -----------------------------   ---------------------------   -------------------
    SerialReceiver / Simulated...   ReceptorSerial/Simulador...   linhas_arduino.csv
    Pipeline                        PipelineComRegistro           comandos.csv, estados.csv
    ApiSender                       ApiSenderComRegistro          envios.csv
    requests.Session (ApiSender e   SessaoHttpComRegistro         http.csv
      ConsultaEnsaioAtivo)
    saída do terminal (print)       SaidaDuplicada                terminal.log

Ao encerrar (comando "sair" ou Ctrl+C), copia para a pasta da execução o
resultados.csv e o data.json do M2 (sem alterá-los).

Uso, a partir da raiz do repositório, com o .env do M2 já configurado:

    python validacao/t2_usb/executar_m2_registrado.py --cenario S1
    python validacao/t2_usb/executar_m2_registrado.py --teste T4 --simulador
"""

import argparse
import dataclasses
import os
import shutil
import signal
import sys
import time
import traceback
from pathlib import Path
from urllib.parse import urlparse

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "validacao"))

import requests  # noqa: E402

import app.main as m2  # noqa: E402
import receiver.serial_receiver as modulo_serial  # noqa: E402
import receiver.simulated_receiver as modulo_simulador  # noqa: E402
from app.config import ARQUIVO_ESTADO, ARQUIVO_RESULTADOS, carregar_config  # noqa: E402
from app.console import interpretar_comando  # noqa: E402
from app.pipeline import Pipeline  # noqa: E402
from sender.api_sender import ApiSender  # noqa: E402
from sender.ensaio_ativo import ConsultaEnsaioAtivo  # noqa: E402

from comum import metadados  # noqa: E402
from comum.registro import RegistroCSV, instante, proxima_ordem  # noqa: E402
from comum.terminal import SaidaDuplicada  # noqa: E402

# ---------------------------------------------------------------------------
# PARÂMETROS
# ---------------------------------------------------------------------------
TAMANHO_MAXIMO_RESPOSTA = 300   # caracteres da resposta HTTP guardados em http.csv
MARCADOR_EM_EXECUCAO = "EM_EXECUCAO"  # arquivo usado pelo monitor do T4

PERGUNTAS = {
    "T2": [
        ("cenario", "Cenário (S1, S2, S3a, S3b, S4a, S4b, S5a, S5b ou LIVRE)", "S1"),
        ("descricao", "O que será feito nesta execução", ""),
        ("modulo1", "Módulo 1 usado (emulado USB / balança real)", "emulado USB"),
        ("modulo3", "Módulo 3 usado (mock / real)", "mock"),
        ("perfil_m1", "Perfil de carga do M1 emulado (U1, U2, U3) ou meio de carga", "U1"),
        ("operador", "Operador", ""),
        ("observacoes", "Observações", ""),
    ],
    "T4": [
        ("cenario", "Rótulo da execução (ex.: PI_60min, NOTEBOOK_60min)", "NOTEBOOK_60min"),
        ("maquina", "Máquina (notebook / raspberry)", "notebook"),
        ("duracao_planejada_min", "Duração planejada (min)", "60"),
        ("painel_aberto_em", "Painel aberto em (navegador do notebook / do Pi / nenhum)", ""),
        ("outros_programas", "Outros programas abertos na máquina", ""),
        ("operador", "Operador", ""),
        ("observacoes", "Observações", ""),
    ],
}

CAMPOS = {
    "linhas": ["ordem", "t_mono_s", "data_hora", "sentido", "texto", "ok"],
    "comandos": ["ordem", "t_mono_s", "data_hora", "texto", "comando", "argumento",
                 "status_antes", "em_ensaio_antes", "ruptura_detectada_antes", "peso_atual_antes",
                 "peso_max_antes", "tempo_antes", "run_id_antes", "equipe_antes",
                 "status_depois", "em_ensaio_depois", "peso_max_depois"],
    "estados": ["ordem", "t_mono_s", "data_hora", "origem", "detalhe", "status", "mensagem",
                "em_ensaio", "ruptura_detectada", "peso_atual", "peso_max", "tempo",
                "run_id", "equipe", "modo", "m3_online"],
    "envios": ["ordem", "t_mono_s", "data_hora", "event", "test_run_id", "sequence",
               "elapsed_ms", "load_grams", "ordem_ultima_linha", "t_ultima_linha"],
    "http": ["ordem", "t_inicio_mono_s", "t_fim_mono_s", "duracao_ms", "data_hora", "metodo",
             "rota", "status_http", "erro", "event", "test_run_id", "sequence", "elapsed_ms",
             "load_grams", "resposta"],
}

REGISTROS = {}                                 # nome -> RegistroCSV (abertos em main)
ULTIMA_LINHA = {"ordem": None, "t": None}      # última linha recebida do Arduino


# ---------------------------------------------------------------------------
# Subclasses com registro
# ---------------------------------------------------------------------------
class RegistroDeLinhas:
    """Acrescenta a gravação de cada linha ao receptor do M2 (serial ou simulador)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)  # o SerialReceiver já tenta abrir a porta aqui
        self._conectado_registrado = None
        self._registrar_conexao()

    def receber(self):
        linha = super().receber()
        if linha is not None:
            ordem = proxima_ordem()
            t, data_hora = instante()
            ULTIMA_LINHA.update(ordem=ordem, t=t)
            REGISTROS["linhas"].gravar(ordem=ordem, t_mono_s=t, data_hora=data_hora,
                                       sentido="M1->M2", texto=linha)
        self._registrar_conexao()
        return linha

    def enviar_comando(self, comando):
        ok = super().enviar_comando(comando)
        t, data_hora = instante()
        REGISTROS["linhas"].gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                                   sentido="M2->M1", texto=comando, ok=ok)
        return ok

    def _registrar_conexao(self):
        conectado = bool(getattr(self, "conectado", True))
        if conectado != self._conectado_registrado:
            self._conectado_registrado = conectado
            t, data_hora = instante()
            REGISTROS["linhas"].gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                                       sentido="evento",
                                       texto="porta aberta" if conectado else "porta fechada")


SerialReceiverOriginal = modulo_serial.SerialReceiver
SimulatedReceiverOriginal = modulo_simulador.SimulatedReceiver


class ReceptorSerialComRegistro(RegistroDeLinhas, SerialReceiverOriginal):
    pass


class SimuladorComRegistro(RegistroDeLinhas, SimulatedReceiverOriginal):
    pass


class SessaoHttpComRegistro(requests.Session):
    """requests.Session que grava cada requisição ao Módulo 3 em http.csv."""

    def request(self, method, url, *args, **kwargs):
        corpo = kwargs.get("json") or {}
        ordem = proxima_ordem()
        t0, data_hora = instante()
        dados = {
            "ordem": ordem, "t_inicio_mono_s": t0, "data_hora": data_hora, "metodo": method,
            "rota": urlparse(url).path,
            **{c: corpo.get(c) for c in ("event", "test_run_id", "sequence", "elapsed_ms", "load_grams")},
        }
        try:
            resposta = super().request(method, url, *args, **kwargs)
        except Exception as erro:
            t1 = round(time.monotonic(), 6)
            REGISTROS["http"].gravar(**dados, t_fim_mono_s=t1, duracao_ms=round((t1 - t0) * 1000, 1),
                                     erro=f"{type(erro).__name__}: {erro}"[:TAMANHO_MAXIMO_RESPOSTA])
            raise
        t1 = round(time.monotonic(), 6)
        REGISTROS["http"].gravar(**dados, t_fim_mono_s=t1, duracao_ms=round((t1 - t0) * 1000, 1),
                                 status_http=resposta.status_code,
                                 resposta=resposta.text[:TAMANHO_MAXIMO_RESPOSTA])
        return resposta


class ApiSenderComRegistro(ApiSender):
    def __init__(self, url, token=None, session=None, ao_concluir=None):
        super().__init__(url, token, session=session or SessaoHttpComRegistro(), ao_concluir=ao_concluir)

    def enviar(self, dados):
        t, data_hora = instante()
        REGISTROS["envios"].gravar(
            ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
            **{c: dados.get(c) for c in ("event", "test_run_id", "sequence", "elapsed_ms", "load_grams")},
            ordem_ultima_linha=ULTIMA_LINHA["ordem"], t_ultima_linha=ULTIMA_LINHA["t"],
        )
        super().enviar(dados)


class ConsultaComRegistro(ConsultaEnsaioAtivo):
    def __init__(self, url, token=None, **kwargs):
        kwargs.setdefault("session", SessaoHttpComRegistro())
        super().__init__(url, token, **kwargs)


class PipelineComRegistro(Pipeline):
    """Grava os comandos do operador e cada mudança de estado do ensaio."""

    CAMPOS_COMPARADOS = ("status", "mensagem", "em_ensaio", "ruptura_detectada", "run_id", "m3_online")

    def __init__(self, *args, **kwargs):
        self._ultima_foto = None
        super().__init__(*args, **kwargs)
        self._registrar_estado("inicio", "")

    def executar_comando(self, texto):
        if not texto.strip():
            return super().executar_comando(texto)
        antes = self._foto()
        ordem = proxima_ordem()
        t, data_hora = instante()
        continuar = super().executar_comando(texto)
        depois = self._foto()
        comando, argumento = interpretar_comando(texto)
        REGISTROS["comandos"].gravar(
            ordem=ordem, t_mono_s=t, data_hora=data_hora, texto=texto.strip(),
            comando=comando, argumento=argumento,
            status_antes=antes["status"], em_ensaio_antes=antes["em_ensaio"],
            ruptura_detectada_antes=antes["ruptura_detectada"], peso_atual_antes=antes["peso_atual"],
            peso_max_antes=antes["peso_max"], tempo_antes=antes["tempo"], run_id_antes=antes["run_id"],
            equipe_antes=antes["equipe"], status_depois=depois["status"],
            em_ensaio_depois=depois["em_ensaio"], peso_max_depois=depois["peso_max"],
        )
        self._registrar_estado("comando", texto.strip())
        return continuar

    def processar_linha(self, linha):
        envios = super().processar_linha(linha)
        self._registrar_estado("linha", linha)
        return envios

    def verificar(self):
        super().verificar()
        self._registrar_estado("verificacao", "")

    def _foto(self):
        # Só leitura de atributos do M2 (_run e _m3_online são internos do Pipeline).
        run = self._run
        return {
            "status": self.state.status, "mensagem": self.state.mensagem,
            "em_ensaio": self.controle.em_ensaio,
            "ruptura_detectada": self.controle.ruptura_detectada,
            "peso_atual": self.state.peso_atual, "peso_max": self.state.peso_max,
            "tempo": round(self.state.tempo, 3), "run_id": run.run_id if run else None,
            "equipe": self.state.equipe,
            "modo": None if run is None else ("Módulo 3" if run.run_id else "local"),
            "m3_online": self._m3_online,
        }

    def _registrar_estado(self, origem, detalhe):
        foto = self._foto()
        chave = tuple(foto[c] for c in self.CAMPOS_COMPARADOS)
        if chave == self._ultima_foto:
            return
        self._ultima_foto = chave
        t, data_hora = instante()
        REGISTROS["estados"].gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                                    origem=origem, detalhe=detalhe, **foto)


# ---------------------------------------------------------------------------
def _interromper(*_):
    raise KeyboardInterrupt


def contar_linhas_resultados():
    """Quantos resultados já existiam no resultados.csv antes desta execução."""
    if not ARQUIVO_RESULTADOS.exists():
        return 0
    with open(ARQUIVO_RESULTADOS, encoding="utf-8-sig") as f:
        return max(0, sum(1 for linha in f if linha.strip()) - 1)  # menos o cabeçalho


def foto_config():
    try:
        config = dataclasses.asdict(carregar_config())
    except Exception as erro:
        return {"erro": str(erro)}
    config["modulo3_token"] = "(definido)" if config.get("modulo3_token") else ""
    return config


def argumentos():
    p = argparse.ArgumentParser(description="Executa o M2 com registro em CSV (T2 e T4)")
    p.add_argument("--teste", choices=("T2", "T4"), default="T2")
    p.add_argument("--cenario", help="rótulo do cenário (ex.: S1)")
    p.add_argument("--simulador", action="store_true",
                   help="usa o simulador do M1 (SPINO_RECEIVER=simulador) só nesta execução")
    p.add_argument("--porta", help="porta do Arduino só nesta execução (SPINO_SERIAL_PORT)")
    p.add_argument("--m3", help="endereço do Módulo 3 só nesta execução (SPINO_MODULO3_URL)")
    p.add_argument("--sem-perguntas", action="store_true")
    return p.parse_args()


def main():
    args = argumentos()
    # Variáveis do terminal têm prioridade sobre o .env (regra do próprio M2).
    if args.simulador:
        os.environ["SPINO_RECEIVER"] = "simulador"
    if args.porta:
        os.environ["SPINO_SERIAL_PORT"] = args.porta
    if args.m3:
        os.environ["SPINO_MODULO3_URL"] = args.m3

    respostas = metadados.perguntar(args.teste, PERGUNTAS[args.teste], {"cenario": args.cenario},
                                    interativo=not args.sem_perguntas)
    pasta = metadados.nova_execucao(args.teste, respostas["cenario"])
    for nome, campos in CAMPOS.items():
        arquivo = "linhas_arduino.csv" if nome == "linhas" else f"{nome}.csv"
        REGISTROS[nome] = RegistroCSV(pasta / arquivo, campos)

    meta = {
        "teste": {"T2": "T2 — configuração USB ponta a ponta",
                  "T4": "T4 — desempenho e operação contínua"}[args.teste],
        "inicio": metadados.agora_texto(),
        "fim": None,
        "condicoes": respostas,
        "config_m2": foto_config(),
        "resultados_csv_linhas_antes": contar_linhas_resultados(),
        "pid": os.getpid(),
        "versao_codigo": metadados.versao_codigo(),
        "sistema": metadados.info_sistema(),
    }
    metadados.salvar(pasta, meta)
    (pasta / MARCADOR_EM_EXECUCAO).write_text(str(os.getpid()), encoding="utf-8")

    log = open(pasta / "terminal.log", "w", encoding="utf-8")
    sys.stdout = SaidaDuplicada(sys.__stdout__, log)
    sys.stderr = SaidaDuplicada(sys.__stderr__, log)
    print(f"[validação] Registrando esta execução em {pasta}")

    # Substituições só na memória deste processo (o código do M2 não muda).
    modulo_serial.SerialReceiver = ReceptorSerialComRegistro
    modulo_simulador.SimulatedReceiver = SimuladorComRegistro
    m2.Pipeline = PipelineComRegistro
    m2.ApiSender = ApiSenderComRegistro
    m2.ConsultaEnsaioAtivo = ConsultaComRegistro

    # "kill" no Linux encerra como o Ctrl+C (o M2 trata KeyboardInterrupt).
    signal.signal(signal.SIGTERM, _interromper)

    codigo_saida = 0
    try:
        m2.main()
    except Exception:
        traceback.print_exc()
        codigo_saida = 1
    finally:
        for registro in REGISTROS.values():
            registro.fechar()
        if ARQUIVO_RESULTADOS.exists():
            shutil.copy2(ARQUIVO_RESULTADOS, pasta / "resultados_m2.csv")
        if ARQUIVO_ESTADO.exists():
            shutil.copy2(ARQUIVO_ESTADO, pasta / "data_final.json")
        meta["fim"] = metadados.agora_texto()
        meta["linhas_gravadas"] = {nome: r.linhas for nome, r in REGISTROS.items()}
        metadados.salvar(pasta, meta)
        (pasta / MARCADOR_EM_EXECUCAO).unlink(missing_ok=True)
        print(f"[validação] Dados desta execução em {pasta}")
        sys.stdout.flush()
        sys.stderr.flush()
        log.close()
        # Igual ao app.main: a thread do teclado fica presa em input(); sair direto.
        os._exit(codigo_saida)


if __name__ == "__main__":
    main()
