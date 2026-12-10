"""T1 — Coleta no Raspberry Pi: grava cada linha que o Mega receptor envia.

Cadeia testada (configuração RF do M2, código do commit 50b1ae6):

    Uno (transmissor_t1.ino) ──433 MHz──► Mega (receptor_rf.ino) ──USB 9600──►
    SerialReceiver.receber()  ──►  ProtocolDecoder.decodificar()

O SerialReceiver e o ProtocolDecoder são os do M2 (cópia sem alteração, em
m2_rf_50b1ae6/). Para registrar cada linha sem mexer neles, este script
entrega ao SerialReceiver uma porta serial "embrulhada" (AberturaComRegistro):
ela repassa a leitura ao pyserial e guarda o texto e o instante de chegada.

Para cada linha recebida, grava em linhas.csv:
  * instante de chegada e o texto bruto;
  * se o SerialReceiver a reconheceu como quadro (filtro do M2);
  * se o ProtocolDecoder aceitou o quadro ou, se rejeitou, o motivo;
  * os campos devolvidos pelo decoder.

Uso (no Pi, dentro da pasta do repositório):

    python3 validacao/t1_rf/coletar_t1.py --cenario D6 --distancia 6 --repeticao 1

Treino sem rádio (porta simulada, 10% de perda):

    python3 validacao/t1_rf/coletar_t1.py --simular 0.10
"""

import argparse
import sys
import time
from pathlib import Path

PASTA_T1 = Path(__file__).resolve().parent
PASTA_COPIA = PASTA_T1 / "m2_rf_50b1ae6"
sys.path.insert(0, str(PASTA_T1.parent))   # validacao/ (pacote comum)
sys.path.insert(0, str(PASTA_COPIA))       # código do M2 do commit 50b1ae6

import gerador_t1  # noqa: E402  (também coloca a cópia do 50b1ae6 no caminho)
from comum import metadados  # noqa: E402
from comum.registro import RegistroCSV, instante, proxima_ordem  # noqa: E402
from protocol import decoder as modulo_decoder  # noqa: E402
from receiver import serial_receiver as modulo_receptor  # noqa: E402

# ---------------------------------------------------------------------------
# PARÂMETROS
# ---------------------------------------------------------------------------
PORTA_PADRAO = "/dev/ttyACM0"   # Mega original; clones com CH340: /dev/ttyUSB0
BAUD = 9600                     # receptor_rf.ino: Serial.begin(9600)
MARGEM_FIM_S = 5.0              # espera após o fim previsto da transmissão
TEMPO_MAXIMO_S = 15 * 60        # segurança: encerra mesmo sem nenhum quadro
AVISO_SEM_QUADROS_S = 30.0      # repete o lembrete enquanto nada chega

CAMPOS_CSV = [
    "ordem", "t_mono_s", "t_rel_s", "data_hora", "n_bytes", "linha_bruta",
    "filtro_serial", "quadro", "decoder", "motivo_rejeicao",
    "dec_bateria", "dec_peso_max", "dec_peso_atual", "dec_angulo", "dec_tempo", "dec_flag",
]

PERGUNTAS = [
    ("cenario", "Cenário (rótulo: D1, D6, D12, EXT...)", "D1"),
    ("distancia_m", "Distância entre as antenas (m)", "1"),
    ("repeticao", "Repetição (1, 2 ou 3)", "1"),
    ("local", "Local", "Laboratório"),
    ("linha_de_visada", "Há linha de visada entre TX e RX? (sim/não)", "sim"),
    ("obstaculos", "Obstáculos no caminho", "nenhum"),
    ("antena_tx", "Antena do transmissor (ex.: fio 17,3 cm / sem antena)", "fio 17,3 cm"),
    ("antena_rx", "Antena do receptor", "fio 17,3 cm"),
    ("orientacao_antenas", "Orientação das antenas", "ambas verticais"),
    ("altura_tx_m", "Altura do transmissor em relação ao chão (m)", "0,8"),
    ("altura_rx_m", "Altura do receptor em relação ao chão (m)", "0,8"),
    ("alimentacao_tx", "Alimentação do Uno transmissor", "power bank 5 V pela USB"),
    ("vcc_modulo_tx", "Tensão no VCC do módulo transmissor", "5 V (pino 5V do Uno)"),
    ("alimentacao_rx", "Alimentação do Mega receptor", "USB do Raspberry Pi"),
    ("modulo_tx", "Módulo transmissor (modelo impresso na placa)", "433 MHz genérico"),
    ("modulo_rx", "Módulo receptor (modelo impresso na placa)", "433 MHz genérico"),
    ("interferencias", "Outras fontes de rádio por perto", "Wi-Fi do laboratório"),
    ("operador", "Operador", ""),
    ("observacoes", "Observações", ""),
]


