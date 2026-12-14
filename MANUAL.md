# Manual do Futebol de Robôs VSSS

Como montar, ligar e jogar com os robôs 1 e 2 usando o programa `main.py`.

---

## 1. O que tem no sistema

| Parte | O que é | Função |
| :--- | :--- | :--- |
| **Robô 1** | ESP32 DevKit (38 pinos), etiqueta **verde-água + vermelho** | Jogador (ROBO_ID 1) |
| **Robô 2** | ESP32 DevKit (30 pinos), etiqueta **verde-água + rosa + marrom** | Jogador ou goleiro (ROBO_ID 2) |
| **Transmissor** | ESP32-C3 ligado no USB do computador | Repassa os comandos do PC aos robôs por ESP-NOW |
| **Câmera** | Logitech C920e em cima da arena | Vê os robôs e a bola (30 fps, 640x480) |
| **Bola** | Bola de golfe amarela | É achada sozinha pela cor |
| **Programa** | `main.py` (Python 3.12) | Visão, piloto automático e rádio |

Cada comando vai com o prefixo `@1`, `@2` ou `@0` (todos). Assim o mesmo transmissor comanda os dois robôs.
Os robôs param sozinhos se ficarem 0,5 s sem receber comando.

---

## 2. Preparar um computador novo (uma vez só)

1. Instale o **Python 3.12** (python.org) marcando **"Add python.exe to PATH"**.
2. Baixe o projeto:
   - **pelo OneDrive:** entre na mesma conta e marque a pasta como **"Sempre manter neste dispositivo"**;
   - **pelo GitHub:** `git clone https://github.com/Eng-NicolasIzidoro/projeto-vsss-esp32`, ou no site, **Code > Download ZIP**.
3. Dê dois cliques em **INSTALAR_NO_NOTEBOOK.bat**. Ele instala o opencv, o numpy, o pillow, o pyserial e o ttkthemes.

Para regravar o firmware, que só é preciso se mudar algo no robô, use o Arduino IDE ou o arduino-cli com o core **esp32 3.x**:

| Placa | Pasta | Placa no Arduino |
| :--- | :--- | :--- |
| Robôs 1 e 2 | `firmware/robo_esp32_devkit` | ESP32 Dev Module (`esp32:esp32:esp32`) |
| Transmissor | `firmware/transmissor_esp32_pc` | ESP32C3 Dev Module (`esp32:esp32:esp32c3`) |

> Antes de gravar um robô, troque `#define ROBO_ID 1` para o número dele, 1 ou 2.

---

## 3. Todo dia: ligar e abrir

1. **Ligue a câmera e o transmissor** no USB do computador. Use a câmera direto na USB, sem hub.
2. **Ligue os robôs** com a bateria carregada (2S, 7,4 V).
3. Dê dois cliques em **ABRIR_PROGRAMA.bat**.
4. No alto, em **Câmera**, escolha o número da Logitech. No notebook ela é a **1**, porque a 0 é a câmera do próprio notebook.
5. No rodapé, clique em **REFRESH** e escolha a **porta COM** do transmissor (no notebook, **COM12**).
6. Em **Detecção**, escolha **NOSSOS**. Em **Mostrar**, escolha **Detecção**.
7. **Teste o rádio:** escreva `bot.stop` no campo do rodapé e clique em **SEND**. Deve aparecer `[ROBO] [MOTOR] STOP`.

Deixe o notebook **na tomada**, no modo **Melhor desempenho**. Na bateria o Windows deixa a visão lenta.

---

## 4. Ajustar a câmera e o campo (aba **Visão**)

| Controle | Para que serve |
| :--- | :--- |
| **Y0 / Y fim / X0 / X fim** | Recorte da imagem, em %. Deixe só o **chão da arena**, sem as paredes e sem o lado de fora. |
| **H (cm)** | Altura **real** da parte recortada, em cm. O programa calcula todas as distâncias a partir dela. |
| **exposição** | Deixe em **-6 ou menos** para ter 30 fps. Imagem escura: suba o **ganho**. |
| **Exposição automática** | Deixe **desmarcada**. Ligada, a câmera cai para 15 fps. |
| **contraste** | Só para o modo LIVRE (marcar robô na mão). |

