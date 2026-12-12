// Transmissor PC -> robo com ESP8266 (NodeMCU / Wemos D1 mini). Versao 10/12 para o robo ESP32 DevKit + L298N.
// Placa na Arduino IDE: "NodeMCU 1.0 (ESP-12E Module)" (pacote esp8266 by ESP8266 Community).
// Cada linha recebida pela USB vai ao robo por ESP-NOW (broadcast, canal 1);
// o que o robo responde volta para a USB.
//
// MUDANCA em relacao ao original: o botao FLASH (GPIO0) mandava "stop" a cada 20 ms enquanto
// estivesse LOW. Se o pino ficar baixo (botao agarrado, fio no GND), o robo recebia "stop" sem parar,
// os comandos do PC se perdiam e a porta serial ficava inundada de "stopping".
// Agora a parada de emergencia dispara UMA vez por aperto (com debounce) e um botao que ja
// estava LOW na partida e ignorado ate ser solto.

#include <ESP8266WiFi.h>
#include <espnow.h>

const uint8_t CHANNEL = 1;
const int     PIN_BUTTON = 0;   // botao FLASH
const int     PIN_LED = 2;      // LED da placa (aceso em LOW)

uint8_t broadcast_mac[6] = { 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF };

const size_t RX_SIZE = 1024;
volatile char rx_buf[RX_SIZE];
volatile size_t rx_head = 0, rx_tail = 0;

volatile uint32_t rx_pacotes = 0;

static void rx_put(char c){
  size_t next = (rx_head + 1) % RX_SIZE;
  if( next == rx_tail ) return;
  rx_buf[rx_head] = c;
  rx_head = next;
}

void on_receive(uint8_t *mac, uint8_t *data, uint8_t size){
  rx_pacotes++;
  for( int i=0; i<size; i++ ) rx_put((char)data[i]);
  // o robo ESP32 manda cada resposta sem quebra de linha: separa um pacote do outro
  if( size == 0 || data[size-1] != '\n' ) rx_put('\n');
}

void send_line( String msg ){
  msg.trim();
  if( msg.length() == 0 ) return;
  msg += "\r\n";
  size_t len = msg.length() > 250 ? 250 : msg.length();
  esp_now_send( broadcast_mac, (uint8_t*)msg.c_str(), len );
}

// botao: debounce + borda de descida
bool botao_liberado = false;        // so arma depois de ver o pino em HIGH por um tempo
unsigned long t_mudou = 0;
bool estavel = true;                // true = HIGH (solto)

void parada_de_emergencia(){
  digitalWrite(PIN_LED, LOW);
  Serial.println("[TX] parada de emergencia (botao FLASH)");
  send_line("pid.auto 0 stop");
  delay(20);
  send_line("pid.auto 0 stop");
  digitalWrite(PIN_LED, HIGH);
}

void le_botao(){
  bool agora = digitalRead(PIN_BUTTON);
  if( agora != estavel ){
    if( millis() - t_mudou > 40 ){          // 40 ms estavel: valido
      estavel = agora;
      if( estavel == LOW && botao_liberado ) parada_de_emergencia();
      if( estavel == HIGH ) botao_liberado = true;
    }
  }else{
    t_mudou = millis();
  }
}

void setup(){
  Serial.begin(115200);
  Serial.setTimeout(20);

  pinMode(PIN_BUTTON, INPUT_PULLUP);
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, HIGH);

  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setSleepMode(WIFI_NONE_SLEEP);
  WiFi.disconnect();
  wifi_set_channel(CHANNEL);

  if( esp_now_init() != 0 ){
    Serial.println("[Erro] ao iniciar o ESP-NOW");
    return;
  }
  esp_now_set_self_role(ESP_NOW_ROLE_COMBO);
  esp_now_register_recv_cb(on_receive);
  esp_now_add_peer(broadcast_mac, ESP_NOW_ROLE_COMBO, CHANNEL, NULL, 0);

  estavel = digitalRead(PIN_BUTTON);
  botao_liberado = (estavel == HIGH);
  Serial.println("\nTX bridge init");
  if( !botao_liberado ) Serial.println("[TX] aviso: botao FLASH (GPIO0) esta em LOW; parada de emergencia desativada ate soltar");
}

void loop(){
  le_botao();

  if( Serial.available() > 0 ){
    String linha = Serial.readStringUntil('\n');
    linha.trim();
    if( linha == "tx.ping" || linha == "ping" ) Serial.println("[TX] pong");
    else if( linha == "tx.mac" ) Serial.printf("[TX ESP8266] MAC %s | canal %d | rx do robo=%u\n", WiFi.macAddress().c_str(), wifi_get_channel(), (unsigned)rx_pacotes);
    else send_line( linha );
  }

  while( rx_tail != rx_head ){
    Serial.write( rx_buf[rx_tail] );
    rx_tail = (rx_tail + 1) % RX_SIZE;
  }
}
