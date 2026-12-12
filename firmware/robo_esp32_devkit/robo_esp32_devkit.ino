// ================================================================================
// FIRMWARE DO ROBÔ VSSS - ESP32 PADRAO (DevKit WROOM-32) + UMA PONTE H (+ MPU opcional)
// Arquitetura simplificada: so o ESP32 e a ponte H no robo.
// Alimentação: bateria 2S (7,4V) no VM/12V da ponte H; ESP32 pelo VIN (5V do step-down ou do 5V do L298N).
// Versao anterior (ESP32-S3 SuperMini) continua intacta em projeto_vsss_s3.
// ARQUIVO UNICO: nao precisa de nenhum .h nem biblioteca externa. Placa: "ESP32 Dev Module".
// Compatível 100% com os comandos enviados pelo main.py no computador!
// ================================================================================

#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <nvs_flash.h>
#include <esp_task_wdt.h>
#include <esp_system.h>
#include <Wire.h>
#include <Preferences.h>

// ================================================================================
// (antes no arquivo PonteH.h - agora tudo fica neste unico .ino)
// ================================================================================
// DRIVER DE PONTE H GENERICA PARA 2 MOTORES DC (ESP32 DevKit)
// Serve para TB6612FNG (com pino STBY) e L298N (sem STBY: passe PONTEH_SEM_STBY).
// Ligacao equivalente:  TB6612: PWMA AIN1 AIN2 / PWMB BIN1 BIN2 / STBY
//                       L298N : ENA  IN1  IN2  / ENB  IN3  IN4  (tire os jumpers de ENA/ENB)
//                       L298N modo dos amigos: so IN1..IN4 com PWM, jumpers ENA/ENB colocados
//                       (passe PONTEH_SEM_PINO no lugar de PWMA/PWMB e de STBY)
// Baseado no TB6612FNG.h do projeto_vsss_s3 (soft-start, ganho por roda, zona morta).
// ================================================================================

#ifndef PONTEH_H
#define PONTEH_H

#define PONTEH_SEM_STBY 255
#define PONTEH_SEM_PINO 255   // passe como pino PWMA/PWMB para o modo "PWM nos IN" (L298N com jumpers ENA/ENB)

#include <Arduino.h>

class PonteH {
private:
  static const int ZONA_MORTA_CMD = 30;  // |comando| abaixo disso = parado
  int DUTY_MIN_L = 150;                  // duty (0..255) em que a roda ESQUERDA comeca a girar (motor.dminl)
  int DUTY_MIN_R = 150;                  // idem roda DIREITA (motor.dminr); motor.dmin muda as duas
  uint8_t pin_ain1, pin_ain2, pin_pwma;
  uint8_t pin_bin1, pin_bin2, pin_pwmb;
  uint8_t pin_stby;
  int last_vl = 0;
  int last_vr = 0;
  float ganho_l = 1.0f;   // ganho da roda esquerda (ajustavel por comando: motor.gl)
  float ganho_r = 1.0f;   // ganho da roda direita (motor.gr): ajustar no robo novo se ele puxar para um lado
  bool frente_inv = false; // motor.frente 1: a frente vira a traseira (troca as rodas e inverte o sentido)
  // SOFT-START: a bateria 2S afunda (<6,5 V) quando os motores partem de uma vez e o LM2596 perde o 5 V
  // (a placa reinicia). Por isso o duty sobe em rampa: RAMPA_DUTY_MS unidades de duty (0..255) por ms.
  float rampa_duty_ms = 1.7f;           // 255 de duty em ~150 ms (ajustavel por comando: motor.rampa)
  int tgt_l = 0, tgt_r = 0;             // duty alvo com sinal (-255..255)
  float cur_l = 0, cur_r = 0;           // duty atual com sinal
  uint32_t t_rampa = 0;
  uint8_t bip_vol = 80; // Duty cycle baixo para emitir som nos motores D20 sem girar a roda

  // Converte comando -1023..1023 em duty com sinal -255..255 (zona morta, DUTY_MIN e ganho da roda)
  int comando_para_duty(int speed, float ganho, int duty_min) {
    speed = constrain(speed, -1023, 1023);
    // Comandos minusculos viram freio (evita tremer o motor sem mover o robo)
    if (abs(speed) < ZONA_MORTA_CMD) return 0;
    // Os D20 deste robo so comecam a girar com ~50% de duty (medido em 09/12); o comando 1..1023 e
    // mapeado para DUTY_MIN..255 e todo comando acima da zona morta ja produz movimento.
    int duty = constrain((int)(map(abs(speed), 0, 1023, duty_min, 255) * ganho + 0.5f), 0, 255);
    return speed > 0 ? duty : -duty;
  }

  void aplica_canal(uint8_t in1, uint8_t in2, uint8_t pwm_pin, int duty_sinal) {
    if (pwm_pin == PONTEH_SEM_PINO) {
      // Modo "PWM nos IN" (igual ao robo dos amigos): a entrada oposta fica em 0.
      // Parado = as duas em 255 (freio, com ENA/ENB no jumper).
      if (duty_sinal > 0)      { analogWrite(in2, 0); analogWrite(in1, duty_sinal); }
      else if (duty_sinal < 0) { analogWrite(in1, 0); analogWrite(in2, -duty_sinal); }
      else                     { analogWrite(in1, 255); analogWrite(in2, 255); }
      return;
    }
    if (duty_sinal > 0) {
      digitalWrite(in1, HIGH);
      digitalWrite(in2, LOW);
      analogWrite(pwm_pin, duty_sinal);
    } else if (duty_sinal < 0) {
      digitalWrite(in1, LOW);
      digitalWrite(in2, HIGH);
      analogWrite(pwm_pin, -duty_sinal);
    } else {
      // Freio: IN1=IN2=HIGH. No TB6612 freia com PWM 0; no L298N o freio precisa do EN em HIGH.
      digitalWrite(in1, HIGH);
      digitalWrite(in2, HIGH);
      analogWrite(pwm_pin, pin_stby == PONTEH_SEM_STBY ? 255 : 0);
    }
  }

  static float aproxima(float atual, float alvo, float passo) {
    if (alvo > atual) return min(alvo, atual + passo);
    return max(alvo, atual - passo);
  }

