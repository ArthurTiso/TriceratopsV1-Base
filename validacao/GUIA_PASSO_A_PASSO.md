# Guia passo a passo — testes de validação do Módulo 2 (Spino)

Este guia leva você do zero até os arquivos de resultado de cada teste. Siga
na ordem. Os comandos ficam em caixas: copie e cole um de cada vez.

* **Notebook (Windows):** comandos no **PowerShell** (menu Iniciar → "PowerShell").
* **Raspberry Pi:** comandos no **Terminal** (ícone de tela preta na barra superior).

---

## 0. Visão geral

### Por que o Módulo 1 é emulado

O maquinário de ensaio (células de carga + HX711) não está disponível. Por isso
um Arduino faz o papel do M1: gera dados de carga fictícios, mas com **a mesma
lógica e o mesmo protocolo** do firmware real. Os testes continuam válidos
porque o alvo é o **M2** (recepção, decodificação, ciclo do ensaio, painel e
envio ao M3) e o enlace de rádio, não a medição de carga (assunto do TCC do Kauan).

| Teste | Montagem | Duração aproximada |
|---|---|---|
| **T1** — enlace RF (essencial) | Uno + transmissor → ar → receptor + Mega → USB → Pi | ~1 h (9 a 12 execuções de 2,5 min + mudanças de posição) |
| **T2-RF** — RF ponta a ponta (essencial) | Uno com o M1 emulado → ar → Mega → Pi (M2 do `50b1ae6` + painel + mock) | ~30 min (3 execuções de 3,5 min) |
| **T2-USB** — versão final ponta a ponta (recomendado) | Arduino com o M1 emulado → USB → notebook (M2 final + painel + mock) | ~45 min (cenários S1 a S5) |
| **T3** — cobertura dos testes (barato) | notebook | 5 min (3 execuções) |
| **T4** — desempenho, 1 h contínua (opcional) | notebook e/ou Pi, só software | 1 h por máquina |

### Por que o T2-RF usa o M2 do commit `50b1ae6`

O M2 da versão final (branch `modulo2-notebook-usb`) só conversa com o M1 pela
USB: ele lê linhas `AMOSTRA_KG=…` a 115200 baud e envia `t` de volta para
tarar. Pelo rádio não existe canal de volta e o formato é o quadro de 27
caracteres. Por isso a cadeia **rádio → Arduino receptor → Raspberry Pi** só
funciona com o M2 da configuração RF, que está no commit `50b1ae6`. A versão
final é testada ponta a ponta no **T2-USB**.

### Ordem sugerida

1. Preparar o notebook (seção 2) e o Pi (seção 3).
2. Montar e gravar os Arduinos (seções 4 e 5).
3. **T3** (2 min, confirma que o ambiente do notebook está certo).
4. **T1** no laboratório.
5. **T2-RF** no laboratório (mesma montagem do T1, só troca o sketch do Uno).
6. **T2-USB** no notebook.
7. **T4**, se houver tempo.
8. Empacotar e enviar os resultados (seção 13).

---

## 1. Materiais

### Para todos os testes
* Notebook com Windows e acesso à internet (para instalar os programas).
* Este repositório, branch `validacao-tcc`.
* Folha de anotações impressa (`validacao/FOLHA_DE_CAMPO.pdf`) e caneta.
* Celular para fotos.

### T1 e T2-RF (rádio)
| Item | Qtd. | Observação |
|---|---|---|
| Arduino Uno | 1 | transmissor (T1) e M1 emulado (T2-RF): o mesmo Uno, regravado |
| Arduino Mega 2560 | 1 | receptor, com o `receptor_rf.ino` |
| Par de módulos RF 433 MHz (transmissor + receptor) | 1 | o transmissor tem 3 pinos; o receptor, 4 |
| Fio rígido para antena (ex.: um fio de cabo de rede) | 2 × 17,3 cm | seção 4.5 |
| Jumpers macho-fêmea | 6 | 3 para cada módulo |
| Raspberry Pi 3B+ com fonte, cartão SD (Raspberry Pi OS 64 bits), monitor, teclado e mouse | 1 | |
| Cabo USB A–B (impressora) para o Mega | 1 | Mega ↔ Pi |
| Cabo USB A–B para o Uno + power bank (ou bateria) | 1 | o Uno fica longe do Pi |
| Trena (pelo menos 12 m) e fita crepe para marcar o chão | 1 | |
| Duas cadeiras ou bancos da mesma altura | 2 | TX e RX na mesma altura |
| Ferro de solda e estanho | — | para a antena (recomendado) |

### T2-USB
| Item | Qtd. |
|---|---|
| Arduino Uno **ou** Mega (qualquer um dos dois acima) | 1 |
| Cabo USB do Arduino | 1 |

### T3 e T4
Só o notebook (e o Pi, se fizer o T4 nele).

