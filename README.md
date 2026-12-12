# Projeto VSSS - Adaptado para ESP32-S3 + TB6612FNG + MPU-6500 + Motores D20

Esta pasta (`projeto_vsss_s3`) contém o sistema completo, limpo e atualizado a partir do projeto base, já configurado para o hardware específico da nossa equipe:

- **No Robô:** `ESP32-S3 Super Mini` + Driver Ponte H `TB6612FNG` + Sensor `MPU-6500` + `DC-DC Step-Down LM2596 (5,0V)` + `Bateria 2S 7,4V` + `2x Motores DC D20`.
- **Na Estação Base (PC):** `ESP32 Clássico (DevKit)` conectado via USB, retransmitindo comandos por **ESP-NOW** + Software em Python (Visão Computacional OpenCV + Controle PID).

---

## 1. O Que Mudou em Relação ao Projeto Original (`Futebol_VSSS-main`)?

### A. Mudanças no Firmware e Hardware (`firmware/`)
| Item | Projeto Original (`Futebol_VSSS-main`) | Nosso Projeto (`projeto_vsss_s3`) | Por que mudou? |
| :--- | :--- | :--- | :--- |
| **Placa do Robô** | ESP32 Clássico (30/38 pinos) | **ESP32-S3 Super Mini** | Placa ultracompacta (22x18mm), ideal para o cubo de 7,5cm do VSSS. Pinagem remapeada para GPIOs 1, 4, 5, 6, 7, 8, 9, 10, 11, 12. |
| **Placa Transmissora (PC)** | ESP32 Clássico + `ESPNOWSerial.h` | **ESP32 Clássico (DevKit)** | Usa a biblioteca oficial `<esp_now.h>` nativa da Espressif, sem depender da biblioteca externa `ESPNOWSerial.h` que não vinha na pasta. |
| **Driver de Motor** | `DRV8833` (4 pinos PWM, máx 10.8V) | **`TB6612FNG`** (7 pinos de controle: `AIN1, AIN2, PWMA, BIN1, BIN2, PWMB, STBY`) | O TB6612FNG possui menor queda de tensão (MOSFET), aguenta melhor os motores **D20 em 7,4V** e tem pino dedicado de PWM e freio eletromagnético (*Short Brake*). Criamos a biblioteca completa [`TB6612FNG.h`](firmware/robo_esp32s3_supermini/TB6612FNG.h) (pois a antiga `DRV8833.h` nem estava no repositório original). |
| **Giroscópio / IMU** | `MPU6050` nos pinos fixos 21/22 + `Adafruit_MPU6050` | **`MPU-6500`** nos pinos **`SDA = GPIO 8`** e **`SCL = GPIO 9`** (I2C nativo via `<Wire.h>`) | A biblioteca `Adafruit_MPU6050` rejeita o chip MPU-6500 (`WHO_AM_I = 0x70`). Criamos [`IMU_MPU6500.h`](firmware/robo_esp32s3_supermini/IMU_MPU6500.h) via I2C nativo sem depender de bibliotecas externas, aceitando MPU-6500 (e compatíveis), sem travar caso teste os motores antes de soldar o sensor. |
| **Alimentação** | Bateria direta sem separação clara | **Bateria 7,4V (2S)** $\to$ **VM do TB6612FNG** (força total nos motores D20) + **DC-DC Step-Down regulado em 5,0V** $\to$ **Pino 5V do ESP32-S3 Super Mini** | Garante que picos de corrente dos motores D20 em 7,4V não reiniciem o ESP32-S3 nem queimem a lógica de 3,3V. |
| **Segurança (Watchdog)** | Sem timeout de perda de rádio | **Watchdog de 500 ms** | Se o computador fechar o programa ou o robô sair do alcance, os motores param sozinhos em 0,5s em vez de o robô bater na parede. |

### B. Mudanças e Correções no Software do Computador (Python)
1. **Correção de Bugs de Versões Recentes do Python (3.10+ / 3.11+ / 3.12+):**
   - Em [`vision_thread.py`](vision_thread.py): Substituído `np.int0` (removido no NumPy 1.24+) por `np.int32` e `np.bool8` por `np.bool_`. O código original travava imediatamente em instalações atuais de Python.
   - Em [`widgets.py`](widgets.py): Substituído `Image.ANTIALIAS` (removido no Pillow 10+) por `Image.Resampling.LANCZOS`.
   - Em [`widgets.py`](widgets.py): Tornado o pacote `ttkthemes` opcional (caso não esteja instalado, usa o tema nativo do Tkinter sem dar erro).
2. **Limpeza de Estrutura:**
   - Removidos arquivos de rascunho (`testando_e_aprendendo/`, `main_no_gyro.py`, PDFs pesados de 50MB e imagens desnecessárias), mantendo apenas os ícones essenciais da interface gráfica.

---

## 2. Esquema Elétrico e Pinagem Completa do Robô