**Para conferir o H:** com o H certo, o robô aparece com cerca de **7,5 cm** e a bola com cerca de **4 cm** (o número escrito em cima dela).

Arena oficial VSSS: **150 x 130 cm**, gols nas laterais esquerda e direita, cada gol com **40 cm** de largura e **10 cm** de fundo.

---

## 5. Cores das etiquetas (aba **Nossos robôs**)

O programa acha cada robô pela metade **verde-água** da etiqueta. O número do robô vem da outra cor: **vermelho = robô 1**, **rosa = robô 2**.

- Se o robô não aparecer, mude **Mostrar** para **Máscara**, escolha a cor e confira se ela fica branca na imagem.
- **Pegar cor:** clique no botão e depois na cor do robô, na imagem. O programa ajusta os limites sozinho.
- **Luz diferente:** se a cor ficar escura, baixe o **V min** dela. O rosa precisou de **V min 80** com a câmera alta.

Em cima de cada robô aparece **R1** ou **R2**, com uma seta mostrando para onde a frente dele aponta.

---

## 6. Jogar (aba **Piloto**)

### Botões

| Botão | Tecla | O que faz |
| :--- | :--- | :--- |
| **1. Testar movimento** | F1 | Descobre o sentido das rodas e do giro do robô. Só para um robô **novo** ou com fiação mudada. |
| **2. IR ATÉ A BOLA** | F2 | Mira parado, anda em linha reta até a bola e para. |
| **3. EMPURRAR A BOLA** | F3 | Vai até a bola e empurra. |
| **4. FAZER GOL** | F4 | Vai para trás da bola e empurra até o gol. Para quando faz o gol. |
| **5. ATACAR** | F6 | Fica sempre atrás da bola empurrando para o gol e conta os gols. Não para sozinho. |
| **6. TESTE DE VELOCIDADE** | F7 | Anda reto com várias forças, mede os cm/s e o balanço das rodas. |
| **PARAR** | F5 ou Esc | Para tudo (os dois robôs). |

### Opções

| Opção | O que é |
| :--- | :--- |
| **Força máxima** | Força máxima dos motores (400 a 750). |
| **Velocidade andando (cm/s)** | Velocidade real que o piloto mantém andando, medida pela câmera. Mais baixa dá mais precisão. |
| **Linha do gol** | Distância em cm da borda da imagem até a linha do gol. |
| **Meia largura do gol** | Metade da largura do gol, em cm. VSSS: **20**. |
| **Robô controlado** | **1**, **2** ou **1 e 2**, este último para jogar com os dois ao mesmo tempo. |
| **Com "1 e 2", o robô 2 é** | **goleiro**, que fica na frente do nosso gol na altura da bola, ou **mesmo modo do 1**. |

### Onde fazer o gol

- **Atacar o gol da:** esquerda, direita, cima ou baixo. O nosso gol, que o goleiro defende, fica no lado oposto.
- **Mirar no:** meio, canto de cima/esquerda, canto de baixo/direita ou ponto clicado.
- **Clicar na imagem onde quer o gol:** clique perto da parede do gol. O programa escolhe o lado e mira naquele ponto.
- Na imagem aparece a **linha amarela** do gol e o **ponto** de mira.

### Jogar com os dois robôs

1. Em **Robô controlado**, escolha **1 e 2**.
2. Escolha se o robô 2 é **goleiro** ou faz o **mesmo modo do 1**.
3. Aperte **5. ATACAR** (ou outro botão). O robô 1 ataca e o robô 2 faz a função escolhida.
4. O status mostra uma linha para cada robô: **R1** e **R2**.
5. **PARAR** para os dois.

---

## 7. O que o robô aprende sozinho

Tudo fica em `piloto_memoria.json`, separado por robô (`"1"` e `"2"`):

