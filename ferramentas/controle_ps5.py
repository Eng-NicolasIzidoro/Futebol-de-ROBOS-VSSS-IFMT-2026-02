"""
Controle do robo pelo DualSense (PS5) -> transmissor ESP32 (USB) -> ESP-NOW -> robo.

  Analogico ESQUERDO (cima/baixo) .... frente / re
  Analogico DIREITO  (esq/dir) ....... girar para esquerda / direita
  R2 (segurar) ....................... turbo (velocidade maxima)
  L2 (segurar) ....................... devagar (precisao)
  BOLINHA (O) ........................ PARADA: trava o robo
  X .................................. destrava (volta a obedecer os analogicos)
  ESC ou fechar a janela ............. para o robo e sai

Seguranca: o robo para sozinho 0,3 s depois do ultimo comando (guarda do firmware).
Se o controle desconectar, o programa manda "stop" e trava.

Qual robo: --robo 1 ou --robo 2 (padrao 1); --robo 0 manda para todos.
No teclado: 1 / 2 / 0 troca o robo controlado (o anterior recebe "stop").
Cada comando vai com o prefixo "@N " e so o robo com ROBO_ID=N obedece.

Uso:  python controle_ps5.py               (porta COM7, robo 1, velocidade normal 650)
      python controle_ps5.py --robo 2
      python controle_ps5.py --porta COM6 --vel 600 --turbo 1000
      python controle_ps5.py --teste       (so mostra os eixos/botoes, nao manda nada ao robo)
Requer: pip install pygame pyserial
"""
import argparse, time, sys
import pygame
import serial

ap = argparse.ArgumentParser()
ap.add_argument("--porta", default="COM7")
ap.add_argument("--robo", type=int, default=1, help="1 ou 2 (0 = todos os robos)")
ap.add_argument("--vel", type=int, default=650, help="velocidade normal (0..1023)")
ap.add_argument("--turbo", type=int, default=1000, help="velocidade com R2")
ap.add_argument("--devagar", type=int, default=450, help="velocidade com L2")
ap.add_argument("--giro", type=float, default=0.7, help="fracao da velocidade usada no giro (0..1)")
ap.add_argument("--zona", type=float, default=0.12, help="zona morta dos analogicos")
ap.add_argument("--hz", type=float, default=15.0, help="comandos por segundo")
ap.add_argument("--teste", action="store_true", help="nao abre a serial; so mostra o controle")
# indices do mapeamento SDL2 do DualSense (mude se o seu controle vier diferente; use --teste para ver)
ap.add_argument("--eixo-ly", type=int, default=1)
ap.add_argument("--eixo-rx", type=int, default=2)
ap.add_argument("--eixo-l2", type=int, default=4)
ap.add_argument("--eixo-r2", type=int, default=5)
ap.add_argument("--bt-x", type=int, default=0)
ap.add_argument("--bt-bola", type=int, default=1)
a = ap.parse_args()


def zona(v, z):
    if abs(v) < z:
        return 0.0
    return (abs(v) - z) / (1 - z) * (1 if v > 0 else -1)


def gatilho(v):
    # gatilhos no SDL2 vao de -1 (solto) a +1 (apertado)
    return (v + 1) / 2


def mistura(frente, giro, vmax, frac_giro):
    """frente/giro em -1..1 -> (vl, vr) inteiros em -1023..1023"""
    vl = frente + giro * frac_giro
    vr = frente - giro * frac_giro
    m = max(1.0, abs(vl), abs(vr))          # mantem a proporcao se passar de 1
    vl, vr = vl / m * vmax, vr / m * vmax
    lim = lambda x: int(max(-1023, min(1023, round(x))))
    return lim(vl), lim(vr)


pygame.init()
pygame.joystick.init()
tela = pygame.display.set_mode((640, 400))
pygame.display.set_caption("Controle PS5 -> Robo")
fonte = pygame.font.SysFont("consolas", 18)
fonte_g = pygame.font.SysFont("consolas", 28, bold=True)

ser = None
if not a.teste:
    ser = serial.Serial()
    ser.port, ser.baudrate, ser.timeout = a.porta, 115200, 0
    ser.dtr = False; ser.rts = False          # nao reinicia o transmissor ao abrir
    ser.open()
    time.sleep(0.5); ser.read(100000)


robo = a.robo


def envia(cmd, alvo=None):
    if ser:
        alvo = robo if alvo is None else alvo
        ser.write((f"@{alvo} {cmd}\n").encode())


def parar(alvo=None):
    for _ in range(3):
        envia("stop", alvo); time.sleep(0.02)


joy = None
travado = True            # comeca travado: aperte X para liberar
ultima_resp = ""
rx_robo = 0
t_ultimo = 0
vl = vr = 0
rodando = True
parado_enviado = False