---

## 2. Preparar o notebook (Windows)

### 2.1 Python
1. Acesse https://www.python.org/downloads/ e baixe o **Python 3.12** (ou mais novo).
2. Execute o instalador e **marque "Add python.exe to PATH"** antes de clicar em *Install Now*.
3. Abra um PowerShell novo e confira:

```powershell
py --version
```

Deve aparecer `Python 3.12.x` (ou mais novo).

### 2.2 Git
1. Baixe em https://git-scm.com/download/win e instale com as opções padrão.
2. Feche e abra o PowerShell e confira:

```powershell
git --version
```

### 2.3 Clonar o repositório e trocar de branch

```powershell
cd $HOME\Documents
```

```powershell
git clone https://github.com/ArthurTiso/TriceratopsV1-Base.git
```

```powershell
cd TriceratopsV1-Base
```

```powershell
git checkout validacao-tcc
```

Confira se a pasta `validacao` apareceu:

```powershell
dir validacao
```

> **Se você recebeu o .zip em vez de usar o Git:** faça o clone acima, rode
> `git checkout modulo2-notebook-usb` e extraia o .zip **dentro** da pasta
> `TriceratopsV1-Base`, de modo que `validacao\` fique ao lado de `app\`, `core\` etc.

### 2.4 Ambiente virtual e dependências

```powershell
py -m venv .venv
```

```powershell
.venv\Scripts\Activate.ps1
```

Se aparecer um erro vermelho sobre "execução de scripts foi desabilitada", rode
uma vez o comando abaixo, responda `S` e ative de novo:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

Com o ambiente ativo, o começo da linha mostra `(.venv)`. Instale tudo:

```powershell
python -m pip install -r requirements.txt -r validacao\requirements-validacao.txt
```

> **Sempre que abrir um PowerShell novo** para os testes: `cd` até a pasta do
> repositório e rode `.venv\Scripts\Activate.ps1`.

### 2.5 Arduino IDE e bibliotecas
1. Baixe a **Arduino IDE 2** em https://www.arduino.cc/en/software e instale (aceite a instalação dos drivers).
2. Abra a IDE → **Ferramentas → Gerenciar Bibliotecas** (ou Ctrl+Shift+I).
3. Busque **RadioHead** (autor Mike McCauley) e clique em **Instalar**.
   * Se não aparecer na busca: baixe o .zip em
     https://www.airspayce.com/mikem/arduino/RadioHead/ e use
     **Sketch → Incluir biblioteca → Adicionar biblioteca .ZIP**.
   * Os sketches foram compilados com a RadioHead 1.112; versões mais novas mantêm o `RH_ASK`.
4. A biblioteca do HX711 **não é necessária** nestes testes (o M1 é emulado). Se um
   dia usar a balança real, instale a **HX711 Arduino Library** (Bogdan Necula):
   o firmware `modulo1_balanca_usb` compila com ela e com a de Rob Tillaart.
5. Clones de Arduino com o chip **CH340** podem precisar do driver CH340 (procure
   "CH340 driver Windows" no site do fabricante WCH).

### 2.6 Conferência rápida

```powershell
python -m unittest discover -s tests
```

Esperado no final: `Ran 88 tests in ...` e `OK`.

```powershell
python validacao\t1_rf\verificar_copia_50b1ae6.py
```

Esperado: quatro linhas `idêntico   igual ao git` e `Cópia íntegra.`

---

## 3. Preparar o Raspberry Pi 3B+

O Pi já tem o Raspberry Pi OS 64 bits. Ligue monitor, teclado e mouse, conecte
à internet (Wi-Fi ou cabo) e abra o **Terminal**.

### 3.1 Data, hora e atualização
O Pi **não tem relógio interno**: sem internet, a data pode estar errada, e ela vai
para os metadados. Confira:

```bash
date
```

Se estiver errada e não houver internet, acerte à mão (exemplo):

```bash
sudo date -s "2026-12-11 14:30:00"
```

Atualize o sistema e instale os pacotes:

```bash
sudo apt update
```

```bash
sudo apt full-upgrade -y
```

```bash
sudo apt install -y git python3-venv python3-serial
```

### 3.2 Os dois clones do repositório
Um clone na branch de validação (scripts) e outro no commit `50b1ae6` (o M2 da
configuração RF, usado no T2-RF):

```bash
cd ~
```

```bash
git clone https://github.com/ArthurTiso/TriceratopsV1-Base.git
```

```bash
git -C ~/TriceratopsV1-Base checkout validacao-tcc
```

```bash
git clone https://github.com/ArthurTiso/TriceratopsV1-Base.git ~/spino-rf-50b1ae6
```

```bash
git -C ~/spino-rf-50b1ae6 checkout 50b1ae6
```

A mensagem "You are in 'detached HEAD' state" é normal. O nome
`~/spino-rf-50b1ae6` é o que os scripts procuram por padrão.

### 3.3 Ambiente virtual (um só, serve para as duas versões)

```bash
python3 -m venv ~/venv-spino
```

```bash
source ~/venv-spino/bin/activate
```

```bash
pip install -r ~/TriceratopsV1-Base/requirements.txt -r ~/TriceratopsV1-Base/validacao/requirements-validacao.txt
```

A instalação do Streamlit no Pi 3B+ leva alguns minutos. **Sempre que abrir um
terminal novo** para os testes:

```bash
source ~/venv-spino/bin/activate && cd ~/TriceratopsV1-Base
```

### 3.4 Permissão da porta serial
O usuário precisa estar no grupo `dialout`:

```bash
groups
```

Se `dialout` não aparecer na lista:

```bash
sudo usermod -aG dialout $USER
```

Depois **saia da sessão e entre de novo** (ou reinicie o Pi).

### 3.5 SSH e cópia de arquivos (SCP) — para levar os resultados ao notebook
1. Ative o SSH: menu → **Preferências → Configuração do Raspberry Pi → Interfaces → SSH: Ativado** (ou `sudo raspi-config` → *Interface Options* → *SSH*).
2. Descubra o endereço IP do Pi:

```bash
hostname -I
```

3. No notebook (PowerShell, na mesma rede), teste o acesso. Troque `usuario` pelo
   seu usuário do Pi e `192.168.0.50` pelo IP do passo 2:

```powershell
ssh usuario@192.168.0.50
```

4. Para copiar um arquivo do Pi para a pasta atual do notebook (exemplo com o
   .zip de resultados da seção 13):

```powershell
scp usuario@192.168.0.50:~/TriceratopsV1-Base/validacao/envio_resultados_*.zip .
```

Sem rede comum, use um pen drive.

---

## 4. Ligações elétricas

> Faça todas as ligações **com os Arduinos desligados** (sem USB).

### 4.1 Identificar os módulos do par 433 MHz
* **Transmissor:** placa pequena e quadrada, **3 pinos** (normalmente marcados
  `DATA` ou `ATAD`, `VCC`, `GND`) e um ponto de solda `ANT` no canto.
  O modelo mais comum é o **FS1000A**.
* **Receptor:** placa comprida, **4 pinos** (normalmente `VCC`, `DATA`, `DATA`,
  `GND`) e um furo `ANT`. O modelo mais comum é o **XY-MK-5V** (ou MX-05V).
* **Leia os nomes impressos na sua placa.** A ordem dos pinos muda entre fabricantes.
  Anote o modelo impresso: o script pergunta isso.

### 4.2 Arduino Uno — transmissor (T1: `transmissor_t1.ino`; T2-RF: `m1_emulado_rf.ino`)
Pinos tirados dos sketches: `PIN_RF_TX = 12` (`RH_ASK(2000, 11, 12, 10)`).

| Pino do Uno | Pino do módulo transmissor | Observação |
|---|---|---|
| **D12** | DATA (ATAD) | sinal enviado pela RadioHead |
| **5V** | VCC | use sempre 5 V em todos os testes |
| **GND** | GND | |
| — | ANT | fio de 17,3 cm (seção 4.5) |
| D11, D10 | — | reservados pela RadioHead (RX e PTT): **não ligue nada** |
| USB | power bank (no teste) ou notebook (na bancada) | alimentação do Uno |

### 4.3 Arduino Mega 2560 — receptor (`receptor_rf.ino`, sem alterações)
Pinos tirados do código: `PIN_RF_RX = 2`; 12 e 10 reservados; serial 9600 baud.

| Pino do Mega | Pino do módulo receptor | Observação |
|---|---|---|
| **5V** | VCC | o receptor XY-MK-5V **só funciona com 5 V** |
| **D2** | DATA (um dos dois pinos do meio; eles são ligados entre si na placa) | |
| **GND** | GND | |
| — | ANT | fio de 17,3 cm (seção 4.5) |
| D12, D10 | — | reservados pela RadioHead: **não ligue nada** |
| USB | Raspberry Pi | alimentação + dados (9600 baud) |

### 4.4 Arduino do M1 emulado por USB (T2-USB: `m1_emulado_usb.ino`)
**Nenhuma ligação.** Só o cabo USB entre o Arduino (Uno ou Mega) e o notebook.
Se usar o Uno ou o Mega da montagem de rádio, pode deixar os módulos ligados
(eles não atrapalham), mas grave o sketch `m1_emulado_usb`.

### 4.5 Antena de 1/4 de onda para 433 MHz
* Comprimento de onda: λ = c / f = 299 792 458 m/s ÷ 433 920 000 Hz ≈ 0,691 m.
* Um quarto de onda: λ / 4 ≈ **17,3 cm**.

Como fazer (uma para o transmissor e outra para o receptor):
1. Corte 18 cm de fio rígido de cobre (um dos 8 fios de um cabo de rede serve).
2. Desencape 2 a 3 mm de uma ponta.
3. Solde essa ponta no ponto/furo **ANT** do módulo.
4. Meça **17,3 cm do ponto de solda até a ponta** e corte o excesso.
5. Deixe o fio **reto e vertical**, igual nos dois módulos, longe de metal e de outros fios.

Sem solda: passe a ponta pelo furo ANT e torça bem firme. Funciona pior; anote
"antena sem solda" nas condições. Se os módulos vierem com antena de mola,
anote "mola". **Use a mesma antena em todas as execuções do T1 e do T2-RF.**

### 4.6 Onde há risco de ligação errada
* **VCC e GND invertidos queimam o módulo.** Confira pelo nome impresso, não pela posição.
* **No Mega, o DATA do receptor vai no D2**, não no D12. O D12 é o pino de *transmissão* reservado pela RadioHead.
* **No Uno, o DATA do transmissor vai no D12.**
* Não troque os módulos: o de 3 pinos é o transmissor (vai no Uno); o de 4 pinos é o receptor (vai no Mega).
* Não alimente o receptor com 3,3 V.
* O fio da antena não pode encostar em outros pinos nem na placa do Arduino.
* Desligue a USB antes de mexer nos fios.

### 4.7 (Referência) Ligações do M1 real, caso o maquinário volte
Do firmware `modulo1_balanca_usb.ino` (Arduino Mega): `HX711 DT → D46`,
`HX711 SCK → D47`, VCC → 5V, GND → GND, Monitor Serial 115200. As células de
carga e a placa combinadora ficam como o Kauan montou.

---

## 5. Portas seriais e gravação dos sketches

### 5.1 Descobrir a porta no Windows (COM)
1. Clique com o botão direito no menu Iniciar → **Gerenciador de Dispositivos**.
2. Abra **Portas (COM e LPT)**.
3. Conecte o Arduino: aparece uma linha nova, por exemplo `Arduino Uno (COM4)` ou
   `USB-SERIAL CH340 (COM5)`. Esse `COMx` é a porta. A Arduino IDE também mostra
   as portas em **Ferramentas → Porta**.
4. Use sempre a mesma entrada USB do notebook: em outra entrada, o número COM pode mudar.

### 5.2 Descobrir a porta no Raspberry Pi (Linux)
Antes de conectar o Mega:

```bash
ls /dev/ttyACM* /dev/ttyUSB*
```

Conecte o Mega e rode de novo. O nome novo é a porta:
* Mega original (chip 16U2): **`/dev/ttyACM0`** (padrão dos scripts);
* Mega clone com CH340: **`/dev/ttyUSB0`** (use `--porta /dev/ttyUSB0`).

Para ver o que o sistema reconheceu:

```bash
dmesg | tail
```

### 5.3 Gravar um sketch (no notebook)
1. Arduino IDE → **Arquivo → Abrir** → escolha o `.ino` (tabela abaixo).
2. **Ferramentas → Placa**: "Arduino Uno" ou "Arduino Mega or Mega 2560" (Processador: ATmega2560).
3. **Ferramentas → Porta**: a COM do Arduino conectado.
4. Clique na **seta (Carregar)**. Esperado no rodapé: "Carregamento concluído".
5. Para conferir: **Ferramentas → Monitor Serial**, com a velocidade da tabela.
6. **Feche o Monitor Serial** antes de rodar qualquer script: a porta só aceita um programa por vez.

| Sketch | Arquivo | Placa | Monitor Serial |
|---|---|---|---|
| Transmissor do T1 | `validacao\t1_rf\transmissor_t1\transmissor_t1.ino` | Uno | 115200 |
| Receptor (T1 e T2-RF) | `validacao\t1_rf\m2_rf_50b1ae6\firmware\receptor_rf\receptor_rf.ino` | Mega | 9600 |
| M1 emulado por rádio (T2-RF) | `validacao\t2_rf\m1_emulado_rf\m1_emulado_rf.ino` | Uno | 115200 |
| M1 emulado por USB (T2-USB) | `validacao\t2_usb\m1_emulado_usb\m1_emulado_usb.ino` | Uno ou Mega | 115200 |

O Mega receptor é gravado no notebook e depois ligado ao Pi.

---

## 6. T1 — Enlace RF com o quadro do protocolo

**O que acontece:** o Uno envia 300 quadros válidos do protocolo, um a cada
500 ms (a mesma cadência do M1). O campo TEM leva o número de sequência (1 a 300) e
CM e CA vêm de um gerador pseudoaleatório com semente fixa (2026). Cada quadro
ocupa o ar por **228 ms** a 2000 bps (456 bits: 8 símbolos de preâmbulo + 2 símbolos
por byte de 1 contagem + 4 cabeçalho + 27 dados + 2 CRC, 6 bits por símbolo). No
Pi, cada linha que chega passa pelo `SerialReceiver` e pelo `ProtocolDecoder` do
commit `50b1ae6` e é gravada com o instante de chegada.

**Cenários sugeridos** (laboratório de 12 m, receptor fixo ao lado do Pi, o
transmissor muda de lugar):

| Cenário | Distância entre antenas | Condição |
|---|---|---|
| D1 | 1 m | referência de bancada, linha de visada |
| D6 | 6 m | meio do laboratório, linha de visada |
| D12 | 12 m | fundo do laboratório, linha de visada |
| EXT (opcional) | medir (trena ou passos) | fora do laboratório, com paredes/obstáculos; descreva o caminho |

3 repetições de cada. **Alterne as distâncias** (D1, D6, D12, D1, D6, D12…)
para que mudanças ao longo do dia (bateria, Wi-Fi) não fiquem concentradas em
uma distância só. TX e RX na mesma altura (ex.: sobre cadeiras), antenas
verticais. Marque as posições no chão com fita.

### 6.1 Conferência na bancada (uma vez, no notebook)
1. Grave o `transmissor_t1.ino` no Uno e abra o Monitor Serial a **115200**.
2. Aperte RESET no Uno. Depois de 5 s (LED piscando), aparecem linhas como:

```
seq=1 ***100139229090500001102### tempo_ar_ms=228.4
seq=2 ***100252234510500002002### tempo_ar_ms=228.4
```

   (o `tempo_ar_ms` pode variar um pouco em torno de 228)

3. Compare com o que o Python calcula (os cinco primeiros têm de ser iguais):

```powershell
python validacao\t1_rf\gerador_t1.py
```

4. Anote na folha o `tempo_ar_ms` medido pelo Uno (o valor esperado pelo cálculo é 228 ms).
5. Grave o `receptor_rf.ino` no Mega, abra o Monitor Serial dele a **9600** e,
   com o Uno transmitindo ao lado, confira que os quadros aparecem. Feche o Monitor Serial.

### 6.2 Execução (no Pi)
1. Ligue o Mega receptor na USB do Pi. Abra o Terminal:

```bash
source ~/venv-spino/bin/activate && cd ~/TriceratopsV1-Base
```

2. (Uma vez) Treino sem rádio, para ver o fluxo (essa execução é marcada como simulada e a análise a ignora):

```bash
python validacao/t1_rf/coletar_t1.py --simular 0.10 --sem-perguntas
```

3. Posicione o Uno (com power bank) na distância do cenário, **ainda sem ligar**.
4. Inicie a coleta (troque cenário, distância e repetição):

```bash
python validacao/t1_rf/coletar_t1.py --cenario D1 --distancia 1 --repeticao 1
```

5. Responda às perguntas (Enter mantém o valor entre colchetes, que é a resposta da execução anterior).
6. Espere a mensagem:

```
✅ Receptor pronto. Agora ligue ou aperte RESET no Uno transmissor.
```

7. Ligue o power bank no Uno (ou aperte RESET). O LED pisca rápido por 5 s e depois alterna a cada quadro.
8. Na tela do Pi aparecem linhas como:

```
[   12.4 s] seq=  15 aceito   (recebidos 15 de 300)
```

9. A coleta termina **sozinha** cerca de 5 s depois do último quadro previsto (~2,5 min). No fim:

```
Encerrado: fim previsto da transmissão.
Linhas: 301 | aceitos: 300 | rejeitados: 0 | ignoradas: 1 | sequências distintas: 300 de 300
Dados em: /home/.../validacao/dados/T1/20261211-143012_D1_r1
```

10. Preencha a linha da folha de campo (anote o fim do nome da pasta, ex.: `143012_D1_r1`).
11. Repita para os outros cenários e repetições.

Se nada chegar, a coleta lembra a cada 30 s e encerra sozinha em 15 min (ou Ctrl+C).

### 6.3 Análise

```bash
python validacao/t1_rf/analisar_t1.py
```

Resultados em `validacao/resumos/T1/`: `RESUMO_T1.md` (tabelas por cenário,
com média ± desvio entre repetições, e por execução), `t1_por_cenario.csv`,
`t1_por_execucao.csv`, `t1_lacunas.csv`, `t1_rejeicoes_por_motivo.csv`,
`t1_divergencias.csv`.

---

## 7. T2-RF — Configuração RF ponta a ponta com o M1 emulado

Roteiro detalhado com o resultado esperado de cada passo:
**`validacao/t2_rf/ROTEIRO_T2RF.md`**. Resumo:

**O que acontece:** o Uno, com `m1_emulado_rf.ino`, faz o papel do M1: executa 5
perfis de carga (5,0 / 10,4 / 15,3 / 20,0 / 45,7 kg) com a lógica do firmware
do M1. O M2 do commit `50b1ae6`, no Pi, recebe pelo Mega, detecta início e
colapso, atualiza o painel e envia ao mock do M3 daquela época.

**Cenário sugerido:** 3 repetições a **6 m** (distância de operação dentro do
laboratório), com a mesma antena do T1. Opcional: 3 repetições a 12 m ou no EXT.

1. Grave o `m1_emulado_rf.ino` no Uno. (Bancada, opcional: Monitor Serial a 115200
   mostra `P1 tique=0 MONITORANDO ***...###`; os quadros finais de cada perfil
   devem ser iguais aos de `python validacao/t2_rf/perfis_m1.py`.)
