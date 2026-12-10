# Roteiro T2-RF — configuração RF ponta a ponta com o M1 emulado

**Objetivo:** mostrar o M2 da configuração RF (commit `50b1ae6`) recebendo, pelo
rádio, os quadros de um M1 que gera os próprios dados. O teste verifica se a
carga máxima transmitida pelo M1 chega igual ao M2 (estado e painel) e ao
Módulo 3 (mock da mesma época).

**Por que um M1 emulado:** o maquinário de ensaio não está disponível. O Uno
não lê sensor: aplica a mesma lógica do firmware do M1 (médias de 2 s, quadro a
cada 500 ms, detecção de colapso, repetição do quadro final) a perfis de carga
fixos. Como os perfis são conhecidos, sabemos exatamente o que cada quadro
deveria conter. O teste avalia o M2 e o enlace, não a medição de carga.

**Montagem:** Uno com `m1_emulado_rf.ino` + transmissor 433 MHz → (ar) → receptor
433 MHz + Mega com `receptor_rf.ino` → USB → Raspberry Pi (M2 do `50b1ae6` + mock + painel).

## Valores esperados (de `python validacao/t2_rf/perfis_m1.py`)

| Perfil | O que a carga faz | Pico do perfil | CM transmitido (esperado no M2 e no M3) | Colapso no tempo do ensaio |
|---|---|---|---|---|
| P1 rampa simples | sobe a 5 kg em 20 s, segura 4 s, cai | 5,00 kg | **5,0 kg** | 28 s |
| P2 alívio parcial | sobe a 8 kg, alivia para 4,5 kg (56%), volta a 10,4 kg, cai | 10,40 kg | **10,4 kg** | 36 s |
| P3 subida rápida | sobe a 15,3 kg em 6 s, cai | 15,30 kg | **15,3 kg** | 12 s |
| P4 queda gradual | sobe a 21 kg e desce aos poucos até 3 kg | 21,00 kg | **20,0 kg** (média de 2 s do M1) | 26 s |
| P5 carga alta | sobe a 45,67 kg em 30 s, cai | 45,67 kg | **45,7 kg** | 36 s |

Uma execução completa (5 perfis) leva cerca de **3 min 30 s**.

## Checklist de cada execução

| # | Passo | Resultado esperado (pelo código) | OK? |
|---|---|---|---|
| 1 | Terminal 1: `python validacao/t2_rf/mock_m3_rf_registrado.py` | `🧪 Mock do Módulo 3 (commit 50b1ae6) em http://localhost:8000/api/v1/sensors/capture` | ☐ |
| 2 | Terminal 2: `python validacao/t2_rf/executar_m2_rf_registrado.py --cenario RF_D6_r1` e responder às perguntas | `🔌 Receptor serial conectado em /dev/ttyACM0 (9600 baud)` e `Sistema iniciado. Aguardando quadros do Módulo 1...` | ☐ |
| 3 | (Opcional) Terminal 3: painel do `50b1ae6` | painel abre em `http://localhost:8501` com status IDLE | ☐ |
| 4 | Apertar RESET no Uno (na distância do teste) | LED do Uno pisca rápido 5 s; depois alterna a cada quadro | ☐ |
| 5 | Primeiro quadro chega | `▶️  Novo ensaio — equipe MOCK001` e linhas `t=   0s  carga= ... RUNNING started` | ☐ |
| 6 | Fim de cada perfil | `💥 Colapso detectado — carga máxima X kg` cerca de 2 s depois da queda (firmware da época: flag sempre 1, regra "tempo parado"); no mock: `RUPTURA REGISTRADA: X kg` | ☐ ☐ ☐ ☐ ☐ |
| 7 | Entre perfis | ~8 s com o quadro final repetido e ~5 s de silêncio (INICIO + TARA); depois `▶️  Novo ensaio` | ☐ |
| 8 | LED do Uno aceso fixo | fim da transmissão. **Ctrl+C no terminal 2** → `[validação] Dados desta execução em ...` | ☐ |
| 9 | **Ctrl+C no terminal 1** (o mock) | `[validação] Dados do mock em ...` — **reinicie o mock antes da próxima execução** | ☐ |
| 10 | Foto/print do painel e anotação na folha de campo | — | ☐ |

**Por que reiniciar o mock a cada execução:** o mock da época registra como
carga de ruptura o **maior valor já recebido da equipe**, inclusive de ensaios
anteriores. Por isso os perfis vão do menor pico (P1) para o maior (P5), e cada
execução começa com o mock vazio.

## O que pode acontecer com perdas no rádio (registrar, não corrigir)

* Quadros perdidos no meio do perfil: os valores seguem certos, só há menos amostras.
* Se todos os quadros de colapso de um perfil se perderem, o M2 não envia
  `completed` e, no perfil seguinte, imprime
  `⚠️  Tempo do ensaio voltou sem colapso — Arduino reiniciado? Iniciando novo ensaio.`
* Se os quadros com a carga máxima se perderem, o M3 pode registrar menos que o CM.

## Variações opcionais

* **Firmware corrigido:** mude `FIRMWARE_CORRIGIDO` para `true` no topo do
  `m1_emulado_rf.ino` **e** em `perfis_m1.py`, grave no Uno e responda `sim` na
  pergunta correspondente. Esperado: o M2 detecta o colapso no primeiro quadro
  de colapso (flag 1 depois de ter visto flag 0), sem os ~2 s de espera.
* **Distância maior:** repetir a 12 m (ou no cenário com obstáculos do T1) para
  ver o efeito das perdas no resultado ponta a ponta.

## Análise

```bash
python validacao/t2_rf/analisar_t2_rf.py
```

Gera `validacao/resumos/T2RF/RESUMO_T2RF.md`, com uma linha por perfil: quadros
transmitidos e recebidos, CM esperado, carga máxima no M2, maior carga enviada,
carga registrada no mock, atraso da detecção e tempo até a resposta do mock.