while rodando:
    for ev in pygame.event.get():
        if ev.type == pygame.QUIT:
            rodando = False
        elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            rodando = False
        elif ev.type == pygame.KEYDOWN and ev.key in (pygame.K_0, pygame.K_1, pygame.K_2,
                                                     pygame.K_KP0, pygame.K_KP1, pygame.K_KP2):
            novo = {pygame.K_0: 0, pygame.K_1: 1, pygame.K_2: 2,
                    pygame.K_KP0: 0, pygame.K_KP1: 1, pygame.K_KP2: 2}[ev.key]
            if novo != robo:
                parar(); robo = novo; travado = True; parado_enviado = False
        elif ev.type == pygame.JOYDEVICEADDED and joy is None:
            joy = pygame.joystick.Joystick(ev.device_index); joy.init()
        elif ev.type == pygame.JOYDEVICEREMOVED:
            joy = None; travado = True; parar()
        elif ev.type == pygame.JOYBUTTONDOWN:
            if ev.button == a.bt_bola:
                travado = True; parar()
            elif ev.button == a.bt_x:
                travado = False

    frente = giro = l2 = r2 = 0.0
    if joy:
        frente = -zona(joy.get_axis(a.eixo_ly), a.zona)       # para cima = negativo no SDL
        giro = zona(joy.get_axis(a.eixo_rx), a.zona)
        if joy.get_numaxes() > max(a.eixo_l2, a.eixo_r2):
            l2 = gatilho(joy.get_axis(a.eixo_l2)); r2 = gatilho(joy.get_axis(a.eixo_r2))

    vmax = a.turbo if r2 > 0.5 else (a.devagar if l2 > 0.5 else a.vel)
    if travado or not joy:
        vl = vr = 0
    else:
        vl, vr = mistura(frente, giro, vmax, a.giro)

    agora = time.time()
    if agora - t_ultimo >= 1.0 / a.hz:
        t_ultimo = agora
        if vl == 0 and vr == 0:
            if not parado_enviado:
                parar(); parado_enviado = True
        else:
            envia(f"move {vl} {vr}"); parado_enviado = False

    if ser:
        txt = ser.read(100000).decode("ascii", "replace")
        for l in txt.splitlines():
            l = l.strip()
            if l.startswith("[ROBO]"):
                rx_robo += 1; ultima_resp = l[:70]

    # ---- tela ----
    tela.fill((20, 24, 30))
    y = 10
    def linha(t, cor=(220, 220, 220), f=fonte):
        global y
        tela.blit(f.render(t, True, cor), (12, y)); y += f.get_height() + 4
    linha(("CONTROLE: " + joy.get_name()) if joy else "CONTROLE: nao encontrado (conecte o DualSense)",
          (120, 220, 120) if joy else (240, 120, 120))
    linha(f"porta: {a.porta if ser else '(modo --teste, nada e enviado)'}")
    linha(f"ROBO: {'TODOS' if robo == 0 else robo}   (teclas 1 / 2 / 0 trocam)", (255, 220, 120), fonte_g)
    if travado:
        linha("TRAVADO - aperte X para liberar", (240, 180, 60), fonte_g)
    else:
        modo = "TURBO" if r2 > 0.5 else ("DEVAGAR" if l2 > 0.5 else "normal")
        linha(f"LIBERADO ({modo})   O = parar", (120, 220, 120), fonte_g)
    linha(f"frente {frente:+.2f}   giro {giro:+.2f}   L2 {l2:.2f}  R2 {r2:.2f}")
    linha(f"move {vl:+5d} {vr:+5d}", (255, 255, 255), fonte_g)
    linha(f"respostas do robo: {rx_robo}")
    linha(ultima_resp, (160, 200, 255))
    if a.teste and joy:
        linha("eixos: " + " ".join(f"{i}:{joy.get_axis(i):+.2f}" for i in range(joy.get_numaxes())))
        linha("botoes: " + " ".join(str(i) for i in range(joy.get_numbuttons()) if joy.get_button(i)))
    # barras das rodas
    for i, (nome, v) in enumerate((("esq", vl), ("dir", vr))):
        x = 470 + i * 70; meio = 250
        pygame.draw.rect(tela, (60, 60, 70), (x, meio - 90, 40, 180), 1)
        h = int(v / 1023 * 90)
        pygame.draw.rect(tela, (90, 200, 120) if v >= 0 else (220, 110, 90),
                         (x + 1, meio - max(h, 0), 38, abs(h)))
        tela.blit(fonte.render(nome, True, (200, 200, 200)), (x + 4, meio + 95))
    pygame.display.flip()
    time.sleep(0.01)

parar()
if ser:
    ser.close()
pygame.quit()
