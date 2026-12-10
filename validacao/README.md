# Validação do Módulo 2 (Spino) — TCC

Programas, sketches e roteiros dos testes de validação do M2. **Nenhum arquivo
do M2 foi alterado.** Tudo fica nesta pasta, na branch `validacao-tcc` (criada a
partir de `modulo2-notebook-usb`). Para registrar dados, os scripts importam as
classes do M2 e as envolvem em subclasses que também gravam CSV.

O passo a passo completo, do zero, está em **[GUIA_PASSO_A_PASSO.md](GUIA_PASSO_A_PASSO.md)**.

## Testes

Sem o maquinário de ensaio, o Módulo 1 é **emulado** por um Arduino que gera os
próprios dados com a mesma lógica e o mesmo protocolo do firmware real. Os dados
são fictícios e os testes avaliam o M2 e o enlace, não a medição de carga.

| Teste | O que verifica | Onde roda | Prioridade |
|---|---|---|---|
| **T1** — enlace RF | taxa de entrega, perdas, duplicatas, rejeições e intervalos do rádio 433 MHz com o quadro real do protocolo; decodificação pelo M2 do commit `50b1ae6` | Uno + Mega receptor + Raspberry Pi | essencial |
| **T2-RF** — RF ponta a ponta | M1 emulado → rádio → M2 da configuração RF (`50b1ae6`) → painel → mock do M3: a carga máxima chega igual? | Uno + Mega receptor + Raspberry Pi | essencial |
| **T2-USB** — versão final ponta a ponta | M1 emulado por USB → M2 final → painel → mock do M3, cenários S1 a S5 (ruptura, alívio, M3 fora do ar, cabo solto, ensaio encerrado no M3) | Arduino na USB + notebook | recomendado |
| **T3** — cobertura | os 88 testes automatizados com `coverage.py`, por pacote | notebook | barato |
| **T4** — desempenho | CPU, memória, `data.json`, envios e latência em 1 h contínua (simulador + mock) | notebook e/ou Pi | opcional |

## Pastas

```
validacao/
├── GUIA_PASSO_A_PASSO.md        guia completo (instalação, ligações, execução, problemas)
├── FOLHA_DE_CAMPO.md / .pdf     folha de anotações para imprimir
├── requirements-validacao.txt   coverage (T3) e psutil (T4)
├── empacotar_resultados.py      roda as análises e junta tudo num .zip para enviar
├── comum/                       registro em CSV, metadados, tabelas, cópia do terminal
├── t1_rf/
│   ├── transmissor_t1/          sketch do Uno (quadros numerados, semente fixa)
│   ├── m2_rf_50b1ae6/           cópia SEM ALTERAÇÃO do decoder, SerialReceiver e receptor_rf.ino
│   ├── gerador_t1.py            quadros esperados (mesmo gerador do sketch)
│   ├── coletar_t1.py            coleta no Pi
│   └── analisar_t1.py           resumo
├── t2_rf/
│   ├── m1_emulado_rf/           sketch do Uno: M1 emulado por rádio (5 perfis de carga)
│   ├── perfis_m1.py             quadros esperados de cada perfil
│   ├── executar_m2_rf_registrado.py, mock_m3_rf_registrado.py, analisar_t2_rf.py
│   └── ROTEIRO_T2RF.md
├── t2_usb/
│   ├── m1_emulado_usb/          sketch: M1 emulado pela USB (protocolo do modulo1_balanca_usb)
│   ├── executar_m2_registrado.py, mock_m3_registrado.py, analisar_t2.py
│   └── ROTEIRO_T2_USB.md        cenários S1–S5 com o resultado esperado
├── t3_cobertura/                rodar_cobertura.py e analisar_t3.py
├── t4_desempenho/               monitorar_t4.py e analisar_t4.py
├── modelos/                     exemplos de metadados.json
├── dados/                       (criada na execução) dados brutos — nunca editados
└── resumos/                     (criada na análise) tabelas CSV e Markdown
```

## Regras seguidas

1. **Código do M2 intacto.** A configuração RF usa uma cópia byte a byte do commit
   `50b1ae6` (T1, conferida por `t1_rf/verificar_copia_50b1ae6.py`) ou um clone do
   repositório nesse commit (T2-RF).
2. **Reprodutibilidade:** sementes e perfis fixos, parâmetros no topo de cada arquivo
   e um `metadados.json` por execução (condições, versão do código, sistema).
3. **Dados brutos primeiro:** a coleta grava CSV linha a linha; a análise é outro
   script, que só lê os brutos.
4. **Sem conclusões prontas:** os resumos trazem medidas e definições; a interpretação
   fica para o TCC.

## Verificações já feitas na preparação (sem o hardware)

* Os três sketches novos (`transmissor_t1`, `m1_emulado_rf`, `m1_emulado_usb`) e o `receptor_rf.ino` compilam (avr-gcc 7.3, núcleo AVR
  1.8.6, RadioHead 1.112). O firmware do M1 compila com as duas bibliotecas
  `HX711.h` mais comuns (Bogdan Necula e Rob Tillaart).
* As funções do `transmissor_t1.ino` e do `m1_emulado_rf.ino`, compiladas no
  computador, geram **exatamente** os mesmos quadros que `gerador_t1.py` e
  `perfis_m1.py` (300 e 361 quadros comparados).
* As saídas do `m1_emulado_usb.ino` são reconhecidas por `protocol/balanca.py` da versão final.
* Coleta e análise de todos os testes foram executadas de ponta a ponta com portas
  seriais virtuais que imitam o Mega receptor e o M1 por USB, com o M2 e os mocks
  verdadeiros (incluindo perdas forçadas, cabo desconectado, M3 fora do ar e
  ensaio encerrado no M3).
* **O que não foi testado:** o rádio real, os Arduinos reais e o Raspberry Pi. É
  isso que os testes de bancada vão medir.