  void set_stby(int nivel) {
    if (pin_stby == PONTEH_SEM_STBY) return;
    pinMode(pin_stby, OUTPUT);
    digitalWrite(pin_stby, nivel);
  }

public:
  void set_duty_min(int d) { DUTY_MIN_L = DUTY_MIN_R = constrain(d, 0, 250); }
  void set_duty_min_lr(int dl, int dr) { DUTY_MIN_L = constrain(dl, 0, 250); DUTY_MIN_R = constrain(dr, 0, 250); }
  int get_duty_min() { return DUTY_MIN_L; }
  int get_duty_min_l() { return DUTY_MIN_L; }
  int get_duty_min_r() { return DUTY_MIN_R; }

  PonteH(uint8_t ain1, uint8_t ain2, uint8_t pwma,
            uint8_t bin1, uint8_t bin2, uint8_t pwmb,
            uint8_t stby)
      : pin_ain1(ain1), pin_ain2(ain2), pin_pwma(pwma),
        pin_bin1(bin1), pin_bin2(bin2), pin_pwmb(pwmb),
        pin_stby(stby) {}

  void begin() {
    pinMode(pin_ain1, OUTPUT);
    pinMode(pin_ain2, OUTPUT);
    pinMode(pin_bin1, OUTPUT);
    pinMode(pin_bin2, OUTPUT);
    if (pin_pwma != PONTEH_SEM_PINO) pinMode(pin_pwma, OUTPUT);
    if (pin_pwmb != PONTEH_SEM_PINO) pinMode(pin_pwmb, OUTPUT);
    set_stby(HIGH); // Tira o TB6612FNG do modo Standby (no L298N nao faz nada)
    stop();
  }

  // Define a velocidade pedida para os motores esquerdo (vl) e direito (vr) na faixa -1023 a +1023.
  // O duty sobe em rampa: chame update() a cada volta do loop().
  void move(int vl, int vr) {
    set_stby(HIGH);
    last_vl = constrain(vl, -1023, 1023);
    last_vr = constrain(vr, -1023, 1023);
    tgt_l = comando_para_duty(last_vl, ganho_l, DUTY_MIN_L);
    tgt_r = comando_para_duty(last_vr, ganho_r, DUTY_MIN_R);
    if (cur_l == 0 && cur_r == 0) t_rampa = millis();   // partida: a rampa comeca agora
    update();
  }

  // Passo da rampa de duty (soft-start e soft-stop de reversao). Seguro de chamar com frequencia.
  void update() {
    uint32_t agora = millis();
    uint32_t dt = agora - t_rampa;
    if (dt == 0) return;
    if (dt > 20) dt = 20;               // loop() parado nao pode causar salto de duty
    t_rampa = agora;
    float passo = rampa_duty_ms * dt;
    cur_l = aproxima(cur_l, (float)tgt_l, passo);
    cur_r = aproxima(cur_r, (float)tgt_r, passo);
    if (frente_inv) {                  // roda esquerda logica = roda direita fisica, sentido ao contrario
      aplica_canal(pin_ain1, pin_ain2, pin_pwma, -(int)cur_r);
      aplica_canal(pin_bin1, pin_bin2, pin_pwmb, -(int)cur_l);
    } else {
      aplica_canal(pin_ain1, pin_ain2, pin_pwma, (int)cur_l);
      aplica_canal(pin_bin1, pin_bin2, pin_pwmb, (int)cur_r);
    }
  }

  float duty_l() { return cur_l; }
  float duty_r() { return cur_r; }
  void set_rampa(float duty_por_ms) { rampa_duty_ms = constrain(duty_por_ms, 0.2f, 255.0f); }
  float get_rampa() { return rampa_duty_ms; }

  void set_ganho(float gl, float gr) { ganho_l = constrain(gl, 0.3f, 3.0f); ganho_r = constrain(gr, 0.3f, 3.0f); }
  float get_ganho_l() { return ganho_l; }
  float get_ganho_r() { return ganho_r; }
  void set_frente_inv(bool v) { frente_inv = v; }
  bool get_frente_inv() { return frente_inv; }

  // Freio ativo nas duas rodas (imediato, sem rampa)
  void stop() {
    last_vl = 0;
    last_vr = 0;
    tgt_l = tgt_r = 0;
    cur_l = cur_r = 0;
    aplica_canal(pin_ain1, pin_ain2, pin_pwma, 0);
    aplica_canal(pin_bin1, pin_bin2, pin_pwmb, 0);
  }

  // Desativa a ponte H (motores livres / alta impedância)
  void off() {
    stop();
    set_stby(LOW);
    // L298N sem STBY: EN em 0 (ou IN1=IN2=0 no modo PWM nos IN) deixa as rodas livres
    if (pin_pwma == PONTEH_SEM_PINO) {
      analogWrite(pin_ain1, 0); analogWrite(pin_ain2, 0);
      analogWrite(pin_bin1, 0); analogWrite(pin_bin2, 0);
    } else {
      analogWrite(pin_pwma, 0);
      analogWrite(pin_pwmb, 0);
    }
  }

  int read(int motor_id) {
    return (motor_id == 0) ? last_vl : last_vr;
  }

  void sound_vol(uint8_t vol) {
    bip_vol = constrain(vol * 6, 20, 150);
  }

  // Emite bipes audíveis vibrando as bobinas dos motores D20 em alta frequência
  void bip(uint8_t count = 2, uint16_t duration_ms = 100, uint32_t freq_hz = 2000, int motor_sel = -1) {
    set_stby(HIGH);
    uint32_t half_period_us = max((uint32_t)100, 500000UL / max(freq_hz, (uint32_t)200));

    if (pin_pwma == PONTEH_SEM_PINO) {
      // Modo PWM nos IN: alterna o sentido com duty baixo (som sem girar a roda)
      for (uint8_t c = 0; c < count; c++) {
        uint32_t t_end = millis() + duration_ms;
        bool dir = false;
        while (millis() < t_end) {
          dir = !dir;
          if (motor_sel == -1 || motor_sel == 0) { analogWrite(pin_ain1, dir ? bip_vol : 0); analogWrite(pin_ain2, dir ? 0 : bip_vol); }
          if (motor_sel == -1 || motor_sel == 1) { analogWrite(pin_bin1, dir ? bip_vol : 0); analogWrite(pin_bin2, dir ? 0 : bip_vol); }
          delayMicroseconds(half_period_us);
        }
        stop();
        if (c + 1 < count) delay(duration_ms / 2);
      }
      return;
    }

    for (uint8_t c = 0; c < count; c++) {
      if (motor_sel == -1 || motor_sel == 0) analogWrite(pin_pwma, bip_vol);
      if (motor_sel == -1 || motor_sel == 1) analogWrite(pin_pwmb, bip_vol);

      uint32_t t_end = millis() + duration_ms;
      bool dir = false;
      while (millis() < t_end) {
        dir = !dir;
        if (motor_sel == -1 || motor_sel == 0) {
          digitalWrite(pin_ain1, dir ? HIGH : LOW);
          digitalWrite(pin_ain2, dir ? LOW : HIGH);
        }
        if (motor_sel == -1 || motor_sel == 1) {
          digitalWrite(pin_bin1, dir ? HIGH : LOW);
          digitalWrite(pin_bin2, dir ? LOW : HIGH);
        }
        delayMicroseconds(half_period_us);
      }
      stop();
      if (c + 1 < count) delay(duration_ms / 2);
    }
  }
};

