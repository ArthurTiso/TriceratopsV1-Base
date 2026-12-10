// ============================================================
// SPINO — Validação T1: transmissor de teste (Arduino Uno)
//
// Envia TOTAL_QUADROS quadros do protocolo SPINO, um a cada INTERVALO_MS,
// com a RadioHead RH_ASK a 2000 bps: o mesmo rádio, a mesma velocidade e o
// mesmo quadro de 27 caracteres que o receptor_rf (commit 50b1ae6) espera.
//
//   *** BAT CM   CA   DEF TEM  F CHK ###
//
// Conteúdo do quadro de número n (n = 1 .. TOTAL_QUADROS):
//   BAT = BAT_FIXO e DEF = DEF_FIXO (fixos);
//   CM e CA = gerador pseudoaleatório com SEMENTE fixa, idêntico ao de
//             validacao/t1_rf/gerador_t1.py (primeiro CM, depois CA);
//   TEM = n (número de sequência);
//   F   = 1 se n for ímpar, 0 se n for par;
//   CHK = soma dos 3 últimos dígitos do corpo, módulo 100 (regra do protocolo).
//
// Tempo de ar de um quadro a 2000 bps: 456 bits = 228 ms (veja gerador_t1.py).
// Com INTERVALO_MS = 500 (a mesma cadência do Módulo 1), o rádio fica livre
// cerca de 270 ms entre quadros.
//
// Uso: ao ligar ou apertar RESET, o LED pisca rápido por ESPERA_INICIAL_MS;
// depois os quadros são enviados (LED alterna a cada quadro). LED aceso fixo
// = terminou. Para uma nova repetição, aperte RESET.
// Monitor Serial (opcional, só na bancada): 115200 baud.
//
// Ligações (Arduino Uno -> módulo transmissor 433 MHz):
//   D12 -> DATA     5V -> VCC     GND -> GND     antena 17,3 cm no ponto ANT
// Os pinos 11 (RX) e 10 (PTT) ficam reservados pela RH_ASK, sem ligação.
// ============================================================

#include <RH_ASK.h>
#include <SPI.h>  // exigido pela RadioHead, mesmo sem usar SPI

// ---- PARÂMETROS: devem ser IGUAIS aos de gerador_t1.py ----
const uint32_t SEMENTE = 2026UL;
const uint16_t TOTAL_QUADROS = 300;        // no máximo 9999 (4 dígitos de TEM)
const unsigned long INTERVALO_MS = 500UL;
const uint16_t BAT_FIXO = 100;
const uint16_t DEF_FIXO = 50;
const unsigned long ESPERA_INICIAL_MS = 5000UL;

// ---- Pinos ----
const uint8_t PIN_RF_TX = 12;          // DATA do transmissor
const uint8_t PIN_RF_RX_UNUSED = 11;   // reservado pela RH_ASK
const uint8_t PIN_RF_PTT_UNUSED = 10;  // reservado pela RH_ASK
const uint8_t PIN_LED = LED_BUILTIN;   // LED da placa (pino 13)

// Velocidade precisa ser a mesma do receptor (2000 bps).
RH_ASK radio(2000, PIN_RF_RX_UNUSED, PIN_RF_TX, PIN_RF_PTT_UNUSED, false);

const uint8_t TAMANHO_QUADRO = 27;
char quadro[TAMANHO_QUADRO + 1];  // +1 para o '\0' do snprintf

uint32_t estado = SEMENTE;        // estado do gerador pseudoaleatório
uint16_t enviados = 0;
unsigned long proximoEnvio = 0;


// Gerador congruencial linear de 32 bits (o uint32_t já faz o "mod 2^32").
uint16_t proximoValor() {
  estado = estado * 1664525UL + 1013904223UL;
  return (uint16_t)((estado >> 16) % 10000UL);
}


void montarQuadro(uint16_t n) {
  uint16_t cm = proximoValor();
  uint16_t ca = proximoValor();
  uint8_t flag = n % 2;

  char corpo[20];  // 19 dígitos + '\0'
  snprintf(corpo, sizeof(corpo), "%03u%04u%04u%03u%04u%1u",
           (unsigned)BAT_FIXO, (unsigned)cm, (unsigned)ca,
           (unsigned)DEF_FIXO, (unsigned)n, (unsigned)flag);

  // Checksum: soma dos 3 últimos dígitos do corpo, módulo 100.
  unsigned soma = (corpo[16] - '0') + (corpo[17] - '0') + (corpo[18] - '0');
  snprintf(quadro, sizeof(quadro), "***%s%02u###", corpo, soma % 100);
}


void setup() {
  pinMode(PIN_LED, OUTPUT);
  Serial.begin(115200);

  if (!radio.init()) {
    Serial.println(F("ERRO: radio RH_ASK nao inicializou"));
    while (true) {  // erro: LED pisca devagar para sempre
      digitalWrite(PIN_LED, !digitalRead(PIN_LED));
      delay(1000);
    }
  }

  Serial.println(F("SPINO T1 - transmissor de teste"));
  Serial.print(F("Semente=")); Serial.print(SEMENTE);
  Serial.print(F(" | Quadros=")); Serial.print(TOTAL_QUADROS);
  Serial.print(F(" | Intervalo_ms=")); Serial.println(INTERVALO_MS);

  // Espera inicial: tempo para o operador se afastar / conferir o receptor.
  unsigned long inicio = millis();
  while (millis() - inicio < ESPERA_INICIAL_MS) {
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
    delay(100);
  }
  digitalWrite(PIN_LED, LOW);
  proximoEnvio = millis();
}


void loop() {
  if (enviados >= TOTAL_QUADROS) {
    digitalWrite(PIN_LED, HIGH);  // terminou
    return;
  }

  // Intervalo fixo entre o INÍCIO de dois quadros (não depende do tempo de ar).
  if ((long)(millis() - proximoEnvio) < 0) return;
  proximoEnvio += INTERVALO_MS;

  enviados++;
  montarQuadro(enviados);

  unsigned long t0 = micros();
  radio.send((uint8_t *)quadro, TAMANHO_QUADRO);
  radio.waitPacketSent();
  unsigned long tempoArUs = micros() - t0;

  digitalWrite(PIN_LED, enviados % 2);

  // Só para conferência na bancada (Monitor Serial a 115200 baud).
  Serial.print(F("seq="));
  Serial.print(enviados);
  Serial.print(' ');
  Serial.print(quadro);
  Serial.print(F(" tempo_ar_ms="));
  Serial.println(tempoArUs / 1000.0, 1);

  if (enviados == TOTAL_QUADROS) Serial.println(F("FIM: todos os quadros enviados."));
}
