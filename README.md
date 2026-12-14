# Futebol de Robôs VSSS: ESP32 + visão computacional

Sistema completo para jogar **VSSS** (Very Small Size Soccer) com **dois robôs**:
- uma câmera em cima da arena vê os robôs e a bola;
- o programa em Python decide o que cada robô faz;
- um ESP32 ligado no USB do computador envia os comandos aos robôs por **ESP-NOW**.

> 📘 **Como usar no dia a dia:** veja o **[MANUAL.md](MANUAL.md)**. Ele explica como ligar, calibrar, jogar e resolver problemas.

---

## O que ele faz

- **Visão a 30 fps:** acha a bola amarela pela cor, e os robôs 1 e 2 pelas etiquetas coloridas, com posição e direção.
- **Piloto automático**, com botões e teclas de atalho:
  - **ir até a bola** em linha reta: mira parado e depois anda reto, com correção fina;
  - **empurrar a bola**;
  - **fazer gol**;
  - **ATACAR** sem parar, contando os gols;
  - **teste de velocidade**.
- **Dois robôs ao mesmo tempo:** o robô 1 ataca e o robô 2 pode ser **goleiro** (fica na frente do nosso gol, na altura da bola) ou fazer o mesmo que o robô 1.
- **Escolha do gol:**
  - o lado: esquerda, direita, cima ou baixo;
  - o ponto de mira: meio, cantos ou um clique na imagem.
- **Aprende com cada robô** e guarda tudo em `piloto_memoria.json`:
  - força e velocidade de giro;
  - sentido das rodas;
  - balanço das rodas para andar reto;
  - tamanho da ré.
- **Sai de paredes e cantos:** gira no próprio eixo e, se não conseguir, dá ré em direção ao meio do campo.
- **Minimapa** do campo, com os robôs e a bola.

---

## Hardware

| Parte | Componentes |
| :--- | :--- |
| **Robô 1** | ESP32 DevKit 38 pinos, ponte H L298N, 2 motores com redução, bateria 7,4 V (2S), step-down 5 V, etiqueta **verde-água + vermelho** |
| **Robô 2** | ESP32 DevKit 30 pinos, a mesma ponte H e os mesmos motores, etiqueta **verde-água + rosa + marrom** |
| **Transmissor** | ESP32-C3 (ou ESP32 DevKit) no USB do PC, ESP-NOW no canal 1 |
| **Câmera** | Logitech C920e em cima da arena, 640x480 a 30 fps |
| **Bola** | Bola de golfe amarela |
| **Arena** | VSSS oficial: 150 x 130 cm, com gols de 40 cm nas laterais esquerda e direita |

### Ligação do robô (ESP32 DevKit → L298N, `PONTE_H_TIPO 3`)

| ESP32 | L298N | Função |
| :--- | :--- | :--- |
| GPIO32 | IN1 | motor esquerdo, frente |
| GPIO33 | IN2 | motor esquerdo, ré |
| GPIO25 | IN3 | motor direito, frente |
| GPIO26 | IN4 | motor direito, ré |
| GND | GND | terra comum |

- **Jumpers:** os de ENA e ENB ficam colocados.
- **Motores:** o esquerdo vai em OUT1/OUT2 e o direito em OUT3/OUT4.
- **Alimentação:** bateria de 7,4 V → chave → borne de 12 V da L298N e entrada do step-down.
  - O step-down fica ajustado em **5,0 V** e alimenta o VIN do ESP32.
  - Todos os GND ficam ligados juntos.

O guia de montagem com fotos é o arquivo `Guia_montagem_robo_ESP32_L298N.pdf`.

No topo do firmware dá para trocar algumas opções:
- **outra ponte H:** `PONTE_H_TIPO` 1 = TB6612FNG, 2 = L298N com ENA/ENB;
- **IMU:** `USAR_IMU 1`, com SDA no GPIO 21 e SCL no GPIO 22.

---

## Começo rápido

1. Instale o **Python 3.12** marcando a opção **"Add python.exe to PATH"**.
2. Dê dois cliques em **INSTALAR_NO_NOTEBOOK.bat**. Ele instala o opencv, o numpy, o pillow, o pyserial e o ttkthemes.
3. Ligue a câmera e o transmissor no USB e ligue os robôs.
4. Dê dois cliques em **ABRIR_PROGRAMA.bat**.
5. Escolha a **câmera** no alto da janela e a **porta COM** do transmissor no rodapé (botão REFRESH).
6. Em **Detecção**, escolha **NOSSOS**. Na aba **Piloto**, aperte **5. ATACAR** (F6).