2. No Pi, **terminal 1** (mock do M3 da época):

```bash
source ~/venv-spino/bin/activate && cd ~/TriceratopsV1-Base
```

```bash
python validacao/t2_rf/mock_m3_rf_registrado.py
```

3. **Terminal 2** (M2 do `50b1ae6` com registro):

```bash
source ~/venv-spino/bin/activate && cd ~/TriceratopsV1-Base
```

```bash
python validacao/t2_rf/executar_m2_rf_registrado.py --cenario RF_D6_r1
```

   Esperado: `🔌 Receptor serial conectado em /dev/ttyACM0 (9600 baud)` e `Sistema iniciado. Aguardando quadros do Módulo 1...`

4. **Terminal 3** (painel, opcional mas recomendado para fotos):

```bash
source ~/venv-spino/bin/activate && cd ~/spino-rf-50b1ae6
```

```bash
streamlit run dashboard/app.py
```

   Abra http://localhost:8501 no navegador do Pi. Na primeira vez o Streamlit pede um e-mail: só tecle Enter.
5. Com o Uno na posição, aperte **RESET**. Por ~3,5 min aparecem `▶️  Novo ensaio`,
   linhas `t=  12s  carga= ... RUNNING sample` e, ao fim de cada perfil,
   `💥 Colapso detectado — carga máxima X kg`. O mock mostra `RUPTURA REGISTRADA: X kg`.
