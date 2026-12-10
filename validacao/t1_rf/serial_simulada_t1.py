"""Porta serial SIMULADA do Mega receptor, só para treinar e testar o T1 sem rádio.

    python validacao/t1_rf/coletar_t1.py --simular 0.10 --sem-perguntas

Imita o que o Arduino Mega com o receptor_rf.ino escreve na USB:

* ~1,6 s depois de abrir a porta (o Mega reinicia): "Receptor SPINO pronto";
* depois de ESPERA_OPERADOR_S (tempo de apertar RESET no Uno) + 5 s de espera
  do transmissor: os quadros de gerador_t1, um a cada INTERVALO_MS;
* cada quadro é perdido com a probabilidade informada (semente fixa).

Os dados de uma execução simulada NÃO são dados do teste: o metadados.json
registra "simulacao" para que a análise os separe.
"""

import random
import time

import gerador_t1

ESPERA_REINICIO_MEGA_S = 1.6
ESPERA_OPERADOR_S = 3.0
ESPERA_TRANSMISSOR_S = 5.0  # ESPERA_INICIAL_MS do transmissor_t1.ino
SEMENTE_PERDAS = 1


class SerialSimulada:
    def __init__(self, perda=0.0, velocidade=1.0, timeout=0.2):
        self.timeout = timeout
        self._velocidade = velocidade
        self._sorteio = random.Random(SEMENTE_PERDAS)
        self._inicio = time.monotonic()
        quadros = gerador_t1.quadros_esperados()
        intervalo = gerador_t1.INTERVALO_MS / 1000
        primeiro = ESPERA_REINICIO_MEGA_S + ESPERA_OPERADOR_S + ESPERA_TRANSMISSOR_S
        # Lista de (instante relativo, linha) que o Mega escreveria
        self._agenda = [(ESPERA_REINICIO_MEGA_S, b"Receptor SPINO pronto\r\n")]
        for n, q in quadros.items():
            if self._sorteio.random() >= perda:
                instante = primeiro + (n - 1) * intervalo + 0.25  # fim do tempo de ar
                self._agenda.append((instante, q["quadro"].encode() + b"\r\n"))

    def readline(self):
        """Como o pyserial: devolve a próxima linha ou b"" após o timeout."""
        agora = (time.monotonic() - self._inicio) * self._velocidade
        if not self._agenda:
            time.sleep(self.timeout)
            return b""
        instante, linha = self._agenda[0]
        espera = (instante - agora) / self._velocidade
        if espera > self.timeout:
            time.sleep(self.timeout)
            return b""
        if espera > 0:
            time.sleep(espera)
        self._agenda.pop(0)
        return linha

    def close(self):
        pass
