"""T2-RF — Executa o M2 da configuração RF (commit 50b1ae6) NORMALMENTE, registrando tudo.

Cadeia completa testada (no Raspberry Pi):

    M1 emulado (Uno) ──433 MHz──► Mega (receptor_rf.ino) ──USB 9600──► M2 do commit 50b1ae6
        receiver → protocol → core (ciclo do ensaio) → data.json (painel) → sender → mock do M3

O M2 do commit 50b1ae6 fica numa pasta própria (um clone do repositório nesse
commit; veja o guia). O código dele não é alterado: este script troca, só na
memória deste processo, algumas classes por subclasses que também gravam:

    Classe do M2 (50b1ae6)   Subclasse daqui            Arquivo gravado
    ----------------------   ------------------------   ----------------------------
    SerialReceiver           ReceptorRFComRegistro      linhas_serial.csv (linha bruta)
    Pipeline                 PipelineRFComRegistro      quadros.csv, estados.csv
    ApiSender                ApiSenderRFComRegistro     envios.csv
    requests.Session         SessaoHttpComRegistro      http.csv
    saída do terminal        SaidaDuplicada             terminal.log

Uso (no Pi, na pasta do repositório da branch validacao-tcc):

    python validacao/t2_rf/executar_m2_rf_registrado.py --cenario RF_D6_r1

Encerrar com Ctrl+C depois que o Uno terminar os perfis (LED aceso fixo).
"""

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "validacao"))

from comum import metadados  # noqa: E402
from comum.registro import RegistroCSV, instante, proxima_ordem  # noqa: E402
from comum.terminal import SaidaDuplicada  # noqa: E402

# ---------------------------------------------------------------------------
# PARÂMETROS (valores usados se não forem informados na linha de comando)
# ---------------------------------------------------------------------------
PASTA_M2_RF_PADRAO = RAIZ.parent / "spino-rf-50b1ae6"   # clone no commit 50b1ae6
PORTA_PADRAO = "/dev/ttyACM0"
BAUD = 9600                                             # receptor_rf.ino
EQUIPE_PADRAO = "MOCK001"                               # equipes do mock: MOCK001..MOCK004
TOKEN_PADRAO = "validacao-tcc"                          # o mock da época exige token
URL_M3_PADRAO = "http://127.0.0.1:8000/api/v1/sensors/capture"
TAMANHO_MAXIMO_RESPOSTA = 300

PERGUNTAS = [
    ("cenario", "Rótulo da execução (ex.: RF_D6_r1)", "RF_D6_r1"),
    ("distancia_m", "Distância entre as antenas (m)", "6"),
    ("repeticao", "Repetição", "1"),
    ("firmware_corrigido", "FIRMWARE_CORRIGIDO gravado no Uno (nao/sim)", "nao"),
    ("local", "Local", "Laboratório"),
    ("linha_de_visada", "Há linha de visada entre TX e RX? (sim/não)", "sim"),
    ("obstaculos", "Obstáculos no caminho", "nenhum"),
    ("antena_tx", "Antena do transmissor", "fio 17,3 cm"),
    ("antena_rx", "Antena do receptor", "fio 17,3 cm"),
    ("alimentacao_tx", "Alimentação do Uno (M1 emulado)", "power bank 5 V pela USB"),
    ("painel_aberto", "Painel (Streamlit) aberto durante a execução? (sim/não)", "sim"),
    ("operador", "Operador", ""),
    ("observacoes", "Observações", ""),
]

CAMPOS = {
    "linhas": ["ordem", "t_mono_s", "data_hora", "n_bytes", "linha_bruta"],
    "quadros": ["ordem", "t_mono_s", "data_hora", "quadro", "decoder", "motivo_rejeicao",
                "envios", "status_depois", "peso_max_depois", "peso_atual_depois", "tempo_depois",
                "flag", "ordem_linha"],
    "estados": ["ordem", "t_mono_s", "data_hora", "origem", "status", "peso_max", "peso_atual", "tempo"],
    "envios": ["ordem", "t_mono_s", "data_hora", "event", "team_code", "elapsed_ms", "load_grams",
               "ordem_quadro"],
    "http": ["ordem", "t_inicio_mono_s", "t_fim_mono_s", "duracao_ms", "data_hora", "metodo", "rota",
             "status_http", "erro", "event", "team_code", "elapsed_ms", "load_grams", "resposta"],
}

REGISTROS = {}
ULTIMA = {"linha": None, "quadro": None}   # ordem da última linha bruta e do último quadro