#endif


// ================================================================================
// (antes no arquivo IMU_MPU6500.h - agora tudo fica neste unico .ino)
// ================================================================================
// MÓDULO IMU MPU-6500 (I2C NATIVO) PARA ESP32-S3 SUPER MINI
// Não requer bibliotecas externas! Comunica direto via <Wire.h>.
// Suporta MPU-6500 (WHO_AM_I = 0x70) e também MPU-6050 / MPU-9250 caso necessário.
// Pinos padrão no ESP32-S3 Super Mini: SDA = GPIO 8, SCL = GPIO 9
// ================================================================================

#ifndef IMU_MPU6500_H
#define IMU_MPU6500_H

#include <Arduino.h>
#include <Wire.h>

// Registradores do MPU-6500
#define MPU_REG_SMPLRT_DIV    0x19
#define MPU_REG_CONFIG        0x1A
#define MPU_REG_GYRO_CONFIG   0x1B
#define MPU_REG_ACCEL_CONFIG  0x1C
#define MPU_REG_ACCEL_CONFIG2 0x1D
#define MPU_REG_ACCEL_XOUT_H  0x3B
#define MPU_REG_PWR_MGMT_1    0x6B
#define MPU_REG_WHO_AM_I      0x75

struct imu_vec3_t {
  float x = 0;
  float y = 0;
  float z = 0;
};

struct imu_accel_event_t {
  imu_vec3_t acceleration;
};

struct imu_gyro_event_t {
  imu_vec3_t gyro;
};

struct imu_temp_event_t {
  float temperature = 0;
};

class IMU_class {
private:
  uint8_t i2c_addr = 0x68;
  uint8_t chip_id = 0;

  void writeReg(uint8_t reg, uint8_t val) {
    Wire.beginTransmission(i2c_addr);
    Wire.write(reg);
    Wire.write(val);
    Wire.endTransmission();
  }

  uint8_t readReg(uint8_t reg) {
    Wire.beginTransmission(i2c_addr);
    Wire.write(reg);
    if (Wire.endTransmission(false) != 0) return 0xFF;
    Wire.requestFrom(i2c_addr, (uint8_t)1);
    if (Wire.available()) return Wire.read();
    return 0xFF;
  }

  bool readRaw() {
    Wire.beginTransmission(i2c_addr);
    Wire.write(MPU_REG_ACCEL_XOUT_H);
    if (Wire.endTransmission(false) != 0) return false;

    uint8_t count = Wire.requestFrom(i2c_addr, (uint8_t)14);
    if (count < 14) return false;

    uint8_t buf[14];
    for (int i = 0; i < 14; i++) buf[i] = Wire.read();

    int16_t ax_raw = (int16_t)((buf[0] << 8) | buf[1]);
    int16_t ay_raw = (int16_t)((buf[2] << 8) | buf[3]);
    int16_t az_raw = (int16_t)((buf[4] << 8) | buf[5]);
    int16_t t_raw  = (int16_t)((buf[6] << 8) | buf[7]);
    int16_t gx_raw = (int16_t)((buf[8] << 8) | buf[9]);
    int16_t gy_raw = (int16_t)((buf[10] << 8) | buf[11]);
    int16_t gz_raw = (int16_t)((buf[12] << 8) | buf[13]);

    // Acelerômetro ±8G -> 4096 LSB/g -> m/s²
    const float accel_scale = 9.80665f / 4096.0f;
    a_raw.acceleration.x = ax_raw * accel_scale;
    a_raw.acceleration.y = ay_raw * accel_scale;
    a_raw.acceleration.z = az_raw * accel_scale;

    // Giroscópio ±2000°/s -> 16.4 LSB/(°/s) -> rad/s
    const float gyro_scale = (PI / 180.0f) / 16.4f;
    g_raw.gyro.x = gx_raw * gyro_scale;
    g_raw.gyro.y = gy_raw * gyro_scale;
    g_raw.gyro.z = gz_raw * gyro_scale;

    // Temperatura MPU-6500: (raw / 333.87) + 21.0 °C
    if (chip_id == 0x68) {
      temp_raw.temperature = (t_raw / 340.0f) + 36.53f; // MPU-6050
    } else {
      temp_raw.temperature = (t_raw / 333.87f) + 21.0f; // MPU-6500 / MPU-9250
    }

    return true;
  }

public:
  uint32_t last_ms = 0;
  float kgz = 0;
  float kgz0 = 0;

  imu_accel_event_t a_raw, a;
  imu_gyro_event_t  g_raw, g;
  imu_temp_event_t  temp_raw, temp;

  float gyro_z_angle = 0;
  float ac_z_filter = 9.80665f; // Inicializa em ~1g para não travar testes sem IMU conectada
  bool initialized = false;

