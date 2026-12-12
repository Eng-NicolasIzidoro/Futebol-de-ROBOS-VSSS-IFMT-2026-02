#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_wifi.h>
#include <esp_system.h>
#include <esp_arduino_version.h>
#include <errno.h>
#include <ctype.h>
#include <stdlib.h>
#include <string.h>

// ESP32 classico/WROOM: GPIOs 32,33,25,26. Ponte H de duas entradas por motor.
const bool MODO_AP = false; // true: ligacao direta. false: conecta a Dalla.
const char* REDE_AP = "Futebol_ESP32";
const char* SENHA_AP = "12345678";
const int CANAL_AP = 6; // Pode testar 1 ou 11 se houver interferencia.
const char* SSID = "Dalla";
const char* SENHA = "12345678";
const uint16_t PORTA = 4210;
const uint32_t TIMEOUT_MS = 500; // Parada apos meio segundo sem comando valido.
const uint32_t REVERSAO_MS = 100;
const int PINOS[4] = {32,33,25,26};
const bool INVERTER_ESQUERDO = false;
const bool INVERTER_DIREITO = false;
WiFiUDP udp;
bool redeAtiva = false;
uint32_t tentativa = 0, ultimoLog = 0, timeouts = 0;
int motivoReset;

struct Motor {
  int frente, re, sentido = 0;
  bool desligado = true;
  uint32_t desde = 0;
};
Motor motorE = {0,1};
Motor motorD = {2,3};
int alvoE = 0, alvoD = 0;

void pwm(int indice, int valor) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(PINOS[indice], valor);
#else
  ledcWrite(indice, valor);
#endif
}
void motor(Motor &m, int alvo) {
  int sentido = (alvo > 0) - (alvo < 0);
  if (!sentido || (m.sentido && sentido != m.sentido)) {
    pwm(m.frente,0); pwm(m.re,0);
    if (!m.desligado) { m.desde=millis(); m.desligado=true; }
    if (!sentido || millis()-m.desde < REVERSAO_MS) return;
  }
  // Entrada oposta sempre zerada antes de aplicar PWM.
  if (sentido > 0) { pwm(m.re,0); pwm(m.frente,abs(alvo)); }
  else { pwm(m.frente,0); pwm(m.re,abs(alvo)); }
  m.sentido=sentido; m.desligado=false;
}
void parar() {
  alvoE=alvoD=0;
  motor(motorE,0); motor(motorD,0);
}

