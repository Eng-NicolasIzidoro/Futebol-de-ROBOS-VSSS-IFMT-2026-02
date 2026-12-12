# Como usar o projeto no notebook

O projeto inteiro fica nesta pasta do **OneDrive** (`OneDrive\Área de Trabalho\projeto robotica`).
Entrando na mesma conta do OneDrive no notebook, a pasta aparece igual, com tudo que o robô aprendeu.

## Uma vez só (preparar o notebook)
1. Entre no OneDrive do notebook com a **mesma conta** do computador.
2. Abra a pasta `projeto robotica\projeto_vsss_esp32`, clique com o botão direito nela e escolha
   **"Sempre manter neste dispositivo"** (assim funciona sem internet no dia).
3. Instale o **Python 3.12** (python.org). Na instalação marque **"Add python.exe to PATH"**.
4. Dê dois cliques em **INSTALAR_NO_NOTEBOOK.bat** (instala opencv, numpy, pillow, pyserial, ttkthemes).

## Todo dia
1. Ligue a câmera Logitech e o transmissor (ESP32-C3) no notebook.
2. Dê dois cliques em **ABRIR_PROGRAMA.bat**.
3. **Câmera:** o notebook tem câmera própria. Se aparecer a câmera do notebook, troque o número em
   "Câmera" (no alto) para **1**.
4. **Transmissor:** a porta muda de computador para computador (aqui era COM7). Clique em REFRESH no rodapé e
   escolha a porta que aparecer.
5. Detecção **NOSSOS**, exposição automática **desmarcada** (30 fps).
6. Na arena nova: ajuste o **H** (altura real da área vista, em cm) e o **Gol no lado** na aba Piloto.

## O que vai junto
- `piloto_memoria.json`: o que cada robô aprendeu (teste aprovado, giro, curva, ré). Apagar = começar do zero.
- `interface_config.json`: cores das etiquetas, exposição, H e recortes.
- `firmware\`: código dos robôs e do transmissor (só precisa regravar se mudar algo).

Não deixe o programa aberto nos dois computadores ao mesmo tempo: os dois gravariam os mesmos arquivos.

## Cópia no GitHub (privada)
https://github.com/Eng-NicolasIzidoro/projeto-vsss-esp32

- Para salvar uma versão nova: dois cliques em **SALVAR_NO_GITHUB.bat** (precisa do Git instalado e do
  login do GitHub feito uma vez: `gh auth login --web`).
- Para baixar num computador sem OneDrive: `git clone https://github.com/Eng-NicolasIzidoro/projeto-vsss-esp32`
  ou, no site, botão verde **Code > Download ZIP**.
