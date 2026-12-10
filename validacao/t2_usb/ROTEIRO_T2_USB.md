# Roteiro T2-USB — versão final do M2 ponta a ponta, com o M1 emulado por USB

**Objetivo:** mostrar o M2 da versão final (branch `modulo2-notebook-usb`, a
usada na competição) operando com um Arduino real na USB, o painel e o Módulo 3
(mock), e verificar que a carga de ruptura é a mesma em todo o caminho:
`PICO_ABS_KG` da última linha do Arduino antes da confirmação → `resultados.csv`
→ `completed` → carga registrada no mock.

**Por que um M1 emulado:** o maquinário não está disponível. O Arduino com
`m1_emulado_usb.ino` fala exatamente o protocolo do firmware
`modulo1_balanca_usb` (115200 baud, linha a cada 500 ms, tara com `t`), mas a
carga vem de perfis fixos. A exatidão da balança é assunto do M1 (TCC do
Kauan); aqui o alvo é o M2.

**Perfis do M1 emulado:** a tara de quando o Arduino liga deixa a carga em zero.
**Cada tara pedida pelo M2** (`novo` ou "Iniciar ensaio") começa o próximo
perfil, 3 s depois da tara: **U1 → U2 → U3 → U1…**

| Perfil | Carga | Pico esperado (PICO_ABS_KG) |
|---|---|---|
| U1 ruptura simples | sobe até 12,3 kg em 20 s, segura 3 s, cai para 0,2 kg | 12,3 kg |
| U2 alívio e retorno | sobe a 8 kg, cai para 1,2 kg por 3 s, volta a 9,5 kg, sobe a 14,2 kg, cai | ≈ 14,0 kg (média móvel de 1 s) |
| U3 carga alta | sobe até 25,4 kg em 30 s, segura 2 s, cai | 25,4 kg |

Ao abrir a porta, o Arduino **reinicia** e volta para U1. Evite o comando
`tara` durante o teste: ele também envia `t` e começaria um perfil fora de ensaio.

## Preparação (uma vez)

* Três terminais na raiz do repositório, com o `.venv` ativado.
* Terminal 1: `python validacao\t2_usb\mock_m3_registrado.py` → `ensaio da MOCK001 já armado no M2-01`.
* Painel: `python -m streamlit run dashboard\app.py` → abre `http://localhost:8501`.
* "Admin" do mock pelo navegador: `http://127.0.0.1:8000/mock/armar/MOCK002`,
  `.../mock/iniciar`, `.../mock/encerrar`, `.../mock/cancelar`.
* Cada cenário = **uma execução** do terminal 2 (termine com `sair`):
  `python validacao\t2_usb\executar_m2_registrado.py --porta COM5 --m3 http://127.0.0.1:8000 --cenario S1`

## Cenários (resultado esperado tirado do código)

### S1 + S2 — ensaio normal (U1) e alívio parcial com retorno (U2), na mesma execução (`--cenario S1_S2`)

| Passo | Esperado | OK? |
|---|---|---|
| Esperar `Tara concluida` e status IDLE com "Pronto: Palitos Mágicos" | o M2 não aceita `novo` durante a tara inicial ("Já há um ensaio em andamento") | ☐ |
| `novo` | `• Tarando para Palitos Mágicos (Módulo 2)`; `• Ensaio iniciado`; `📤 Módulo 3 confirmou 'started' (202)` | ☐ |
| U1 sobe e cai | `💥 Queda de carga detectada — carga máxima 12.3 kg`; painel com faixa "Ruptura detectada" | ☐ |
| `fim` | `• Ruptura confirmada: 12.3 kg`; `📤 Módulo 3 confirmou 'completed' (202)`; mock: `RUPTURA REGISTRADA: 12.30 kg`; `resultados.csv`: `confirmado` | ☐ |
| Navegador: `.../mock/armar/MOCK002`; esperar "Pronto: Palitos Atômicos" | — | ☐ |
| `novo` (perfil U2) | carga sobe a ~8 kg | ☐ |
| U2 cai para 1,2 kg por 3 s | `• Ruptura detectada: 8.0 kg — confirme no painel` (após ≥ 1 s abaixo de 20% do pico) | ☐ |
| U2 volta a subir | `• A carga voltou a subir — ensaio continua`; faixa some no painel | ☐ |
| U2 cai de vez | nova `Queda de carga detectada` (~14 kg); `fim` → `completed` com o pico | ☐ |
| `sair` | `[validação] Dados desta execução em ...` | ☐ |