6. Fotografe o painel no colapso de pelo menos um perfil.
7. Quando o LED do Uno ficar **aceso fixo**: **Ctrl+C no terminal 2**, depois **Ctrl+C no terminal 1**.
8. **Antes da próxima repetição, abra o mock de novo** (passo 2), porque o mock da época guarda o maior valor da equipe entre ensaios.
9. Análise:

```bash
python validacao/t2_rf/analisar_t2_rf.py
```

Resultados em `validacao/resumos/T2RF/RESUMO_T2RF.md` e `t2rf_por_perfil.csv`.

---

## 8. T2-USB — Versão final ponta a ponta com o M1 emulado por USB

Roteiro com todos os cenários (S1 a S5) e o resultado esperado:
**`validacao/t2_usb/ROTEIRO_T2_USB.md`**. Resumo:

1. Grave o `m1_emulado_usb.ino` no Arduino (Uno ou Mega). Confira no Monitor
   Serial a 115200: cabeçalho, `Tara concluida. Offset=8423190` e linhas
   `AMOSTRA_KG=0.0 | MEDIA_KG=0.0 | PICO_ABS_KG=0.0 | BRUTO=8423190`. Feche o Monitor Serial.
2. Descubra a porta COM (seção 5.1). Nos exemplos: `COM5`.
3. Abra três PowerShells na pasta do repositório, com o `.venv` ativo.
4. **PowerShell 1** — mock do M3 (versão final, com ensaios armados):