  bool begin(int sda_pin = 8, int scl_pin = 9) {
    Wire.begin(sda_pin, scl_pin);
    Wire.setClock(100000); // 100kHz I2C padrao (muito mais estavel em jumpers na bancada)

    // Testa endereço 0x68 (AD0 = GND) e 0x69 (AD0 = VCC)
    uint8_t addrs[2] = {0x68, 0x69};
    bool found = false;
    for (int i = 0; i < 2; i++) {
      i2c_addr = addrs[i];
      chip_id = readReg(MPU_REG_WHO_AM_I);
      // 0x70 = MPU-6500, 0x68 = MPU-6050, 0x71 = MPU-9250, 0x73 = MPU-9255, 0x75/0x98 = clones
      if (chip_id != 0xFF && chip_id != 0x00) {
        found = true;
        break;
      }
    }

    if (!found) {
      Serial.println("[AVISO] MPU-6500 nao encontrado no barramento I2C (0x68/0x69)!");
      initialized = false;
      return false;
    }

    Serial.printf("[OK] IMU detectada no endereco 0x%02X (WHO_AM_I = 0x%02X -> %s)\n",
                  i2c_addr, chip_id, (chip_id == 0x70 ? "MPU-6500" : "Compativel MPU"));

    // Reset e despertar com clock PLL
    writeReg(MPU_REG_PWR_MGMT_1, 0x80);
    delay(100);
    writeReg(MPU_REG_PWR_MGMT_1, 0x01);
    delay(20);

    // Configura DLPF ~20Hz e escalas (±2000 °/s e ±8G)
    writeReg(MPU_REG_SMPLRT_DIV, 0x00);
    writeReg(MPU_REG_CONFIG, 0x04);        // Gyro DLPF 20Hz
    writeReg(MPU_REG_GYRO_CONFIG, 0x18);   // ±2000 deg/s
    writeReg(MPU_REG_ACCEL_CONFIG, 0x10);  // ±8G
    if (chip_id != 0x68) {
      writeReg(MPU_REG_ACCEL_CONFIG2, 0x04); // Accel DLPF 20Hz (específico do MPU-6500)
    }

    delay(50);
    initialized = true;
    last_ms = millis();
    return true;
  }

  // Calibra o offset do eixo Z do giroscópio com o robô parado
  void calibrate() {
    if (!initialized) return;
    Serial.println("[IMU] Calibrando giroscopio MPU-6500... Mantenha o robo parado!");
    float sum_gz = 0;
    int valid = 0;
    const int samples = 200;
    for (int i = 0; i < samples; i++) {
      if (readRaw()) {
        sum_gz += g_raw.gyro.z;
        valid++;
      }
      delay(5);
    }
    if (valid > 0) kgz0 = sum_gz / (float)valid;
    gyro_z_angle = 0;
    last_ms = millis();
    Serial.printf("[IMU] Offset gyro Z calibrado: %.5f rad/s\n", kgz0);
  }

  void update() {
    if (!initialized) return;
    if (!readRaw()) return;

    uint32_t ms = millis();
    a = a_raw;
    g = g_raw;
    temp = temp_raw;

    uint32_t dt = ms - last_ms;
    last_ms = ms;

    g.gyro.z -= kgz0;

    // Filtro passa-baixa na aceleração Z (detecta se o robô está apoiado no campo)
    ac_z_filter = a.acceleration.z * 0.1f + ac_z_filter * 0.9f;

    // Integra velocidade angular Z (rad/s -> rad) com zona morta contra drift
    float gz_clean = (abs(g.gyro.z) < 0.015f) ? 0.0f : g.gyro.z;
    gyro_z_angle += 0.001f * dt * gz_clean;
  }

  uint8_t getChipId() const { return chip_id; }
  uint8_t getAddr() const { return i2c_addr; }

  String str(bool Ac = true, bool G = true, bool Temp = true) {
    String result = "";
    if (Ac) result += (" " + String(a.acceleration.x, 2) + " " + String(a.acceleration.y, 2) + " " + String(a.acceleration.z, 2));
    if (G) result += (" " + String(g.gyro.x, 2) + " " + String(g.gyro.y, 2) + " " + String(g.gyro.z, 2));
    if (Temp) result += (" " + String(temp.temperature, 2));
    return result;
  }
};

IMU_class IMU;

#endif


// ================================================================================
// 1. CONFIGURACAO E PINAGEM DO ESP32 DevKit (WROOM-32, 30 ou 38 pinos)
// ================================================================================

// Qual ponte H / ligacao:
//   1 = TB6612FNG (PWMA/PWMB + STBY)
//   2 = L298N com ENA/ENB no ESP32 (jumpers ENA/ENB retirados)
//   3 = L298N IGUAL AO ROBO DOS AMIGOS: so IN1..IN4 no ESP32 (GPIO 32,33,25,26), jumpers ENA/ENB colocados
#define PONTE_H_TIPO 3

// MPU-6500/6050: 0 = robo sem IMU (giro controlado so pela camera), 1 = com IMU
#define USAR_IMU 0

// NUMERO DESTE ROBO: 1 no robo 1 (38 pinos), 2 no robo 2 (30 pinos). Troque antes de gravar cada um.
// Comando que comeca com "@1 " so o robo 1 obedece; "@2 " so o robo 2; sem "@" (ou "@0 ") todos obedecem.
// Ex.: "@1 move 600 600"  /  "@2 stop"  /  "stop" (para todos)
#define ROBO_ID 1

#if PONTE_H_TIPO == 3
  // Pinagem do esp32_futebol_v3 dos amigos (10/12): esquerdo 32 frente / 33 re, direito 25 frente / 26 re
  #define PIN_AIN1  32  // L298N IN1 -> motor esquerdo frente
  #define PIN_AIN2  33  // L298N IN2 -> motor esquerdo re
  #define PIN_BIN1  25  // L298N IN3 -> motor direito frente
  #define PIN_BIN2  26  // L298N IN4 -> motor direito re
  #define PIN_PWMA  PONTEH_SEM_PINO
  #define PIN_PWMB  PONTEH_SEM_PINO
#else
  // Pinos escolhidos para nao usar pinos de boot (0, 2, 12, 15) nem os de flash (6..11)
  #define PIN_PWMA  25  // TB6612 PWMA  | L298N ENA  -> motor esquerdo (velocidade)
  #define PIN_AIN1  26  // TB6612 AIN1  | L298N IN1
  #define PIN_AIN2  27  // TB6612 AIN2  | L298N IN2
  #define PIN_PWMB  32  // TB6612 PWMB  | L298N ENB  -> motor direito (velocidade)
  #define PIN_BIN1  14  // TB6612 BIN1  | L298N IN3
  #define PIN_BIN2  13  // TB6612 BIN2  | L298N IN4
#endif
#define PIN_STBY  33  // TB6612 STBY (so no tipo 1)

// I2C padrao do ESP32 DevKit (so se USAR_IMU = 1)
#define PIN_I2C_SDA 21
#define PIN_I2C_SCL 22