def argumentos():
    p = argparse.ArgumentParser(description="T2-RF — M2 do commit 50b1ae6 com registro em CSV")
    p.add_argument("--m2", default=str(PASTA_M2_RF_PADRAO), help="pasta do M2 no commit 50b1ae6")
    p.add_argument("--porta", default=PORTA_PADRAO)
    p.add_argument("--equipe", default=EQUIPE_PADRAO)
    p.add_argument("--token", default=TOKEN_PADRAO)
    p.add_argument("--m3", default=URL_M3_PADRAO, help="endpoint /api/v1/sensors/capture do mock")
    p.add_argument("--cenario")
    p.add_argument("--sem-perguntas", action="store_true")
    return p.parse_args()


def commit_da_pasta(pasta):
    """Commit da pasta do M2 (git) ou, sem git, o do arquivo VERSAO_50b1ae6.txt do pacote."""
    try:
        return subprocess.run(["git", "-C", str(pasta), "rev-parse", "HEAD"], capture_output=True,
                              text=True, timeout=10, check=True).stdout.strip()
    except Exception:
        if (Path(pasta) / "VERSAO_50b1ae6.txt").exists():
            return "50b1ae6 (pasta do pacote, sem git; ver VERSAO_50b1ae6.txt)"
        return None


def _interromper(*_):
    raise KeyboardInterrupt