### 2.1. Alimentação (Bateria 7,4V + Step-Down DC-DC)
> [!IMPORTANT]
> **REGRA DE OURO ANTES DE LIGAR O ESP32-S3 SUPER MINI:**
> Antes de soldar a saída do módulo **DC-DC Step-Down** no ESP32-S3 Super Mini, alimente a entrada do Step-Down com a bateria de **7,4V**, meça a saída com um multímetro e gire o trimpot até marcar exatamente **5,0V**!

```mermaid
flowchart LR
    Bat["Bateria LiPo 2S (7,4V a 8,4V)"] -->|"+7,4V direto"| VM["TB6612FNG - Pino VM"]
    Bat -->|"+7,4V"| InStep["DC-DC Step-Down (IN+)"]
    InStep -->|"Saída Ajustada 5,0V (OUT+)"| ESP5V["ESP32-S3 Super Mini (Pino 5V)"]
    ESP5V -->|"Pino 3V3 Regulados"| Logic3V3["TB6612FNG (VCC) + MPU-6500 (VCC)"]
    GND["GND Comum (Todos os GNDs interligados)"] --- Bat & VM & InStep & ESP5V & Logic3V3
```

---

### 2.2. Tabela de Ligações no **ESP32-S3 Super Mini** (Robô)

| Pino do ESP32-S3 Super Mini | Conectado em | Função |
| :--- | :--- | :--- |
| **`5V`** | `OUT+` do Módulo Step-Down (ajustado p/ 5V) | Alimentação do ESP32-S3 Super Mini |
| **`GND`** | `GND` comum (Step-Down, TB6612FNG, MPU-6500) | Referência de terra comum |
| **`3V3`** | `VCC` do TB6612FNG e `VCC` do MPU-6500 | Alimentação lógica 3,3V |
| **`GPIO 4`** | `PWMA` do TB6612FNG | Velocidade PWM do Motor D20 Esquerdo |
| **`GPIO 5`** | `AIN1` do TB6612FNG | Sentido 1 do Motor D20 Esquerdo |
| **`GPIO 6`** | `AIN2` do TB6612FNG | Sentido 2 do Motor D20 Esquerdo |
| **`GPIO 7`** | `STBY` do TB6612FNG | Habilita a ponte H (Standby) |
| **`GPIO 10`** | `BIN1` do TB6612FNG | Sentido 1 do Motor D20 Direito |
| **`GPIO 11`** | `BIN2` do TB6612FNG | Sentido 2 do Motor D20 Direito |
| **`GPIO 12`** | `PWMB` do TB6612FNG | Velocidade PWM do Motor D20 Direito |
| **`GPIO 8`** | `SDA` do MPU-6500 | Dados I2C do Giroscópio/Acelerômetro |
| **`GPIO 9`** | `SCL` do MPU-6500 | Clock I2C do Giroscópio/Acelerômetro |
| **`GPIO 2`** | `NCS` do MPU-6500 | Mantido em `3,3V` (`HIGH`) para ativar modo I2C |
| **`GPIO 1`** *(Opcional)* | Divisor de tensão da bateria (22k$\Omega$ / 10k$\Omega$) | Monitoramento de carga da bateria 7,4V |

**Nas saídas do TB6612FNG:**
- **`VM`**: Vai direto no positivo (**+7,4V**) da bateria (passando pela chave liga/desliga do robô).
- **`AO1` e `AO2`**: Fios do **Motor D20 Esquerdo**.
- **`BO1` e `BO2`**: Fios do **Motor D20 Direito**.

---

## 3. Como Gravar e Usar Quando as Peças Chegarem

### Passo 1: Gravar o ESP32 Clássico (Transmissor do PC)
1. Abra [`firmware/transmissor_esp32_pc/transmissor_esp32_pc.ino`](firmware/transmissor_esp32_pc/transmissor_esp32_pc.ino) na Arduino IDE.
2. Em *Ferramentas (Tools)*:
   - **Board:** `"ESP32 Dev Module"`
   - Selecione a porta COM do transmissor e mantenha a serial em `115200 baud`.
3. Faça o upload e deixe ele conectado no PC.

O transmissor e o robô usam ESP-NOW no canal 1 e enviam pacotes broadcast, portanto não precisam configurar o MAC um do outro.

### Passo 2: Gravar o ESP32-S3 Super Mini (Robô)
1. Não é preciso instalar nenhuma biblioteca externa para o MPU-6500 (`IMU_MPU6500.h` já usa apenas `<Wire.h>` nativo!).
2. Abra [`firmware/robo_esp32s3_supermini/robo_esp32s3_supermini.ino`](firmware/robo_esp32s3_supermini/robo_esp32s3_supermini.ino).
3. Em *Ferramentas (Tools)*:
   - **Board:** `"ESP32S3 Dev Module"` (ou `"LOLIN S3 Mini"`)
   - **USB CDC On Boot:** `"Enabled"` (**Obrigatório no S3 Super Mini!**)
4. Faça o upload.

### Passo 3: Rodar a Visão e Controle no PC
```bash
cd "c:\faculdade\robotica\projeto robotica\projeto_vsss_s3"
pip install opencv-python numpy pyserial pillow ttkthemes
py -3.12 main.py
```