// Bateria: divisor 22k (no +Bat) / 10k (no GND) no GPIO 34 (ADC1, funciona com o Wi-Fi ligado)
#define PIN_BAT_ADC 34

// LED azul da placa DevKit
#define PIN_LED_BUILTIN 2

#if PONTE_H_TIPO == 1
  #define PIN_STBY_USADO PIN_STBY
#else
  #define PIN_STBY_USADO PONTEH_SEM_STBY
#endif

// Se uma roda girar ao contrario, inverta aqui (sem mexer nos fios). Vale so para o robo com esse ROBO_ID.
// Robo 2: a roda direita girava para tras (testado com as rodas no ar em 2026-12-10).
#define INVERTE_ESQUERDA 0
#define INVERTE_DIREITA  (ROBO_ID == 2)
#if INVERTE_ESQUERDA
  #define PIN_L_FRENTE PIN_AIN2
  #define PIN_L_RE     PIN_AIN1
#else
  #define PIN_L_FRENTE PIN_AIN1
  #define PIN_L_RE     PIN_AIN2
#endif
#if INVERTE_DIREITA
  #define PIN_R_FRENTE PIN_BIN2
  #define PIN_R_RE     PIN_BIN1
#else
  #define PIN_R_FRENTE PIN_BIN1
  #define PIN_R_RE     PIN_BIN2
#endif
PonteH motor(PIN_L_FRENTE, PIN_L_RE, PIN_PWMA,
             PIN_R_FRENTE, PIN_R_RE, PIN_PWMB,
             PIN_STBY_USADO);

// ================================================================================
// 2. MONITORAMENTO DE BATERIA 2S (7,4V)
// ================================================================================
bool voltage_alert = false; // Mude para true quando soldar o divisor de tensão no GPIO 1

float voltage() {
  // Com divisor 22k / 10k (fator 3.2) e referência 3.3V / 4095:
  uint32_t mv = analogReadMilliVolts(PIN_BAT_ADC);
  return (mv * 3.2f) / 1000.0f;
}

// ================================================================================
// 3. CONTROLADOR PID EMBARCADO DE VELOCIDADE ANGULAR (GIROSCÓPIO)
// ================================================================================
float absf(float v) { return (v < 0 ? -v : v); }

class control_pid_t {
public:
  float kp = 100.0f;
  float ki = 1500.0f;
  float kd = 0.8f;
  uint32_t last_ms = 0;
  float last_erro = 0;
  float P = 0;
  float I = 0;
  float D = 0;
  float I_MAX = 1.0f;

  float loop(float erro) {
    uint32_t ms = millis();
    uint32_t dt = ms - last_ms;
    if (dt == 0) dt = 1;
    P = erro;
    D = 1000.0f * (erro - last_erro) / (float)dt;
    I = constrain(I + 0.001f * erro * dt, -I_MAX, I_MAX);
    last_erro = erro;
    last_ms = ms;
    return kp * P + I * ki + kd * D;
  }

  void init() {
    I = 0;
    last_erro = 0;
    last_ms = millis();
  }
};

control_pid_t PID_w;

int pid_auto = 0;
float pid_auto_speed = 0; // Velocidade linear desejada (-1023 a 1023)
float pid_auto_angle = 0; // Velocidade angular desejada w (rad/s)
volatile uint32_t last_cmd_ms = 0;
volatile uint32_t rx_pacotes = 0;  // contador de pacotes ESP-NOW recebidos (diagnostico)
volatile uint32_t tx_ok = 0, tx_falha = 0;   // resultado dos envios ESP-NOW (radio.dbg)
volatile bool guarda_dbg = false;  // imprime o estado do guarda a cada 100 ms (comando guarda.dbg 1)

int pid_w(int lin, float w) {
  // Sinal invertido: w > 0 pede giro horario (roda esquerda mais rapida), mas o
  // MPU-6500 com o chip para cima le o giro horario como negativo.
  float w_real = IMU.initialized ? (absf(IMU.g.gyro.z) < 0.01f ? 0.0f : -IMU.g.gyro.z) : 0.0f;
  int dif = IMU.initialized ? (int)PID_w.loop(w - w_real) : (int)(w * 150.0f);
  int vl = 0, vr = 0;

  if (abs(lin) < 200) {
    vl = lin + dif * 0.5f;
    vr = lin - dif * 0.5f;
  } else if (lin > 0) {
    if (dif < 0) {
      vl = lin + dif;
      vr = lin;
    } else {
      vl = lin;
      vr = lin - dif;
    }
  } else {
    if (dif > 0) {
      vl = lin + dif;
      vr = lin;
    } else {
      vl = lin;
      vr = lin - dif;
    }
  }

  vl = constrain(vl, -1023, 1023);
  vr = constrain(vr, -1023, 1023);

  // Proteção de capotamento: só gira se o robô estiver apoiado (ou se o MPU-6500 ainda não estiver conectado)
  if (!IMU.initialized || absf(IMU.ac_z_filter) > 4.0f) {
    motor.move(vl, vr);
  } else {
    motor.stop();
  }

  return dif;
}

// ================================================================================
// 4. INTERPRETADOR DE COMANDOS (COMPATÍVEL COM O PYTHON main.py)
// ================================================================================
// Exemplo de linha que o main.py envia:
// "pid_w.I_MAX 0.05 pid_w.kd 0.7 pid_w.ki 1500 pid.auto 1 pid.auto_speed 500 pid.auto_angle 1.25"
// Ou "pid.auto 0 bot.stop"

void send_espnow_ack(const String &msg);