Também dá para abrir o programa já com a câmera e a porta escolhidas:

```powershell
$env:VSSS_CAMERA = "1"; $env:VSSS_PORTA = "COM12"; python main.py
```

---

## Firmware

| Placa | Pasta | Placa no Arduino |
| :--- | :--- | :--- |
| Robôs 1 e 2 | `firmware/robo_esp32_devkit` | ESP32 Dev Module (`esp32:esp32:esp32`) |
| Transmissor | `firmware/transmissor_esp32_pc` | ESP32C3 Dev Module (`esp32:esp32:esp32c3`) ou ESP32 Dev Module |

- **Core:** use o **esp32 3.x**.
- **ROBO_ID:** antes de gravar cada robô, troque `#define ROBO_ID` para **1** ou **2**.
- **Endereço dos comandos:** cada comando do PC leva o prefixo `@1`, `@2` ou `@0` (todos). O robô só obedece aos comandos com o número dele.
- **Segurança:** o robô **para sozinho** se ficar 0,5 s sem receber comando.
- **Calibração das rodas:** fica **gravada no robô** com `motor.salva`. No programa, ela é feita na aba **Rodas**.

Exemplo de gravação com o arduino-cli (troque `COM5` pela porta do robô):

```powershell
arduino-cli compile --fqbn esp32:esp32:esp32 firmware/robo_esp32_devkit
```

```powershell
arduino-cli upload --fqbn esp32:esp32:esp32 -p COM5 firmware/robo_esp32_devkit
```

Principais comandos do robô. Dá para mandar cada um pelo campo do rodapé do programa:

| Comando | O que faz |
| :--- | :--- |
| `move esq dir` | Liga cada roda com a força pedida (negativo = para trás) |
| `stop` / `bot.stop` | Para os motores |
| `bip` | Faz o robô apitar nos motores, para saber qual é qual |
| `mac` | Responde o MAC e o ROBO_ID |
| `motor.cfg` | Mostra a calibração das rodas |
| `motor.gl X` / `motor.gr X` | Ganho de força da roda esquerda / direita (1.0 = 100%) |
| `motor.dminl N` / `motor.dminr N` | Força mínima para cada roda começar a girar |
| `motor.salva` / `motor.padrao` | Grava a calibração no robô / volta ao padrão de fábrica |
| `help` | Lista todos os comandos |

---

## Estrutura

| Arquivo / pasta | O que tem |
| :--- | :--- |
| `main.py` | Programa principal: câmera, visão, piloto dos dois robôs e rádio |
| `main_gui.py`, `widgets.py` | Janela, abas e controles |
| `piloto.py` | Piloto automático: ir, empurrar, gol, atacar, goleiro, ré e aprendizado |
| `visao_etiquetas.py` | Acha os robôs pelas etiquetas coloridas |
| `detector_livre.py`, `visao_extra.py` | Visão alternativa, marcando o robô e a bola na mão |
| `Serial/transmissor.py` | Conversa com o transmissor pela porta serial |
| `simulador.py` | Simulador do robô, para testar o piloto sem a arena |
| `piloto_memoria.json` | O que cada robô aprendeu |
| `interface_config.json` | Cores, câmera, recorte, H e calibração das rodas |
| `resultados/` | Testes de velocidade e registros das corridas |
| `firmware/` | Código dos robôs e do transmissor |
| `ferramentas/` | Controle por PS5 e testes de visão e de movimento |
| `MANUAL.md` | Manual de uso |
| `COMO_USAR_NO_NOTEBOOK.md` | Como levar o projeto para outro computador |

---

## Salvar e baixar

- **Salvar uma versão nova:** dois cliques em **SALVAR_NO_GITHUB.bat**.
- **Baixar em outro computador:** use o comando abaixo. O projeto também fica no OneDrive.

```powershell
git clone https://github.com/Eng-NicolasIzidoro/projeto-vsss-esp32
```

---

## Histórico

1. **Base:** projeto `Futebol_VSSS-main`, com visão por cor, campo vetorial e rádio ESP-NOW.
2. **ESP32-S3 SuperMini + TB6612FNG + MPU-6500:** primeira adaptação, guardada em `projeto_vsss_s3`.
3. **ESP32 DevKit + L298N (versão atual):** dois robôs. Essa versão trouxe:
   - visão pelas etiquetas coloridas;
   - piloto automático com aprendizado;
   - ATACAR, goleiro e escolha do gol;
   - calibração das rodas gravada no robô;
   - manual de uso.

Os detalhes da troca de placa estão em `LEIA_ME_VERSAO_ESP32.md`.