bool sessao = false, liberado = false;
char dono[9] = {0}, desafio[9] = {0};
IPAddress ipDono;
uint16_t portaDono=0;
uint32_t ultimaSeq=0, ultimoComando=0;
void encerrar() {
  parar(); sessao=false; liberado=false;
  dono[0]=desafio[0]=0; ultimaSeq=0;
}
bool hexadecimal(const char* s) {
  if (strlen(s)!=8) return false;
  for (int i=0;i<8;i++) if (!isxdigit((unsigned char)s[i])) return false;
  return true;
}
bool numero(const char* s, long minimo, long maximo, long &v) {
  if (!s[0] || !(s[0]=='-' || isdigit((unsigned char)s[0]))) return false;
  char* fim; errno=0; v=strtol(s,&fim,10);
  return errno!=ERANGE && *fim==0 && v>=minimo && v<=maximo;
}
void responder(const char* texto) {
  udp.beginPacket(ipDono,portaDono); udp.write((const uint8_t*)texto,strlen(texto)); udp.endPacket();
}
void pronto() {
  char b[64]; snprintf(b,sizeof(b),"READY,%s,%s",dono,desafio); responder(b);
}
void processar(char* b, IPAddress ip, uint16_t porta) {
  // Descoberta nao toma controle nem altera os motores ou o dono da sessao.
  if (!strcmp(b,"DISCOVER_FUTEBOL_V2")) {
    const char* resposta="FUTEBOL_V2";
    udp.beginPacket(ip,porta);
    udp.write((const uint8_t*)resposta,strlen(resposta));
    udp.endPacket();
    return;
  }
  // Separacao estrita; campos vazios e excedentes sao rejeitados.
  char* campos[7]; int n=1; campos[0]=b;
  for (char* c=b;*c;c++) if (*c==',') {
    if (n>=7) return;
    *c=0; campos[n++]=c+1;
  }
  for(int i=0;i<n;i++) if (!campos[i][0]) return;
  if (n==2 && !strcmp(campos[0],"HELLO") && hexadecimal(campos[1])) {
    if (sessao) {
      if (ip==ipDono && porta==portaDono && !strcmp(campos[1],dono)) pronto();
      return; // Outro cliente nao toma controle de uma sessao ativa.
    }
    parar(); ipDono=ip; portaDono=porta;
    strcpy(dono,campos[1]); snprintf(desafio,sizeof(desafio),"%08lx",(unsigned long)esp_random());
    ultimaSeq=0; ultimoComando=millis(); liberado=false; sessao=true;
    pronto(); return;
  }
  if (!sessao || n!=6 || strcmp(campos[0],"CMD") || ip!=ipDono || porta!=portaDono ||
      strcmp(campos[1],dono) || strcmp(campos[2],desafio)) return;
  long seq,e,d;
  if (!numero(campos[3],1,2147483647L,seq) || !numero(campos[4],-255,255,e) ||
      !numero(campos[5],-255,255,d) || (uint32_t)seq<=ultimaSeq) return;
  if (!liberado && (e || d)) return; // Primeiro comando obrigatoriamente zero.
  liberado=true; ultimaSeq=seq; ultimoComando=millis(); alvoE=e; alvoD=d;
  char ack[160];
  snprintf(ack,sizeof(ack),"ACK,%s,%s,%lu,%ld,%ld,%d,%lu,%d,%lu",
    dono,desafio,(unsigned long)ultimaSeq,e,d,MODO_AP?0:WiFi.RSSI(),
    (unsigned long)millis(),motivoReset,(unsigned long)timeouts);
  responder(ack);
}
void setup() {
  Serial.begin(115200);
  setCpuFrequencyMhz(240);
  for(int i=0;i<4;i++) { pinMode(PINOS[i],OUTPUT); digitalWrite(PINOS[i],LOW); }
  for(int i=0;i<4;i++) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
    if (!ledcAttach(PINOS[i],1000,8)) {
      Serial.println("ERRO PWM; motores bloqueados"); while(true) delay(1000);
    }
#else
    ledcSetup(i,1000,8); ledcAttachPin(PINOS[i],i);
#endif
    pwm(i,0);
  }
  motivoReset=(int)esp_reset_reason();
  Serial.printf("BOOT V3 CPU=%u MHz reset=%d brownout=%d\n",getCpuFrequencyMhz(),motivoReset,(int)ESP_RST_BROWNOUT);
  WiFi.setHostname("esp-futebol-v3");
  if(MODO_AP) {
    WiFi.mode(WIFI_AP);
    if(!WiFi.softAP(REDE_AP,SENHA_AP,CANAL_AP,0,1)) {
      Serial.println("ERRO AP"); while(true) delay(1000);
    }
  } else {
    WiFi.mode(WIFI_STA); WiFi.setAutoReconnect(true); WiFi.begin(SSID,SENHA);
  }
  WiFi.setSleep(false);
  esp_err_t ps=esp_wifi_set_ps(WIFI_PS_NONE);
  // Potencia permitida pela API; configuracao regulatoria continua sendo aplicada pelo driver.
  bool tx=WiFi.setTxPower(WIFI_POWER_19_5dBm);
  Serial.printf("WiFi sem sleep: %d | potencia solicitada 19.5 dBm: %d\n",(int)ps,(int)tx);
}
void loop() {
  bool online=MODO_AP || WiFi.status()==WL_CONNECTED;
  if(!online) {
    encerrar();
    if(redeAtiva) { udp.stop(); redeAtiva=false; Serial.println("WIFI PERDIDO"); }
    if(millis()-tentativa>10000) { tentativa=millis(); WiFi.reconnect(); }
    delay(1); return;
  }
  if(!redeAtiva) {
    if(!udp.begin(PORTA)) { parar(); delay(10); return; }
    redeAtiva=true;
    WiFi.setSleep(false);
    esp_wifi_set_ps(WIFI_PS_NONE);
    Serial.print("IP: "); Serial.println(MODO_AP?WiFi.softAPIP():WiFi.localIP());
    Serial.printf("UDP %u | rede %s | timeout %lu ms\n",PORTA,MODO_AP?REDE_AP:SSID,(unsigned long)TIMEOUT_MS);
  }
  if(sessao && millis()-ultimoComando>TIMEOUT_MS) {
    timeouts++; Serial.println("TIMEOUT: motores parados; sessao encerrada"); encerrar();
  }
  // Quantidade limitada para nao bloquear o watchdog sob trafego excessivo.
  for(int i=0;i<12;i++) {
    int tamanho=udp.parsePacket(); if(!tamanho) break;
    IPAddress ip=udp.remoteIP(); uint16_t porta=udp.remotePort();
    if(tamanho>=128) { udp.flush(); continue; }
    char b[128]; int l=udp.read(b,sizeof(b)-1);
    if(l!=tamanho || l<=0) continue;
    bool valido=true;
    for(int j=0;j<l;j++) if(b[j]<32 || b[j]>126) { valido=false; break; }
    b[l]=0; if(valido) processar(b,ip,porta);
  }
  motor(motorE,INVERTER_ESQUERDO?-alvoE:alvoE);
  motor(motorD,INVERTER_DIREITO?-alvoD:alvoD);
  if(millis()-ultimoLog>2000) {
    ultimoLog=millis();
    Serial.printf("DIAG uptime=%lu sessao=%d E=%d D=%d rssi=%d clientesAP=%u timeouts=%lu\n",
      (unsigned long)millis(),sessao,alvoE,alvoD,MODO_AP?0:WiFi.RSSI(),
      MODO_AP?WiFi.softAPgetStationNum():0,(unsigned long)timeouts);
  }
  delay(1);
}