### S3a — M3 indisponível antes do ensaio (modo local) (`--cenario S3a`)

| Passo | Esperado | OK? |
|---|---|---|
| Fechar o mock (Ctrl+C no terminal 1) e esperar ~15 s | `• Módulo 3 sem resposta — controle manual liberado` | ☐ |
| `novo EQUIPE07` | `• Tarando para EQUIPE07 (modo local)`; nenhum envio | ☐ |
| Queda de carga → `fim` | `• Resultado salvo em resultados.csv`; linha com `modo local (não enviado)` | ☐ |
| `sair`; abrir o mock de novo | — | ☐ |

### S3b — M3 cai durante o ensaio (`--cenario S3b`)

| Passo | Esperado | OK? |
|---|---|---|
| `novo` com o ensaio armado; durante a subida, Ctrl+C no mock | `⚠️  Falha ao enviar pro Módulo 3 (tentativa 1/3)...` nas amostras | ☐ |
| Queda de carga → `fim` (com o mock ainda fechado) | `❌ Desisti de enviar 'completed'...`; `• Resultado NÃO registrado: sem resposta do Módulo 3`; `resultados.csv`: `não registrado (sem resposta do Módulo 3)` | ☐ |
| `sair`; abrir o mock de novo | o mock novo começa vazio (MOCK001 armado de novo) | ☐ |

### S4a — cabo USB desconectado durante o ensaio, e retomada (`--cenario S4a`)

| Passo | Esperado | OK? |
|---|---|---|
| `novo`; durante a subida, **desconectar o cabo USB** do Arduino | `⚠️  Erro na serial COM5: ... — tentando reconectar` e, a cada 2 s, `Não foi possível abrir COM5` | ☐ |
| Esperar ~5 s | status `INACTIVE`, `Sem dados da balança — confira o cabo USB.`; luz da balança apagada no painel | ☐ |
| Religar o cabo **na mesma porta USB** | `🔌 Arduino conectado em COM5`; o Arduino reinicia e tara: `⚠️  Tara inesperada durante o ensaio (Arduino reiniciado?). Ensaio interrompido.`; nenhum `completed` | ☐ |
| Retomada: `novo` de novo (o mesmo ensaio continua armado no M3) | ensaio recomeça no mesmo `run_id`, com `sequence` maior; o perfil seguinte (U1 de novo, porque o Arduino reiniciou) vai até a queda; `fim` → `completed` aceito | ☐ |
| `sair` | — | ☐ |

### S4b — Arduino reinicia sozinho (botão RESET) durante o ensaio (`--cenario S4b`)

| Passo | Esperado | OK? |
|---|---|---|
| `novo`; durante a subida, apertar **RESET** no Arduino | sem `INACTIVE` (a porta não fecha); `Tara inesperada durante o ensaio ... Ensaio interrompido.` | ☐ |
| Navegador: `.../mock/cancelar`, depois `.../mock/armar/MOCK003` | — | ☐ |
| `sair` | — | ☐ |

### S5a / S5b — ensaio encerrado (S5a) ou cancelado (S5b) no M3 durante a medição (`--cenario S5a`, depois `S5b`)

| Passo | Esperado | OK? |
|---|---|---|
| `novo`; durante a subida, abrir `.../mock/encerrar` (S5a) ou `.../mock/cancelar` (S5b) | em até ~2 s (consulta a cada 2 s): `• Encerrado/cancelado no Módulo 3 — pico X kg não registrado`; status `FINALIZADO` | ☐ |
| — | amostras enviadas nesse intervalo podem ser recusadas pelo mock com 422 ("O ensaio não está aceitando novas leituras") | ☐ |
| — | `resultados.csv`: motivo `encerrado/cancelado no Módulo 3`, registro `não registrado — lance X kg em Rupturas se for o caso` | ☐ |
| Armar outra equipe para o próximo cenário; `sair` | — | ☐ |

## Análise

```bash
python validacao\t2_usb\analisar_t2.py
```

Gera `validacao\resumos\T2\RESUMO_T2.md` (carga ao longo do caminho, tempo
entre a confirmação e a resposta do M3, envios por ensaio) e uma linha do tempo
por execução em `validacao\resumos\T2\linhas_do_tempo\`.