- força e velocidade de giro de cada lado, e a força do toque fino para mirar;
- sentido das rodas, do giro e da correção de rumo andando. Se a câmera mostrar o contrário, ele inverte sozinho;
- **balanço das rodas**, quanto a roda fraca precisa a mais para andar reto (aparece no status como "balanço");
- tamanho da ré para sair de parede ou canto, e os tempos de cada corrida.

Para começar um robô do zero, apague o bloco dele no arquivo e faça o **1. Testar movimento**.

---

## 8. Calibrar as rodas no robô (aba **Rodas**)

Essa calibração fica **gravada no próprio robô**, que a carrega ao ligar.

1. Escolha o robô e ponha ele no meio da arena.
2. Deixe o **vel teste** entre **300 e 400**. Abaixo de uns 150 a 220 as rodas não saem do lugar.
3. Aperte **TESTE FRENTE**. Se curvar para a **esquerda**, aumente a **força esq** ou diminua a **dir**. Se curvar para a **direita**, faça o contrário.
4. **Força mínima:** suba na roda que demora a começar a girar.
5. Quando andar reto, aperte **GRAVAR NO ROBÔ**.

Valores atuais (14/12/2026):

| Robô | Força esq | Força dir | Mín esq | Mín dir | Observação |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | 47% | 300% | 150 | 150 | |
| 2 | 150% | 44% | 150 | 150 | Roda direita bem mais forte e com o sentido trocado (o piloto já compensa) |

---

## 9. Quando algo dá errado

| Problema | O que fazer |
| :--- | :--- |
| **"ROBÔ não encontrado"** | Confira em **Robô controlado** se é o robô certo, depois a **Máscara** das cores (seção 5). Câmera mais alta deixa o robô menor na imagem. |
| **O robô não anda** | Veja no rodapé se o robô responde (`[ROBO] ...`). Confira a bateria e se a força não está baixa demais (vel teste ou Força máxima). |
| **O robô gira em vez de andar** | Uma roda está invertida ou muito mais forte. Recalibre na aba **Rodas** ou faça o **1. Testar movimento**. |
| **O robô faz curvas ou ziguezague** | Deixe ele andar algumas vezes: o balanço das rodas é aprendido sozinho. Se continuar, rode o **6. TESTE DE VELOCIDADE**. |
| **FPS baixo** | Exposição automática desmarcada, exposição em -6, notebook na tomada, câmera direto na USB. |
| **O transmissor não conecta** | **REFRESH** no rodapé e escolha a porta certa. Feche outros programas que usem a porta (Arduino IDE, monitor serial). |
| **Distâncias erradas** (para longe da bola, bate na parede) | O **H** está errado. Ajuste até o robô aparecer com cerca de 7,5 cm. |

---

## 10. Salvar no GitHub

Repositório privado: https://github.com/Eng-NicolasIzidoro/projeto-vsss-esp32

- **Salvar uma versão nova:** dois cliques em **SALVAR_NO_GITHUB.bat**. Na primeira vez, faça o login uma vez com `gh auth login --web`.
- **Baixar em outro computador:** `git clone https://github.com/Eng-NicolasIzidoro/projeto-vsss-esp32`.
- **Não abra o programa em dois computadores ao mesmo tempo:** os dois gravariam os mesmos arquivos de memória e configuração.

---

## 11. Arquivos principais

| Arquivo | O que tem |
| :--- | :--- |
| `main.py` | Programa principal: câmera, visão, piloto e rádio |
| `main_gui.py` | Janela e abas |
| `piloto.py` | Piloto automático (ir, atacar, gol, goleiro, ré, aprendizado) |
| `visao_etiquetas.py` | Acha os robôs pelas etiquetas coloridas |
| `piloto_memoria.json` | O que cada robô aprendeu |
| `interface_config.json` | Cores, câmera, recorte, H e calibração das rodas |
| `resultados/` | Registros das corridas e testes de velocidade |
| `firmware/` | Código dos robôs e do transmissor |
