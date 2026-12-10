"""T2-RF — Quadros que o M1 emulado (m1_emulado_rf.ino) transmite.

O Arduino Uno do M1 emulado NÃO lê células de carga: ele gera a carga a partir
de perfis fixos (rampas, alívio, queda) e aplica a mesma lógica do firmware do
Módulo 1 da configuração RF, descrita no simulador do commit 50b1ae6
(receiver/simulated_receiver.py):

* INICIO (3 s) e TARANDO (2 s): sem transmissão;
* MONITORANDO: 10 leituras/s; a carga atual (CA) é a média de janelas de 2 s
  (20 leituras); a carga máxima (CM) é a maior dessas médias; um quadro a cada
  500 ms e um quadro imediato logo após a tara;
* COLAPSO: quando uma janela fecha com CA <= 20% de CM e CM >= 2 kg; quadro
  imediato e repetição do quadro final, com o tempo congelado, por 8 s
  (o "REINICIAR" do operador); depois volta a INICIO e passa ao próximo perfil.

Tudo é feito com números inteiros (gramas e "tiques" de 100 ms), por isso
este arquivo calcula exatamente os mesmos quadros que o Arduino. Executar
sozinho mostra o resumo de cada perfil:

    python validacao/t2_rf/perfis_m1.py
"""

import sys
from pathlib import Path

# Regra de checksum e delimitadores do próprio M2 (cópia do commit 50b1ae6)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "t1_rf" / "m2_rf_50b1ae6"))
from protocol.decoder import calcular_checksum  # noqa: E402

# ---------------------------------------------------------------------------
# PARÂMETROS — devem ser IGUAIS aos do topo de m1_emulado_rf/m1_emulado_rf.ino
# ---------------------------------------------------------------------------
FIRMWARE_CORRIGIDO = False   # False: flag 1 durante todo o ensaio (firmware da época)
                             # True : flag 0 no ensaio e 1 só no colapso
TIQUE_MS = 100               # uma leitura de carga a cada 100 ms
TIQUES_JANELA = 20           # média em janelas de 2 s
TIQUES_QUADRO = 5            # um quadro a cada 500 ms
TIQUES_COLAPSO = 80          # repete o quadro final por 8 s
TIQUES_INICIO = 30           # 3 s na tela inicial (sem transmissão)
TIQUES_TARA = 20             # 2 s de tara (sem transmissão)
ESPERA_INICIAL_MS = 5000     # depois de ligar/RESET, antes do primeiro perfil
PESO_MINIMO_COLAPSO_G = 2000
FRACAO_COLAPSO_PCT = 20

# Perfis: lista de segmentos (duração em tiques, carga inicial g, carga final g).
# Depois do último segmento a carga fica parada no último valor.
# Os picos crescem de um perfil para o outro (veja o guia: o mock do M3 da
# época registra o maior valor já recebido da equipe).
PERFIS = [
    ("P1 rampa simples",   [(200, 0, 5000), (40, 5000, 5000), (30, 5000, 300)]),
    ("P2 alivio parcial",  [(160, 0, 8000), (20, 8000, 4500), (40, 4500, 4500),
                            (80, 4500, 10400), (20, 10400, 10400), (20, 10400, 500)]),
    ("P3 subida rapida",   [(60, 0, 15300), (20, 15300, 15300), (10, 15300, 200)]),
    ("P4 queda gradual",   [(200, 0, 21000), (40, 21000, 3000)]),
    ("P5 carga alta",      [(300, 0, 45670), (20, 45670, 45670), (10, 45670, 600)]),
]


def div_trunc(a, b):
    """Divisão inteira que trunca em direção ao zero, como em C/C++."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b > 0) else -q


def carga_g(segmentos, tique):
    """Carga (g) no tique n (n = 1, 2, ...), por interpolação linear inteira."""
    inicio = 0
    for duracao, g0, g1 in segmentos:
        if tique <= inicio + duracao:
            return g0 + div_trunc((g1 - g0) * (tique - inicio), duracao)
        inicio += duracao
    return segmentos[-1][2]


def campo(g):
    """Gramas -> campo de 4 dígitos em kg x 10, arredondado (como pesoParaCampo)."""
    return min(max(div_trunc(g + 50, 100), 0), 9999)


def montar(cm_g, ca_g, tem, flag):
    corpo = f"{0:03d}{campo(cm_g):04d}{campo(ca_g):04d}{0:03d}{min(tem, 9999):04d}{flag:1d}"
    return f"***{corpo}{calcular_checksum(corpo)}###"


def simular_perfil(segmentos, corrigido=FIRMWARE_CORRIGIDO):
    """Devolve (quadros, resumo) de um ensaio; quadros = [(tique, estado, quadro)]."""
    quadros = []
    cm = ca = 0
    soma = 0
    flag_ensaio = 0 if corrigido else 1
    quadros.append((0, "MONITORANDO", montar(cm, ca, 0, flag_ensaio)))  # imediato após a tara
    tique = 0
    while True:
        tique += 1
        soma += carga_g(segmentos, tique)
        if tique % TIQUES_JANELA == 0:
            ca = div_trunc(soma + TIQUES_JANELA // 2, TIQUES_JANELA)
            soma = 0
            cm = max(cm, ca)
            if cm >= PESO_MINIMO_COLAPSO_G and ca * 100 <= cm * FRACAO_COLAPSO_PCT:
                tem = tique // 10
                final = montar(cm, ca, tem, 1)
                quadros.append((tique, "COLAPSO", final))
                for k in range(TIQUES_QUADRO, TIQUES_COLAPSO + 1, TIQUES_QUADRO):
                    quadros.append((tique + k, "COLAPSO", final))
                return quadros, {"cm_final_g": cm, "ca_final_g": ca, "tem_colapso_s": tem,
                                 "tique_colapso": tique, "quadro_final": final}
        if tique % TIQUES_QUADRO == 0:
            quadros.append((tique, "MONITORANDO", montar(cm, ca, tique // 10, flag_ensaio)))
        if tique > 100000:
            raise RuntimeError("perfil sem colapso")


def ensaios_esperados(corrigido=FIRMWARE_CORRIGIDO):
    """Lista com um dicionário por perfil (quadros e resumo)."""
    lista = []
    for numero, (nome, segmentos) in enumerate(PERFIS, start=1):
        quadros, resumo = simular_perfil(segmentos, corrigido)
        lista.append({"perfil": numero, "nome": nome, "quadros": quadros, **resumo,
                      "pico_perfil_g": max(max(g0, g1) for _, g0, g1 in segmentos)})
    return lista


def duracao_total_s():
    total = ESPERA_INICIAL_MS / 1000
    for e in ensaios_esperados():
        total += (TIQUES_INICIO + TIQUES_TARA + e["tique_colapso"] + TIQUES_COLAPSO) * TIQUE_MS / 1000
    return total


if __name__ == "__main__":
    print(f"Firmware emulado: {'corrigido (flag 0/1)' if FIRMWARE_CORRIGIDO else 'da época (flag sempre 1)'}")
    for e in ensaios_esperados():
        print(f"{e['nome']:20s} pico do perfil {e['pico_perfil_g'] / 1000:6.2f} kg | "
              f"CM final {campo(e['cm_final_g']) / 10:5.1f} kg | colapso em {e['tem_colapso_s']:3d} s | "
              f"{len(e['quadros']):3d} quadros | final {e['quadro_final']}")
    print(f"Duração de uma execução completa: {duracao_total_s():.0f} s")