def main():
    args = argumentos()
    pasta_m2 = Path(args.m2).expanduser().resolve()
    if not (pasta_m2 / "app" / "main.py").exists():
        sys.exit(f"Não encontrei o M2 do commit 50b1ae6 em {pasta_m2}. Veja o guia (clone em 50b1ae6).")
    commit = commit_da_pasta(pasta_m2)
    if commit and not commit.startswith("50b1ae6"):
        sys.exit(f"A pasta {pasta_m2} está no commit {commit[:7]}, não no 50b1ae6.")

    # Configuração do M2 só para este processo (o terminal tem prioridade sobre o .env).
    os.environ.update({
        "SPINO_RECEIVER": "serial", "SPINO_SERIAL_PORT": args.porta, "SPINO_SERIAL_BAUD": str(BAUD),
        "SPINO_TEAM_CODE": args.equipe, "SPINO_MODULO3_URL": args.m3, "SPINO_MODULO3_TOKEN": args.token,
    })

    sys.path.insert(0, str(pasta_m2))
    import app.main as m2
    import receiver.serial_receiver as modulo_serial
    from app.config import ARQUIVO_ESTADO
    from app.pipeline import Pipeline
    from protocol.decoder import ProtocolDecoder
    from sender.api_sender import ApiSender
    import requests

    for modulo in (m2, modulo_serial):
        if pasta_m2 not in Path(modulo.__file__).resolve().parents:
            sys.exit(f"ERRO: {modulo.__name__} veio de {modulo.__file__}, não de {pasta_m2}")

    # ---- subclasses com registro ----
    class SerialRegistrada:
        """Repassa a leitura ao pyserial e grava cada linha bruta com o instante de chegada."""

        def __init__(self, real):
            self._real = real

        def readline(self):
            linha = self._real.readline()
            if linha:
                ordem = proxima_ordem()
                t, data_hora = instante()
                ULTIMA["linha"] = ordem
                REGISTROS["linhas"].gravar(
                    ordem=ordem, t_mono_s=t, data_hora=data_hora, n_bytes=len(linha),
                    linha_bruta=linha.decode("ascii", errors="backslashreplace").rstrip("\r\n"))
            return linha

        def close(self):
            self._real.close()

    def abrir_com_registro(porta, baud, timeout):
        import serial
        return SerialRegistrada(serial.Serial(porta, baud, timeout=timeout))

    SerialReceiverOriginal = modulo_serial.SerialReceiver

    class ReceptorRFComRegistro(SerialReceiverOriginal):
        def __init__(self, porta, baud=9600, timeout=0.2, abrir_serial=None, **kwargs):
            super().__init__(porta, baud, timeout, abrir_serial=abrir_com_registro, **kwargs)

    decoder = ProtocolDecoder()

    class PipelineRFComRegistro(Pipeline):
        def __init__(self, *a, **kw):
            self._ultimo_status = None
            super().__init__(*a, **kw)
            self._registrar_estado("inicio")

        def processar_quadro(self, pacote):
            ordem = proxima_ordem()
            t, data_hora = instante()
            ULTIMA["quadro"] = ordem
            try:  # só para registrar o resultado; o Pipeline decodifica de novo, igual
                flag = decoder.decodificar(pacote)["flag"]
                situacao, motivo = "aceito", None
            except ValueError as erro:
                flag, situacao, motivo = None, "rejeitado", str(erro)
            envios = super().processar_quadro(pacote)
            REGISTROS["quadros"].gravar(
                ordem=ordem, t_mono_s=t, data_hora=data_hora, quadro=pacote, decoder=situacao,
                motivo_rejeicao=motivo, envios=" ".join(envios), status_depois=self.state.status,
                peso_max_depois=self.state.peso_max, peso_atual_depois=self.state.peso_atual,
                tempo_depois=self.state.tempo, flag=flag, ordem_linha=ULTIMA["linha"])
            self._registrar_estado("quadro")
            return envios

        def verificar_inatividade(self):
            super().verificar_inatividade()
            self._registrar_estado("inatividade")

        def _registrar_estado(self, origem):
            if self.state.status == self._ultimo_status:
                return
            self._ultimo_status = self.state.status
            t, data_hora = instante()
            REGISTROS["estados"].gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                                        origem=origem, status=self.state.status,
                                        peso_max=self.state.peso_max, peso_atual=self.state.peso_atual,
                                        tempo=self.state.tempo)

    class SessaoHttpComRegistro(requests.Session):
        def request(self, method, url, *a, **kw):
            corpo = kw.get("json") or {}
            ordem = proxima_ordem()
            t0, data_hora = instante()
            dados = {"ordem": ordem, "t_inicio_mono_s": t0, "data_hora": data_hora, "metodo": method,
                     "rota": urlparse(url).path,
                     **{c: corpo.get(c) for c in ("event", "team_code", "elapsed_ms", "load_grams")}}
            try:
                resposta = super().request(method, url, *a, **kw)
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

    class ApiSenderRFComRegistro(ApiSender):
        def __init__(self, url, token=None, session=None):
            super().__init__(url, token, session=session or SessaoHttpComRegistro())

        def enviar(self, dados):
            t, data_hora = instante()
            REGISTROS["envios"].gravar(ordem=proxima_ordem(), t_mono_s=t, data_hora=data_hora,
                                       **{c: dados.get(c) for c in ("event", "team_code", "elapsed_ms",
                                                                     "load_grams")},
                                       ordem_quadro=ULTIMA["quadro"])
            super().enviar(dados)

    # ---- pasta, metadados e registros ----
    respostas = metadados.perguntar("T2RF", PERGUNTAS, {"cenario": args.cenario},
                                    interativo=not args.sem_perguntas)
    pasta = metadados.nova_execucao("T2RF", respostas["cenario"])
    for nome, campos in CAMPOS.items():
        arquivo = "linhas_serial.csv" if nome == "linhas" else f"{nome}.csv"
        REGISTROS[nome] = RegistroCSV(pasta / arquivo, campos)
    meta = {
        "teste": "T2-RF — configuração RF ponta a ponta com o M1 emulado",
        "inicio": metadados.agora_texto(), "fim": None, "condicoes": respostas,
        "m2": {"pasta": str(pasta_m2), "commit": commit, "porta": args.porta, "baud": BAUD,
               "equipe": args.equipe, "url_m3": args.m3},
        "versao_codigo": metadados.versao_codigo(), "sistema": metadados.info_sistema(),
    }
    metadados.salvar(pasta, meta)

    log = open(pasta / "terminal.log", "w", encoding="utf-8")
    sys.stdout = SaidaDuplicada(sys.__stdout__, log)
    sys.stderr = SaidaDuplicada(sys.__stderr__, log)
    print(f"[validação] M2 do commit {str(commit)[:7]} em {pasta_m2}")
    print(f"[validação] Registrando em {pasta}")
    print("[validação] Agora aperte RESET no Uno (M1 emulado). Ctrl+C encerra quando o LED dele ficar aceso.")

    # Substituições só na memória deste processo (o código do M2 não muda).
    modulo_serial.SerialReceiver = ReceptorRFComRegistro
    m2.Pipeline = PipelineRFComRegistro
    m2.ApiSender = ApiSenderRFComRegistro
    signal.signal(signal.SIGTERM, _interromper)

    codigo = 0
    try:
        m2.main()   # trata Ctrl+C: fecha a serial e esvazia a fila de envio
    except Exception:
        import traceback
        traceback.print_exc()
        codigo = 1
    finally:
        for registro in REGISTROS.values():
            registro.fechar()
        if Path(ARQUIVO_ESTADO).exists():
            shutil.copy2(ARQUIVO_ESTADO, pasta / "data_final.json")
        meta["fim"] = metadados.agora_texto()
        meta["linhas_gravadas"] = {nome: r.linhas for nome, r in REGISTROS.items()}
        metadados.salvar(pasta, meta)
        print(f"[validação] Dados desta execução em {pasta}")
        sys.stdout.flush()
        log.close()
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