class AberturaComRegistro:
    """Substitui a função que o SerialReceiver usa para abrir a porta.

    Devolve um objeto com readline() e close(), como o pyserial, que guarda
    a última linha lida e o instante de chegada (sem alterar a linha).
    """

    def __init__(self, simulacao=None):
        self.simulacao = simulacao   # None = porta real (pyserial)
        self.serial = None
        self.aberturas = 0
        self.ultima = None           # (bytes, t_mono_s, data_hora)

    def __call__(self, porta, baud, timeout):
        if self.simulacao is not None:
            real = self.simulacao
        else:
            import serial  # pyserial
            real = serial.Serial(porta, baud, timeout=timeout)
        self.serial = _SerialRegistrada(real, self)
        self.aberturas += 1
        return self.serial


class _SerialRegistrada:
    def __init__(self, real, abertura):
        self._real = real
        self._abertura = abertura

    def readline(self):
        linha = self._real.readline()
        if linha:
            self._abertura.ultima = (linha, *instante())
        return linha

    def close(self):
        self._real.close()


def argumentos():
    p = argparse.ArgumentParser(description="T1 — coleta do enlace RF no Raspberry Pi")
    p.add_argument("--porta", default=PORTA_PADRAO, help=f"porta do Mega (padrão {PORTA_PADRAO})")
    p.add_argument("--cenario", help="rótulo do cenário (ex.: D6)")
    p.add_argument("--distancia", help="distância entre as antenas em metros")
    p.add_argument("--repeticao", help="número da repetição")
    p.add_argument("--sem-perguntas", action="store_true",
                   help="não pergunta as condições; repete as da execução anterior")
    p.add_argument("--simular", type=float, metavar="PERDA",
                   help="treino sem rádio: porta simulada com essa fração de perdas (ex.: 0.1)")
    p.add_argument("--simular-velocidade", type=float, default=1.0, help=argparse.SUPPRESS)
    return p.parse_args()