```powershell
python validacao\t2_usb\mock_m3_registrado.py
```

5. **PowerShell 2** — painel:

```powershell
python -m streamlit run dashboard\app.py
```

6. **PowerShell 3** — M2 final com registro (um por cenário; termine com `sair`):

```powershell
python validacao\t2_usb\executar_m2_registrado.py --porta COM5 --m3 http://127.0.0.1:8000 --cenario S1_S2
```

   Os parâmetros `--porta` e `--m3` valem só para esta execução: o `.env` não é alterado.
7. Siga o roteiro: `novo`, acompanhe a carga no painel, `fim` para confirmar a ruptura,
   comandos do "admin" do mock no navegador (`http://127.0.0.1:8000/mock/armar/MOCK002`, etc.).
8. Análise:

```powershell
python validacao\t2_usb\analisar_t2.py
```

Resultados em `validacao\resumos\T2\RESUMO_T2.md` (carga em cada ponto do caminho,
tempo entre a confirmação e a resposta do M3, envios por ensaio) e
`validacao\resumos\T2\linhas_do_tempo\`.

---

## 9. T3 — Cobertura dos testes automatizados (notebook)

```powershell
python validacao\t3_cobertura\rodar_cobertura.py
```

Esperado: a tabela do coverage por arquivo e `OK` no final. **Rode esse comando
três vezes.** Alguns testes do M2 usam threads e um servidor HTTP de verdade, e a
cobertura de `sender` e `app` pode variar um pouco entre execuções. A análise
mostra o mínimo e o máximo.

O T3 pode ser feito em qualquer ordem em relação aos outros testes: os testes
rodam numa cópia limpa do código, num diretório temporário, sem o `data.json`
que o M2 deixa na pasta do projeto. Depois:

```powershell
python validacao\t3_cobertura\analisar_t3.py
```

Esperado: uma tabela com as linhas `receiver`, `protocol`, `core`, `sender`, `app`,
`dashboard` e `TOTAL`, calculada sobre a execução mais recente. Resultados em
`validacao\resumos\T3\RESUMO_T3.md`, incluindo a tabela "Variação da cobertura
combinada entre execuções". O
relatório navegável fica em `validacao\dados\T3\<data>_cobertura\html\index.html`
(abra com dois cliques).

---

## 10. T4 — Desempenho e operação contínua (opcional)

Usa o simulador do M1 e o mock (versão final). Quatro terminais, na ordem, na
pasta do repositório com o ambiente ativo (no Pi, troque `\` por `/`):

1. Mock:

```powershell
python validacao\t2_usb\mock_m3_registrado.py
```

2. M2 com o simulador, marcado como T4:

```powershell
python validacao\t2_usb\executar_m2_registrado.py --teste T4 --simulador --m3 http://127.0.0.1:8000 --cenario NOTEBOOK_60min
```

3. Painel (mantenha a aba do navegador aberta o tempo todo):

```powershell
python -m streamlit run dashboard\app.py
```

4. Monitor (grava CPU, memória e `data.json` a cada 1 s):

```powershell
python validacao\t4_desempenho\monitorar_t4.py
```

5. No terminal do M2, espere `Tara concluida` e digite `novo`. **Não digite `fim`**:
   o ensaio fica aberto por 1 h, e o gráfico acumula pontos (2 por segundo) até o
   limite `LIMITE_HISTORICO = 1800` (15 min).
6. Tire prints do painel aos **5, 14, 16, 30 e 60 min**.
7. Depois de 60 min: `fim` e, em seguida, `sair` no terminal do M2. O monitor para
   sozinho. Feche o painel e o mock com Ctrl+C.
8. Análise:

```powershell
python validacao\t4_desempenho\analisar_t4.py
```

No Pi, use `--cenario PI_60min` e responda `raspberry` na pergunta da máquina.
Abrir o painel no navegador do próprio Pi pesa no processador. Se possível, abra
pelo notebook (`http://IP-DO-PI:8501`) e anote onde ele ficou aberto.