### Gravação pelo Arduino CLI (PowerShell)
Substitua `COMx` pela porta que aparece ao conectar a placa que será gravada. O transmissor é o **ESP32 clássico**; o robô continua sendo o **ESP32-S3 Super Mini**.

```powershell
$cli = "C:\Program Files\Arduino CLI\arduino-cli.exe"
$tx = ".\firmware\transmissor_esp32_pc"
$robot = ".\firmware\robo_esp32s3_supermini"

& $cli compile --fqbn esp32:esp32:esp32 $tx
& $cli upload -p COMx --fqbn esp32:esp32:esp32 $tx

& $cli compile --fqbn esp32:esp32:esp32s3 $robot
& $cli upload -p COMx --fqbn esp32:esp32:esp32s3 $robot
```

Grave cada firmware somente na placa correspondente. O canal ESP-NOW do transmissor e do robô já está definido como 1 nos dois firmwares.

---

## 4. O Que Ainda Podemos Mudar ou Melhorar Depois?

1. **Inversão de Sentido dos Motores D20 via Software:**
   - Quando você montar o robô, se uma roda girar para trás quando deveria girar para frente, **não precisa dessoldar os fios do motor**! Basta inverter `PIN_AIN1` com `PIN_AIN2` (ou `PIN_BIN1` com `PIN_BIN2`) nas linhas 15–20 do [`robo_esp32s3_supermini.ino`](firmware/robo_esp32s3_supermini/robo_esp32s3_supermini.ino).
2. **Controle de 3 Robôs Simultâneos (Goleiro, Zagueiro e Atacante):**
   - Atualmente o `main.py` controla 1 robô principal em campo. Quando vocês montarem o 2º e o 3º robô, podemos adicionar um prefixo de ID no pacote ESP-NOW (`ID 1 ...`, `ID 2 ...`, `ID 3 ...`) para que o transmissor comande os 3 robôs ao mesmo tempo!
3. **Sintonia dos Ganhos PID para os Motores D20 em 7,4V:**
   - Os motores D20 alimentados em 7,4V têm resposta rápida. Pela própria interface gráfica (`main.py`), vocês poderão ajustar `kl` (ganho linear) e `kth` (ganho angular) com os sliders em tempo real.


---

## 5. Visão: bola e robô de qualquer cor (`detector_livre.py`)

Rodar:

```powershell
py -3.12 main.py
```

No menu de detecção, `LIVRE` (padrão) acha a **bola de golfe automaticamente pelo formato** (borda circular, sem cantos, de qualquer cor) e o robô pelo que é diferente do campo. `ETIQUETAS` é o método original por cores.

### A tela
- **Esquerda:** imagem grande. Em *Mostrar* escolha `Detecção`, `Câmera` ou `Máscara`.
- **Direita:** estado da bola e do robô, modos de jogo e as abas `Visão`, `Controle`, `Etiquetas` e `Dados`.
- **Embaixo:** conexão com o ESP32 transmissor.
- A tecla **Esc** para o robô.
- Os ajustes dos controles ficam salvos em `interface_config.json` (menos `vel` e `w`, que sempre abrem zerados).

### Calibrar (modo LIVRE)
1. Escolha a câmera e ajuste `Y0` / `Y fim` até a imagem mostrar só o campo. Ajuste `H` para a altura real, em cm, da área mostrada.
2. *(Recomendado)* Tire tudo do campo e clique **Salvar campo vazio**.
3. *(Opcional)* **Marcar bola** → clique nela. A bola já é achada sozinha; marcar só ensina o tamanho exato, útil se o `H` não estiver certo.
4. **Marcar robô** → clique no meio do robô → clique na direção da **frente** dele.

A calibração fica salva em `calibracao_visao.npz`. Se mudar a câmera, a altura ou o recorte, clique **Apagar marcações** e refaça.

Sem marcar a frente, o robô aparece como `sem frente` e **não recebe comandos de movimento**.

### Se algo falhar
| Sintoma | O que fazer |
| :--- | :--- |
| Objeto não aparece em a vista `Máscara` | Baixe `contraste` |
| Reflexos e sombras aparecem como objetos | Suba `contraste` ou use **Salvar campo vazio** |
| Aparece com um número vermelho em vez de `BOLA`/`ROBO` | É o tamanho medido em cm: ajuste `H` ou marque o objeto |

### Cuidados
- Bola e robô precisam contrastar com o campo (preto no preto não é visível).
- O `H` define quantos pixels tem uma bola de golfe (4,27 cm). Se estiver muito errado, a bola não é reconhecida.
- O topo do robô deve ter algo assimétrico (um adesivo na frente já resolve). Se o topo for todo igual, remarque a frente ao reabrir o programa.
- O modo `LIVRE` controla **um** robô; os outros viram obstáculos. Com vários robôs iguais ele pode trocar um pelo outro, então use `ETIQUETAS` para jogo em time.