def main():
    args = argumentos()

    # Garante que o decoder e o receptor usados são a cópia do commit 50b1ae6.
    for modulo in (modulo_decoder, modulo_receptor):
        if PASTA_COPIA not in Path(modulo.__file__).resolve().parents:
            sys.exit(f"ERRO: {modulo.__name__} não veio de {PASTA_COPIA}: {modulo.__file__}")

    simulacao = None
    if args.simular is not None:
        from serial_simulada_t1 import SerialSimulada
        simulacao = SerialSimulada(perda=args.simular, velocidade=args.simular_velocidade)
        print(f"🧪 MODO SIMULADO — porta falsa com {args.simular:.0%} de perda (não é dado de teste)")

    respostas = metadados.perguntar(
        "T1", PERGUNTAS,
        {"cenario": args.cenario, "distancia_m": args.distancia, "repeticao": args.repeticao},
        interativo=not args.sem_perguntas,
    )
    rotulo = f"{respostas['cenario']}_r{respostas['repeticao']}"
    if simulacao is not None:
        rotulo = "SIMULADO_" + rotulo
    pasta = metadados.nova_execucao("T1", rotulo)

    meta = {
        "teste": "T1 — enlace RF com o quadro do protocolo",
        "simulacao": None if simulacao is None else {"perda": args.simular,
                                                     "velocidade": args.simular_velocidade},
        "inicio": metadados.agora_texto(),
        "fim": None,
        "condicoes": respostas,
        "parametros": {
            "semente": gerador_t1.SEMENTE,
            "total_quadros": gerador_t1.TOTAL_QUADROS,
            "intervalo_ms": gerador_t1.INTERVALO_MS,
            "bat_fixo": gerador_t1.BAT_FIXO,
            "def_fixo": gerador_t1.DEF_FIXO,
            "taxa_bps": gerador_t1.TAXA_BPS,
            "tempo_de_ar_calculado_ms": gerador_t1.tempo_de_ar_ms(),
            "porta": args.porta,
            "baud": BAUD,
            "margem_fim_s": MARGEM_FIM_S,
        },
        "codigo_m2": "SerialReceiver e ProtocolDecoder do commit 50b1ae6 (validacao/t1_rf/m2_rf_50b1ae6)",
        "versao_codigo": metadados.versao_codigo(),
        "sistema": metadados.info_sistema(),
    }
    metadados.salvar(pasta, meta)

    abertura = AberturaComRegistro(simulacao)
    receptor = modulo_receptor.SerialReceiver(args.porta, BAUD, abrir_serial=abertura)
    if abertura.serial is None:
        print("\nNão consegui abrir a porta. Confira o cabo, o nome da porta (ls /dev/ttyACM* /dev/ttyUSB*)")
        print("e se o usuário está no grupo dialout. Nada foi gravado como dado de teste.")
        meta["fim"] = metadados.agora_texto()
        meta["motivo_fim"] = "porta não abriu"
        metadados.salvar(pasta, meta)
        return 1

    decoder = modulo_decoder.ProtocolDecoder()
    registro = RegistroCSV(pasta / "linhas.csv", CAMPOS_CSV)
    intervalo_s = gerador_t1.INTERVALO_MS / 1000 / args.simular_velocidade
    total = gerador_t1.TOTAL_QUADROS

    t_inicio = time.monotonic()
    fim_previsto = None        # instante previsto do último quadro
    ultimo_aviso = t_inicio
    contagem = {"linhas": 0, "aceitos": 0, "rejeitados": 0, "descartadas": 0}
    sequencias = set()
    motivo_fim = None

    print(f"\nGravando em {pasta}")
    print("Aguardando o Arduino Mega reiniciar (abre a porta = reinício)...")

    try:
        while True:
            abertura.ultima = None
            quadro = receptor.receber()
            chegada = abertura.ultima
            agora = time.monotonic()

            if chegada is None:
                if abertura.serial is None:
                    time.sleep(0.1)  # porta caiu: o SerialReceiver tenta reabrir
                if fim_previsto is not None and agora > fim_previsto + MARGEM_FIM_S:
                    motivo_fim = "fim previsto da transmissão"
                    break
                if fim_previsto is None and agora - ultimo_aviso >= AVISO_SEM_QUADROS_S:
                    ultimo_aviso = agora
                    print(f"   ... {agora - t_inicio:.0f} s sem quadros. O Uno foi ligado/resetado? (Ctrl+C encerra)")
                if agora - t_inicio > TEMPO_MAXIMO_S:
                    motivo_fim = "tempo máximo"
                    break
                continue

            linha_bytes, t_mono, data_hora = chegada
            texto = linha_bytes.decode("ascii", errors="backslashreplace").rstrip("\r\n")
            contagem["linhas"] += 1
            dados = {
                "ordem": proxima_ordem(), "t_mono_s": t_mono,
                "t_rel_s": round(t_mono - t_inicio, 6), "data_hora": data_hora,
                "n_bytes": len(linha_bytes), "linha_bruta": texto,
            }

            if quadro is None:
                dados["filtro_serial"] = "descartada"
                contagem["descartadas"] += 1
                if "pronto" in texto.lower():
                    print("✅ Receptor pronto. Agora ligue ou aperte RESET no Uno transmissor.")
                else:
                    print(f"   linha ignorada pelo SerialReceiver: {texto!r}")
            else:
                dados["filtro_serial"] = "quadro"
                dados["quadro"] = quadro
                try:
                    campos = decoder.decodificar(quadro)
                except ValueError as erro:
                    dados["decoder"] = "rejeitado"
                    dados["motivo_rejeicao"] = str(erro)
                    contagem["rejeitados"] += 1
                    print(f"[{dados['t_rel_s']:7.1f} s] REJEITADO: {erro}")
                else:
                    dados["decoder"] = "aceito"
                    for chave, valor in campos.items():
                        dados[f"dec_{chave}"] = valor
                    contagem["aceitos"] += 1
                    seq = campos["tempo"]
                    sequencias.add(seq)
                    print(f"[{dados['t_rel_s']:7.1f} s] seq={seq:4d} aceito   "
                          f"(recebidos {len(sequencias)} de {total})")
                    if 1 <= seq <= total and fim_previsto is None:
                        # Estima quando o último quadro sai, a partir do primeiro recebido.
                        fim_previsto = t_mono + (total - seq) * intervalo_s
                    if seq == total:
                        fim_previsto = min(fim_previsto, t_mono)

            registro.gravar(**dados)

    except KeyboardInterrupt:
        motivo_fim = "interrompido pelo operador (Ctrl+C)"
    finally:
        receptor.cleanup()
        registro.fechar()

    meta["fim"] = metadados.agora_texto()
    meta["motivo_fim"] = motivo_fim
    meta["contagem_bruta"] = {**contagem, "sequencias_distintas": len(sequencias),
                              "reaberturas_da_porta": abertura.aberturas - 1}
    metadados.salvar(pasta, meta)

    print(f"\nEncerrado: {motivo_fim}.")
    print(f"Linhas: {contagem['linhas']} | aceitos: {contagem['aceitos']} | "
          f"rejeitados: {contagem['rejeitados']} | ignoradas: {contagem['descartadas']} | "
          f"sequências distintas: {len(sequencias)} de {total}")
    print(f"Dados em: {pasta}")
    print("Depois de todas as repetições: python3 validacao/t1_rf/analisar_t1.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