---

## 11. Onde ficam os resultados

```
validacao/
├── dados/                         ← BRUTOS (nunca edite)
│   ├── T1/<data-hora>_<cenário>_r<rep>/     linhas.csv, metadados.json
│   ├── T2RF/<data-hora>_<rótulo>/           linhas_serial.csv, quadros.csv, estados.csv,
│   │                                         envios.csv, http.csv, terminal.log, metadados.json
│   ├── M3_mock_rf/<data-hora>_porta8000/    m3_leituras.csv, m3_rupturas.csv, m3_estado.json
│   ├── T2/<data-hora>_<cenário>/            linhas_arduino.csv, comandos.csv, estados.csv, envios.csv,
│   │                                         http.csv, terminal.log, resultados_m2.csv, data_final.json
│   ├── M3_mock/<data-hora>_porta8000/       m3_leituras.csv, m3_rupturas.csv, m3_admin.csv, ...
│   ├── T3/<data-hora>_cobertura/            saida_testes.txt, testes.csv, cobertura.json, html/
│   └── T4/<data-hora>_<rótulo>/             (como o T2) + processos.csv, sistema.csv, monitor.json
└── resumos/                       ← gerados pelas análises (podem ser refeitos)
    ├── T1/ T2RF/ T2/ T3/ T4/      RESUMO_*.md + tabelas .csv
```

