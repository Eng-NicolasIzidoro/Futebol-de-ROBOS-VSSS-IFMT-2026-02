# Versao ESP32 padrao + 1 ponte H (10/12)

A versao anterior (ESP32-S3 SuperMini + TB6612 + MPU6500) ficou intacta em `projeto_vsss_s3`
e tambem num zip: `BACKUP_projeto_vsss_s3_2026-12-10.zip`.

Esta pasta e uma copia do software do PC + firmware novo do robo:
- `firmware/robo_esp32_devkit/` -> robo com ESP32 DevKit (WROOM-32) + ponte H
- `firmware/transmissor_esp32_pc/` -> o mesmo transmissor de antes (ESP32 no USB do PC, ESP-NOW canal 1)

## Escolhas no topo do robo_esp32_devkit.ino
- `PONTE_H_TIPO` 3 = L298N ligada IGUAL ao robo dos amigos (padrao) | 2 = L298N com ENA/ENB | 1 = TB6612FNG
- `USAR_IMU` 0 = sem MPU (padrao), 1 = com MPU em SDA 21 / SCL 22

## Ligacao ESP32 DevKit -> L298N (tipo 3, igual aos amigos)
| ESP32 | L298N | Funcao |
|---|---|---|
| GPIO32 | IN1 | motor esquerdo frente |
| GPIO33 | IN2 | motor esquerdo re |
| GPIO25 | IN3 | motor direito frente |
| GPIO26 | IN4 | motor direito re |
| GND | GND | GND comum |
Jumpers pretos de ENA e ENB: COLOCADOS. Jumper amarelo do 5V: colocado.
Motor esquerdo em OUT1/OUT2, motor direito em OUT3/OUT4.

Alimentacao: bateria 7,4V -> chave -> borne 12V da L298N e entrada do step-down (ajustado em 5,0V).
Saida do step-down -> VIN e GND do ESP32. Borne 5V da L298N fica livre. Todos os GND juntos.
Guia completo: https://claude.ai/artifact/VDbh3zfbWDUZSCdz4pRgC4

Codigo original dos amigos (Wi-Fi UDP, sem transmissor) guardado em `referencia_amigos/`.
O nosso usa ESP-NOW com o ESP32 transmissor no PC, como antes.

## Como o robo dos amigos e montado (pelas fotos de 10/12)
- ESP32 DevKit 38 pinos + uma ponte H vermelha com bornes azuis (parece L298N) + 2 motores com reducao
- 2 pilhas 18650 em serie (7,4V) num suporte, sem step-down e sem IMU
- O ESP32 provavelmente e alimentado pela saida 5V da propria ponte H (jumper amarelo = regulador 5V ligado)
- Tampa com etiquetas de cor (azul, laranja, roxo) para a camera

## Primeiro teste (so 1 robo, rodas no ar)
1. Gravar `robo_esp32_devkit.ino` (placa: "ESP32 Dev Module").
2. Monitor Serial 115200: deve aparecer "[ROBO ESP32 DevKit] Pronto! MAC: ..." e os bipes nos motores.
3. No monitor serial digitar `move 600 600` (as duas rodas pra frente) e `stop`.
   Roda ao contrario? troque AIN1/AIN2 ou BIN1/BIN2 no topo do .ino.
4. Roda so comeca a girar com comando alto? ajuste `motor.dmin 120` (menor) ou `motor.dmin 180`.
5. Depois testar pelo PC via transmissor (teste_pc_robo.py / main_gui.py), igual antes.