void parse_commands(String line) {
  line.trim();
  if (line.length() == 0) return;

  // Divide a string por espaços para processar múltiplos comandos na mesma linha
  int pos = 0;
  bool para_mim = true;
  auto next_token = [&]() -> String {
    while (pos < (int)line.length() && isspace(line.charAt(pos))) {
      if (line.charAt(pos) == '\n') para_mim = true;   // linha nova: volta a valer para todos
      pos++;
    }
    int start = pos;
    while (pos < (int)line.length() && !isspace(line.charAt(pos)) && line.charAt(pos) != ';') pos++;
    if (pos < (int)line.length() && line.charAt(pos) == ';') pos++;
    return line.substring(start, pos);
  };

  while (pos < (int)line.length()) {
    String cmd = next_token();
    if (cmd.length() == 0) break;
    if (cmd.charAt(0) == '@') { int alvo = cmd.substring(1).toInt(); para_mim = (alvo == 0 || alvo == ROBO_ID); continue; }
    if (!para_mim) continue;
    last_cmd_ms = millis();

    if (cmd == "bot.stop" || cmd == "stop" || cmd == "motor.stop") {
      pid_auto = 0;
      motor.stop();
      send_espnow_ack("[MOTOR] STOP");
    } else if (cmd == "bot.off" || cmd == "motor.off") {
      pid_auto = 0;
      motor.off();
      send_espnow_ack("[MOTOR] OFF (Standby)");
    } else if (cmd == "bot.bip" || cmd == "bip") {
      motor.bip(1, 150, 2000);
      send_espnow_ack("[MOTOR] BIP");
    } else if (cmd == "help") {
      send_espnow_ack("Comandos: move <vl> <vr> | stop | bip | IMU | mac | voltage | reset | motor.gl/gr <g> | motor.dmin/dminl/dminr <d> | motor.frente 0/1 | motor.cfg | motor.salva | motor.padrao | radio.dbg");
    } else if (cmd == "reset") {
      ESP.restart();
    } else if (cmd == "mac" || cmd == "MAC") {
      send_espnow_ack("MAC: " + WiFi.macAddress() + " ROBO_ID=" + String(ROBO_ID));
    } else if (cmd == "voltage" || cmd == "bot.voltage") {
      send_espnow_ack("Bateria: " + String(voltage(), 2) + " V");
    } else if (cmd == "IMU" || cmd == "imu" || cmd == "pid.imu") {
      char buf[160];
      snprintf(buf, sizeof(buf), "IMU(init=%d addr=0x%02X id=0x%02X):%s",
               IMU.initialized ? 1 : 0, IMU.getAddr(), IMU.getChipId(), IMU.str().c_str());
      send_espnow_ack(String(buf));
    } else if (cmd == "radio.dbg") {
      send_espnow_ack("[RADIO] rx=" + String((unsigned)rx_pacotes) + " tx_ok=" + String((unsigned)tx_ok) + " tx_falha=" + String((unsigned)tx_falha) + " canal=" + String(WiFi.channel()) + " mac=" + WiFi.macAddress());
    } else if (cmd == "motor.estado") {
      send_espnow_ack("[ESTADO] vl=" + String(motor.read(0)) + " vr=" + String(motor.read(1)) + " duty=" + String(motor.duty_l(), 0) + "/" + String(motor.duty_r(), 0) +
                      " pid_auto=" + String(pid_auto) + " idade_cmd=" + String((unsigned)(millis() - last_cmd_ms)) + " reset=" + String((int)esp_reset_reason()) + " up=" + String((unsigned)(millis() / 1000)) + "s");
    } else if (cmd == "radio.pot") {
      int q = next_token().toInt();           // potencia em quartos de dBm (8..84), ex.: 34 = 8,5 dBm
      WiFi.setTxPower((wifi_power_t)constrain(q, 8, 84));
      send_espnow_ack("[RADIO] potencia=" + String((int)WiFi.getTxPower()));
    } else if (cmd == "motor.dmin") {
      motor.set_duty_min(next_token().toInt());
      send_espnow_ack("[MOTOR] duty_min esq=" + String(motor.get_duty_min_l()) + " dir=" + String(motor.get_duty_min_r()));
    } else if (cmd == "motor.dminl" || cmd == "motor.dminr") {
      int d = next_token().toInt();
      if (cmd == "motor.dminl") motor.set_duty_min_lr(d, motor.get_duty_min_r());
      else motor.set_duty_min_lr(motor.get_duty_min_l(), d);
      send_espnow_ack("[MOTOR] duty_min esq=" + String(motor.get_duty_min_l()) + " dir=" + String(motor.get_duty_min_r()));
    } else if (cmd == "motor.frente") {
      motor.stop();
      motor.set_frente_inv(next_token().toInt() != 0);
      send_espnow_ack("[MOTOR] frente " + String(motor.get_frente_inv() ? "INVERTIDA" : "normal") + " (motor.salva para gravar)");
    } else if (cmd == "motor.cfg") {
      send_espnow_ack(texto_cfg_motor());
    } else if (cmd == "motor.salva") {
      salva_cfg_motor();
      send_espnow_ack("[MOTOR] SALVO na memoria: " + texto_cfg_motor());
    } else if (cmd == "motor.padrao") {
      Preferences p; p.begin("motor", false); p.clear(); p.putBool("fi", motor.get_frente_inv()); p.end();
      motor.set_ganho(1.0f, 1.0f); motor.set_duty_min(150);   // a frente invertida continua como estava
      send_espnow_ack("[MOTOR] voltou ao padrao: " + texto_cfg_motor());
    } else if (cmd == "motor.rampa") {
      motor.set_rampa(next_token().toFloat());
      send_espnow_ack("[MOTOR] rampa duty/ms=" + String(motor.get_rampa(), 2));
    } else if (cmd == "guarda.dbg") {
      guarda_dbg = (next_token().toInt() != 0);
    } else if (cmd == "pid.dbg") {
      // Bancada: mostra o que o PID do giroscopio faria agora (sem mexer nos motores)
      float gz = IMU.initialized ? IMU.g.gyro.z : 0.0f;
      float w_real = (absf(gz) < 0.01f) ? 0.0f : -gz;
      float err = pid_auto_angle - w_real;
      int dif = (int)(PID_w.kp * err);
      char buf[160];
      snprintf(buf, sizeof(buf), "PIDDBG gz=%.3f w_real=%.3f err=%.3f dif=%d (dif<0: esq mais lenta; dif>0: dir mais lenta)", gz, w_real, err, dif);
      send_espnow_ack(String(buf));
    } else if (cmd == "imu.scan") {
      Wire.end();
      pinMode(PIN_I2C_SDA, INPUT_PULLUP);
      pinMode(PIN_I2C_SCL, INPUT_PULLUP);
      delay(5);
      Serial.printf("[I2C] Nivel ocioso: SDA(GPIO%d)=%d SCL(GPIO%d)=%d\n",
                    PIN_I2C_SDA, digitalRead(PIN_I2C_SDA), PIN_I2C_SCL, digitalRead(PIN_I2C_SCL));
      Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
      Wire.setClock(100000);
      int encontrados = 0;
      for (uint8_t addr = 1; addr < 127; addr++) {
        Wire.beginTransmission(addr);
        if (Wire.endTransmission() == 0) {
          Serial.printf("[I2C] Dispositivo encontrado em 0x%02X\n", addr);
          encontrados++;
        }
      }
      if (encontrados == 0) {
        Serial.println("[I2C] Nenhum dispositivo respondeu nos pinos SDA=21, SCL=22!");
      } else {
        if (IMU.begin(PIN_I2C_SDA, PIN_I2C_SCL)) {
          IMU.calibrate();
          Serial.printf("[I2C] IMU inicializada! ID=0x%02X\n", IMU.getChipId());
        }
      }
    } else if (cmd == "move" || cmd == "bot.move") {
      int vl = next_token().toInt();
      int vr = next_token().toInt();
      pid_auto = 0;
      motor.move(vl, vr);
      send_espnow_ack("[MOTOR] move: vl=" + String(vl) + " vr=" + String(vr));
    } else if (cmd == "motor.gl" || cmd == "motor.gr") {
      float g = next_token().toFloat();
      if (cmd == "motor.gl") motor.set_ganho(g, motor.get_ganho_r());
      else motor.set_ganho(motor.get_ganho_l(), g);
      send_espnow_ack("[MOTOR] ganho esq=" + String(motor.get_ganho_l(), 2) + " dir=" + String(motor.get_ganho_r(), 2));
    } else if (cmd == "pid.auto") {
      pid_auto = next_token().toInt();
      if (pid_auto == 0) motor.stop();
    } else if (cmd == "pid.auto_speed" || cmd == "pid.lin" || cmd == "speed") {
      pid_auto_speed = next_token().toFloat();
    } else if (cmd == "pid.auto_angle" || cmd == "pid.w" || cmd == "w") {
      pid_auto_angle = next_token().toFloat();
    } else if (cmd == "pid_w.kp" || cmd == "kp") {
      PID_w.kp = next_token().toFloat();
    } else if (cmd == "pid_w.ki" || cmd == "ki") {
      PID_w.ki = next_token().toFloat();
    } else if (cmd == "pid_w.kd" || cmd == "kd") {
      PID_w.kd = next_token().toFloat();
    } else if (cmd == "pid_w.I" || cmd == "I") {
      PID_w.I = next_token().toFloat();
    } else if (cmd == "pid_w.I_MAX" || cmd == "Imax") {
      PID_w.I_MAX = next_token().toFloat();
    }
  }
}