As análises podem ser rodadas quantas vezes quiser: elas só leem `dados/` e
reescrevem `resumos/`. Os CSVs usam vírgula como separador e ponto decimal. No
Excel, abra por **Dados → De Texto/CSV**. As tabelas em Markdown já usam vírgula decimal.

---

## 12. Problemas comuns

| Sintoma | Causa provável | Solução |
|---|---|---|
| `python` ou `py` "não é reconhecido" | Python fora do PATH | reinstale marcando "Add python.exe to PATH"; ou use `py` |
| Erro ao ativar o `.venv` ("execução de scripts foi desabilitada") | política do PowerShell | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `No module named 'serial'` / `'requests'` / `'coverage'` / `'psutil'` | ambiente virtual não ativo ou dependências não instaladas | ative o ambiente e repita o `pip install` (2.4 ou 3.3) |
| Pi: `error: externally-managed-environment` | `pip` fora do ambiente virtual | `source ~/venv-spino/bin/activate` antes do `pip` |
| `could not open port 'COM5': PermissionError(13, 'Acesso negado.')` | Monitor Serial da IDE (ou outro programa) usando a porta | feche o Monitor Serial e outros programas |
| Pi: `Permission denied: '/dev/ttyACM0'` | usuário fora do grupo `dialout` | seção 3.4 |
| Pi: `could not open port /dev/ttyACM0: No such file` | porta com outro nome | seção 5.2; use `--porta /dev/ttyUSB0` |
| Gravação: `avrdude: ... programmer is not responding` | placa ou porta erradas; Monitor Serial aberto | confira Ferramentas → Placa/Porta; feche o Monitor |
| `RH_ASK.h: No such file or directory` | RadioHead não instalada | seção 2.5 |
| T1: nenhum quadro chega | ligação, antena, Uno sem transmitir | LED do Uno pisca? DATA do receptor no **D2** do Mega e do transmissor no **D12** do Uno? Teste a 1 m; confira no Monitor Serial do Mega (9600) |
| T1: só `linha ignorada pelo SerialReceiver` com lixo | velocidade errada ou sketch errado no Mega | regrave o `receptor_rf.ino` sem alterar (9600) |
| Mock: `não consegui usar a porta 8000` | outro mock aberto | feche o outro (Ctrl+C na janela dele) |
| T2-RF: `Não encontrei o M2 do commit 50b1ae6` | clone em outro lugar | refaça a seção 3.2 ou use `--m2 /caminho/do/clone` |
| T2-RF: mock responde 401 | token diferente | use os valores padrão nos dois scripts (`validacao-tcc`) |
| T2-USB: `novo` responde "Já há um ensaio em andamento" logo ao abrir | tara inicial do Arduino em curso | espere `Tara concluida` |
| T2-USB: "Nenhum ensaio armado no Módulo 3" | nada armado para o `M2-01` | navegador: `http://127.0.0.1:8000/mock/armar/MOCK002` |
| T2-USB: o M2 tenta falar com o site real | `.env` antigo com o endereço da competição | sempre passe `--m3 http://127.0.0.1:8000` |
| Fechei uma janela no "X" | o encerramento normal não rodou | os CSVs já estão gravados linha a linha; falta só a cópia do `resultados.csv`, que você pode copiar à mão. Encerre sempre com `sair` ou Ctrl+C |
| T4: "Nenhuma execução do T4 em andamento" | monitor aberto antes do M2 | abra o M2 com `--teste T4` primeiro |
| Painel do Pi não abre em outro computador | Streamlit escutando só localmente | `streamlit run dashboard/app.py --server.address 0.0.0.0` |
| Data errada nos metadados (Pi) | Pi sem internet e sem relógio | seção 3.1 |
| Windows pergunta se libera o Python no firewall ao abrir o mock | o mock escuta na rede | pode permitir só em redes privadas; o teste usa só o próprio notebook (127.0.0.1) |

