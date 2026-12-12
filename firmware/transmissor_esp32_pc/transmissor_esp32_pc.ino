// ================================================================================
// TRANSMISSOR ESTAÇÃO BASE (PC -> ESP-NOW)
// Placa: ESP32 classico (DevKit) conectada via USB ao Computador
// Comunicacao ESP-NOW no canal 1, com pacotes broadcast para o robo.
// ================================================================================

#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <nvs_flash.h>
#include "soc/soc.h"
#include "soc/rtc_cntl_reg.h"
#include "esp_private/brownout.h"
#include "hal/brownout_ll.h"

uint8_t broadcastAddress[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

#if CONFIG_IDF_TARGET_ESP32C3
  #define PIN_BOOT_STOP 9   // Botão BOOT no ESP32-C3 é GPIO 9
#else
  #define PIN_BOOT_STOP 0   // Botão BOOT no ESP32 / ESP32-S3 é GPIO 0
#endif

#define RX_MAX 1500
static char rx_buf[RX_MAX];
static volatile int rx_len = 0;
volatile uint32_t rx_pacotes = 0;   // pacotes recebidos do robo (comando mac mostra)
portMUX_TYPE espnowTxMux = portMUX_INITIALIZER_UNLOCKED;
bool espnow_ready = false;

#if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
void OnDataRecv(const esp_now_recv_info_t *info, const uint8_t *incomingData, int len) {
#else
void OnDataRecv(const uint8_t *mac, const uint8_t *incomingData, int len) {
#endif
  if (len <= 0 || len > 250) return;
  rx_pacotes++;
  portENTER_CRITICAL(&espnowTxMux);
  if (rx_len + len + 1 < RX_MAX) {      // buffer fixo: nao aloca memoria com as interrupcoes desligadas
    memcpy(rx_buf + rx_len, incomingData, len);
    rx_len += len;
    rx_buf[rx_len++] = '\n';
  }
  portEXIT_CRITICAL(&espnowTxMux);
}

bool ensure_espnow_started() {
  if (espnow_ready) return true;

  Serial.println("[TX 1/3] Iniciando NVS...");
  Serial.flush();
  esp_err_t ret = nvs_flash_init();
  if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
    nvs_flash_erase();
    nvs_flash_init();
  }

#if CONFIG_IDF_TARGET_ESP32C3
  Serial.println("[TX 2/3] Ligando radio 2.4GHz (ESP32-C3: 8.5 dBm, Canal 1)...");
#else
  Serial.println("[TX 2/3] Ligando radio 2.4GHz em potencia normal (19.5 dBm, Canal 1)...");
#endif
  Serial.flush();
  esp_brownout_disable();
  brownout_ll_intr_enable(false);
  brownout_ll_bod_enable(false);
  WiFi.mode(WIFI_STA);
#if CONFIG_IDF_TARGET_ESP32C3
  WiFi.setTxPower(WIFI_POWER_8_5dBm);   // placas C3 mini: antena pequena falha em 19,5 dBm
#else
  WiFi.setTxPower(WIFI_POWER_19_5dBm);
#endif
  WiFi.disconnect();
  esp_wifi_set_channel(1, WIFI_SECOND_CHAN_NONE);

  Serial.println("[TX 3/3] Iniciando ESP-NOW...");
  Serial.flush();
  if (esp_now_init() != ESP_OK) {
    Serial.println("[ERRO] Falha ao inicializar ESP-NOW!");
    return false;
  }

  esp_now_register_recv_cb(OnDataRecv);

  esp_now_peer_info_t peerInfo = {};
  memcpy(peerInfo.peer_addr, broadcastAddress, 6);
  peerInfo.channel = 0;
  peerInfo.encrypt = false;

  if (esp_now_add_peer(&peerInfo) != ESP_OK) {
    Serial.println("[ERRO] Falha ao registrar peer Broadcast!");
    return false;
  }

  espnow_ready = true;
  Serial.println("[TX OK] ESP-NOW Pronto! MAC: " + WiFi.macAddress());
  return true;
}

bool send_espnow(const String &msg) {
  if (!ensure_espnow_started()) return false;
  if (msg.length() == 0) return false;
  int len = min((int)msg.length(), 249);
  esp_err_t res = esp_now_send(broadcastAddress, (const uint8_t *)msg.c_str(), len);
  return (res == ESP_OK);
}

void process_pc_command(String msg) {
  msg.trim();
  if (msg.length() == 0) return;

  if (msg == "ping") {
    Serial.printf("[TX] PONG! Serial 100%% estavel (%d MHz)\n", getCpuFrequencyMhz());
  } else if (msg == "tx.mac" || msg == "mac") {
    ensure_espnow_started();
    Serial.println("[TX] MAC Estacao Base: " + WiFi.macAddress() + " | ESP-NOW: " + String(espnow_ready ? "OK" : "FALHA") + " | rx do robo=" + String((unsigned)rx_pacotes) + " | canal=" + String(WiFi.channel()));
  } else if (msg.startsWith("tx.pot")) {
    // tx.pot <quartos de dBm>, ex.: tx.pot 34 = 8.5 dBm, tx.pot 78 = 19.5 dBm
    ensure_espnow_started();
    int q = msg.substring(6).toInt();
    if (q > 0) WiFi.setTxPower((wifi_power_t)constrain(q, 8, 84));
    Serial.println("[TX] potencia=" + String((int)WiFi.getTxPower()) + " (quartos de dBm)");
  } else {
    bool ok = send_espnow(msg + "\n");
    Serial.printf("[TX -> ESPNOW] %s (%s)\n", msg.c_str(), ok ? "OK" : "ERRO");
  }
}

void disable_all_brownout() {
  esp_brownout_disable();
  brownout_ll_intr_enable(false);
  brownout_ll_bod_enable(false);
#ifdef RTC_CNTL_BROWN_OUT_REG
  WRITE_PERI_REG(RTC_CNTL_BROWN_OUT_REG, 0);
#endif
}

void setup() {
  // Mantem a frequencia padrao da CPU e inicia a porta serial USB.
  disable_all_brownout();

  Serial.begin(115200);
  Serial.setTimeout(10);
  pinMode(PIN_BOOT_STOP, INPUT_PULLUP);

  delay(200);
  Serial.printf("[TX BOOT] Serial pronta em %d MHz (Normal)!\n", getCpuFrequencyMhz());
  ensure_espnow_started();
}

void loop() {
  // o driver as vezes ignora a potencia do setup(): reaplica uma vez ~2 s depois do boot
  static bool pot_ok = false;
  if (!pot_ok && espnow_ready && millis() > 2000) {
  #if CONFIG_IDF_TARGET_ESP32C3
    WiFi.setTxPower(WIFI_POWER_8_5dBm);   // placas C3 mini: antena pequena falha em 19,5 dBm
  #else
    WiFi.setTxPower(WIFI_POWER_19_5dBm);
  #endif
    pot_ok = true;
  }

  if (digitalRead(PIN_BOOT_STOP) == LOW) {
    Serial.println("[TX] Parada de emergencia acionada!");
    send_espnow("pid.auto 0 bot.stop\n");
    delay(50);
    send_espnow("pid.auto 0 bot.stop\n");
    delay(200);
  }

  if (Serial.available() > 0) {
    process_pc_command(Serial.readStringUntil('\n'));
  }

  static char saida[RX_MAX];
  int n = 0;
  portENTER_CRITICAL(&espnowTxMux);
  if (rx_len > 0) {
    n = rx_len;
    memcpy(saida, rx_buf, n);
    rx_len = 0;
  }
  portEXIT_CRITICAL(&espnowTxMux);
  if (n > 0) {
    saida[n] = 0;
    Serial.print(saida);
  }
}