// ================================================================================
// 5. RECEPÇÃO E TELEMETRIA SEM FIO ESP-NOW
// ================================================================================
// Fila de tamanho fixo: reservar memoria (String) com as interrupcoes desligadas pode travar o chip
#define FILA_MAX 600
static char fila_cmd[FILA_MAX];
static volatile int fila_len = 0;
portMUX_TYPE espnowMux = portMUX_INITIALIZER_UNLOCKED;
uint8_t broadcastAddress[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
uint8_t txAddress[] = {0xA8, 0x48, 0xFA, 0x65, 0xCF, 0x30};   // transmissor ESP32 do PC (resposta direta com confirmacao)
bool espnow_ok = false;

#if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
void OnDataSent(const wifi_tx_info_t *info, esp_now_send_status_t status) {
#else
void OnDataSent(const uint8_t *mac, esp_now_send_status_t status) {
#endif
  if (status == ESP_NOW_SEND_SUCCESS) tx_ok++; else tx_falha++;
}

void send_espnow_ack(const String &msg) {
  Serial.println(msg);
  if (espnow_ok && msg.length() > 0) {
    String pkt = "[ROBO] " + msg;
    esp_err_t rc = esp_now_send(broadcastAddress, (const uint8_t *)pkt.c_str(), min((int)pkt.length(), 240));
    if (rc != ESP_OK) Serial.printf("[ESPNOW] falha ao enviar resposta: rc=%d\n", (int)rc);
  }
}

#if ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
void OnDataRecv(const esp_now_recv_info_t *info, const uint8_t *incomingData, int len) {
#else
void OnDataRecv(const uint8_t *mac, const uint8_t *incomingData, int len) {
#endif
  if (len <= 0 || len > 250) return;
  rx_pacotes++;
  portENTER_CRITICAL(&espnowMux);
  if (fila_len + len + 1 < FILA_MAX) {
    memcpy(fila_cmd + fila_len, incomingData, len);
    fila_len += len;
    fila_cmd[fila_len++] = '\n';  // separa dois pacotes que chegarem juntos
  }
  portEXIT_CRITICAL(&espnowMux);
}

// ================================================================================
// GUARDA DE SEGURANCA: tarefa propria, independente do loop()
// Se o loop() travar (I2C, radio...) com os motores ligados, o vigia dentro dele nao roda.
// Esta tarefa corta os motores 300 ms depois do ultimo comando recebido.
// ================================================================================
#define GUARDA_MS 300
void guarda_task(void *) {
  for (;;) {
    if ((uint32_t)(millis() - last_cmd_ms) > GUARDA_MS && (motor.read(0) != 0 || motor.read(1) != 0)) {
      motor.stop();
    }
    if (guarda_dbg) {
      static uint32_t t_dbg = 0;
      if (millis() - t_dbg >= 100) {
        t_dbg = millis();
        Serial.printf("GUARDADBG idade=%u vl=%d vr=%d rx=%u\n", (unsigned)(millis() - last_cmd_ms), motor.read(0), motor.read(1), (unsigned)rx_pacotes);
      }
    }
    vTaskDelay(pdMS_TO_TICKS(10));
  }
}

// ================================================================================
// 6. SETUP E LOOP PRINCIPAL
// ================================================================================
// ---- Calibracao das rodas guardada na memoria (NVS): sobrevive a desligar e a regravar o firmware ----
String texto_cfg_motor() {
  return "[CFG] ROBO_ID=" + String(ROBO_ID) + " gl=" + String(motor.get_ganho_l(), 3) + " gr=" + String(motor.get_ganho_r(), 3) +
         " dminl=" + String(motor.get_duty_min_l()) + " dminr=" + String(motor.get_duty_min_r()) +
         " frente=" + String(motor.get_frente_inv() ? 1 : 0);
}
void salva_cfg_motor() {
  Preferences p; p.begin("motor", false);
  p.putFloat("gl", motor.get_ganho_l()); p.putFloat("gr", motor.get_ganho_r());
  p.putInt("dl", motor.get_duty_min_l()); p.putInt("dr", motor.get_duty_min_r());
  p.putBool("fi", motor.get_frente_inv());
  p.end();
}
void carrega_cfg_motor() {
  Preferences p; p.begin("motor", true);
  motor.set_ganho(p.getFloat("gl", 1.0f), p.getFloat("gr", 1.0f));
  motor.set_duty_min_lr(p.getInt("dl", 150), p.getInt("dr", 150));
  motor.set_frente_inv(p.getBool("fi", false));
  p.end();
}

void setup() {
  // A protecao contra queda de tensao fica LIGADA: sem ela o chip pode travar com os motores girando.
  Serial.begin(115200);
  Serial.setTimeout(20);

  // Inicializa NVS (obrigatorio em placas novas de fabrica para o radio Wi-Fi funcionar!)
  esp_err_t ret = nvs_flash_init();
  if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
    nvs_flash_erase();
    nvs_flash_init();
  }

  // Inicializa Wi-Fi em modo Station e ESP-NOW no Canal 1 (potencia padrao normal)
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  esp_wifi_set_channel(1, WIFI_SECOND_CHAN_NONE);
  if (esp_now_init() == ESP_OK) {
    esp_now_register_recv_cb(OnDataRecv);
    esp_now_register_send_cb(OnDataSent);
    esp_now_peer_info_t peerInfo = {};
    memcpy(peerInfo.peer_addr, broadcastAddress, 6);
    peerInfo.channel = 0;
    peerInfo.encrypt = false;
    if (esp_now_add_peer(&peerInfo) == ESP_OK) {
      espnow_ok = true;
    }
    esp_now_peer_info_t peerTx = {};
    memcpy(peerTx.peer_addr, txAddress, 6);
    peerTx.channel = 1;
    peerTx.encrypt = false;
    esp_now_add_peer(&peerTx);
  }

  pinMode(PIN_LED_BUILTIN, OUTPUT);
  analogReadResolution(12);

  // Inicializa a ponte H
  motor.begin();
  carrega_cfg_motor();   // ganhos e duty minimo salvos com motor.salva

  // Teste sonoro rápido dos motores D20 Esquerdo e Direito
  motor.bip(1, 80, 2000, 0);
  delay(40);
  motor.bip(1, 80, 2500, 1);
  delay(40);

  // Inicializa e calibra o MPU nos pinos SDA=21, SCL=22 (so se USAR_IMU = 1)
  // Tenta algumas vezes: depois dos bipes dos motores o MPU as vezes nao responde na primeira tentativa
  for (int tentativa = 0; USAR_IMU && tentativa < 6 && !IMU.initialized; tentativa++) {
    if (tentativa > 0) delay(150);
    if (IMU.begin(PIN_I2C_SDA, PIN_I2C_SCL)) {
      motor.bip(2, 50, 4000);
      IMU.calibrate();
      motor.bip(2, 80, 1500);
    }
  }

  // Aviso sonoro quando o chip reiniciou por defeito: 3 apitos graves e longos
  esp_reset_reason_t motivo = esp_reset_reason();
  if (motivo == ESP_RST_BROWNOUT || motivo == ESP_RST_TASK_WDT || motivo == ESP_RST_INT_WDT ||
      motivo == ESP_RST_WDT || motivo == ESP_RST_PANIC) {
    motor.bip(3, 300, 700);
  }

  // Vigia: se o loop() travar por 2 s, o chip reinicia (e os motores param)
  esp_task_wdt_config_t vigia = {};
  vigia.timeout_ms = 2000;
  vigia.idle_core_mask = 0;
  vigia.trigger_panic = true;
  esp_task_wdt_reconfigure(&vigia);
  enableLoopWDT();

  PID_w.init();
  xTaskCreatePinnedToCore(guarda_task, "guarda", 2048, nullptr, 3, nullptr, 0);
  Serial.println("[ROBO ESP32 DevKit] Pronto! ROBO_ID=" + String(ROBO_ID) + " MAC: " + WiFi.macAddress() + " reset=" + String((int)motivo));
  Serial.println(texto_cfg_motor());
}

void loop() {
  // 1. Atualiza leitura do giroscópio e acelerômetro MPU-6500
  IMU.update();
  motor.update();   // rampa de duty dos motores (soft-start)
  // LED azul: aceso enquanto chegam comandos do PC (ultimos 300 ms)
  digitalWrite(PIN_LED_BUILTIN, (millis() - last_cmd_ms) < 300 ? HIGH : LOW);
  if (USAR_IMU && !IMU.initialized && motor.read(0) == 0 && motor.read(1) == 0) {
    static uint32_t t_imu = 0;
    if (millis() - t_imu > 3000) {
      t_imu = millis();
      if (IMU.begin(PIN_I2C_SDA, PIN_I2C_SCL)) IMU.calibrate();
    }
  }

  // 2. Processa comandos recebidos via ESP-NOW
  String cmd = "";
  portENTER_CRITICAL(&espnowMux);
  static char copia[FILA_MAX];
  int n = fila_len;
  memcpy(copia, fila_cmd, n);
  fila_len = 0;
  portEXIT_CRITICAL(&espnowMux);
  copia[n] = 0;
  if (n > 0) cmd = copia;
  if (cmd.length() > 0) {
    parse_commands(cmd);
  }

  // 3. Processa comandos recebidos via cabo USB (para testes de bancada)
  if (Serial.available() > 0) {
    String cmd = Serial.readStringUntil('\n');
    parse_commands(cmd);
  }

  // 4. Watchdog de segurança: se ficar mais de 500ms sem receber comando do PC, para o robô
  if (pid_auto == 1) {
    if (millis() - last_cmd_ms > 500) {
      pid_auto = 0;
      motor.stop();
    } else {
      pid_w((int)pid_auto_speed, pid_auto_angle);
    }
  }

  // 5. Alerta de bateria LiPo 2S fraca (< 6.8V)
  if (voltage_alert) {
    float vbat = voltage();
    if (vbat > 4.5f && vbat < 6.8f) {
      motor.stop();
      motor.bip(1, 200, 2000);
      motor.bip(1, 200, 4000);
    }
  }
}