---

## 13. O que me enviar de volta (chat de escrita)

1. Crie a pasta `validacao/fotos/` (no notebook e/ou no Pi) e coloque nela as fotos,
   com nomes que digam o que são, por exemplo:
   * `ligacao_uno_transmissor.jpg`, `ligacao_mega_receptor.jpg`, `antena.jpg`;
   * `T1_D1_montagem.jpg`, `T1_D6_montagem.jpg`, `T1_D12_montagem.jpg`, `T1_EXT_caminho.jpg` (foto larga, mostrando a distância e os obstáculos);
   * `T2RF_painel_colapso.jpg`, `pi_montagem.jpg`;
   * `T2USB_S1_ruptura.png`, `T2USB_S2_aviso_desfeito.png`, `T2USB_S4_inactive.png`, `T2USB_S5_finalizado.png`;
   * `T4_05min.png`, `T4_14min.png`, `T4_16min.png`, `T4_30min.png`, `T4_60min.png`;
   * `folha_de_campo.jpg` (a folha preenchida).
2. Em **cada máquina** (Pi e notebook), rode:

```bash
python validacao/empacotar_resultados.py
```

   Ele roda as análises que tiverem dados e cria `validacao/envio_resultados_<data-hora>.zip`
   com `dados/` (brutos e metadados), `resumos/` e `fotos/`.
3. Envie os dois `.zip` no chat de escrita, com uma mensagem curta listando tudo o que saiu
   do roteiro (falhas, mudança de distância, reinícios, cenários não feitos).
