"""Camera ao vivo com a deteccao desenhada. Quando o arquivo 'rodar.flag' aparece nesta pasta,
roda um teste 'ir ate a bola' (rumo fundido giroscopio + camera) e volta a mostrar a camera.
Fechar: tecla q na janela, ou arquivo 'sair.flag'."""
import os, sys, time, math
import cv2
AQUI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AQUI)
sys.stdout.reconfigure(encoding="utf-8")
from lab import Lab
from visao_lab import Visao
KW, LIN, WMAX = 1.6, 450, 2.6
FLAG, SAIR, RETO = os.path.join(AQUI, "rodar.flag"), os.path.join(AQUI, "sair.flag"), os.path.join(AQUI, "reto.flag")
ALINHA = os.path.join(AQUI, "alinha.flag")
for f in (FLAG, SAIR, RETO, ALINHA):
    if os.path.exists(f): os.remove(f)
V = Visao(); L = Lab()
def ang(a): return (a + math.pi) % (2 * math.pi) - math.pi
def cmd(lin, w): L.tx(f"pid.auto 1 pid.auto_speed {int(lin)} pid.auto_angle {w:.2f}")

def desenha(robo, bola, texto, rumo=None):
    img = V.img.copy(); k = 1000 / V.conv                # metros -> pixels
    if bola: cv2.circle(img, (int(bola[0] * k), int(bola[1] * k)), 16, (0, 255, 0), 2)
    if robo:
        c = (int(robo[0] * k), int(robo[1] * k)); cv2.circle(img, c, 6, (255, 128, 0), -1)
        cv2.arrowedLine(img, c, (int(c[0] + 45 * math.cos(robo[2])), int(c[1] + 45 * math.sin(robo[2]))), (0, 0, 255), 2)   # vermelho: rumo da camera
        if rumo is not None:
            cv2.arrowedLine(img, c, (int(c[0] + 60 * math.cos(rumo)), int(c[1] + 60 * math.sin(rumo))), (255, 255, 0), 3)   # ciano: rumo estimado
    cv2.putText(img, texto, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.imshow("Camera - teste do robo (q = sair)", img)
    return cv2.waitKey(1) & 0xFF

def mostra(texto, rumo=None):
    robo, bola = V.pose(); tecla = desenha(robo, bola, texto, rumo); return robo, bola, tecla

def rumo_inicial():
    for lin, d in ((500, 0.5), (600, 0.7), (700, 0.9)):
        p0 = V.pose_media(6)
        if not p0: continue
        s = time.time()
        while time.time() - s < d: cmd(lin, 0); time.sleep(0.04); mostra("empurrao inicial")
        L.parada(); t = time.time()
        while time.time() - t < 0.9: mostra("medindo")
        p1 = V.pose_media(6)
        if not p1: continue
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        print(f"  empurrao {lin}: andou {math.hypot(dx,dy)*100:.1f} cm", flush=True)
        if math.hypot(dx, dy) > 0.025: return math.atan2(dy, dx)
    return None

def teste():
    print("=== TESTE ===", flush=True)
    h = rumo_inicial()
    if h is None: print("nao descobri o rumo"); L.parada(); return
    print(f"rumo inicial {math.degrees(h):.0f} graus", flush=True)
    t0 = time.time(); t_ant = t0; w_ant = 0.0; perto = 0; perdido = 0; ultimo = None
    while time.time() - t0 < 30:
        agora = time.time(); dt = agora - t_ant; t_ant = agora
        h = ang(h + w_ant * dt)
        robo, bola = V.pose()
        if not robo or not bola:
            perdido += 1; desenha(robo, bola, "perdi robo/bola", h)
            if perdido > 15: print("perdi robo/bola"); break
            cmd(0, 0); continue
        perdido = 0
        cand = min((ang(robo[2] + k * math.pi / 2) for k in range(4)), key=lambda c: abs(ang(c - h)))
        e = ang(cand - h)
        if abs(e) < math.radians(35): h = ang(h + 0.12 * e)
        dx, dy = bola[0] - robo[0], bola[1] - robo[1]; dist = math.hypot(dx, dy)
        erro = ang(math.atan2(dy, dx) - h)
        perto = perto + 1 if dist < 0.10 else 0
        if perto >= 3: print(f"{agora-t0:5.1f}s CHEGOU dist {dist*100:.1f} cm", flush=True); break
        w = max(-WMAX, min(WMAX, KW * erro))
        lin = LIN if abs(erro) < math.radians(30) else 0
        if abs(erro) < math.radians(30) and dist < 0.18: lin = int(LIN * 0.8)
        cmd(lin, w); w_ant = w
        tecla = desenha(robo, bola, f"dist {dist*100:.0f} cm  erro {math.degrees(erro):.0f}  w {w:.1f}", h)
        if tecla == ord("q") or os.path.exists(SAIR): print("interrompido"); break
        if int((agora - t0) * 4) != ultimo:
            ultimo = int((agora - t0) * 4)
            print(f"{agora-t0:5.1f}s dist {dist*100:5.1f} | rumo {math.degrees(h):5.0f} cam {math.degrees(robo[2]):5.0f} | erro {math.degrees(erro):6.1f} w {w:5.2f} lin {lin}", flush=True)
    L.parada(); time.sleep(0.3); L.parada()
    print("=== FIM DO TESTE ===", flush=True)

def teste_reto():
    """Robo ja posicionado de frente para a bola: so anda em linha reta, sem girar para procurar o rumo."""
    global LIN
    try: LIN = int(open(os.path.join(AQUI, "lin.txt")).read().strip())
    except Exception: pass
    print(f"potencia (lin) = {LIN}", flush=True)
    print("=== TESTE RETO ===", flush=True)
    robo, bola = V.pose()
    if not robo or not bola: print("nao vejo robo/bola"); return
    h = math.atan2(bola[1] - robo[1], bola[0] - robo[0])          # assume o robo apontado para a bola
    inicio = (robo[0], robo[1]); ref = inicio; t_ref = time.time()
    t0 = time.time(); t_ant = t0; w_ant = 0.0; perto = 0; perdido = 0; ultimo = None
    print(f"dist inicial {math.hypot(bola[0]-robo[0], bola[1]-robo[1])*100:.0f} cm | camera diz rumo {math.degrees(robo[2]):.0f}, alvo {math.degrees(h):.0f}", flush=True)
    while time.time() - t0 < 25:
        agora = time.time(); dt = agora - t_ant; t_ant = agora
        h = ang(h + w_ant * dt)
        robo, bola = V.pose()
        if not robo or not bola:
            perdido += 1; desenha(robo, bola, "perdi robo/bola", h)
            if perdido > 10: print("perdi robo/bola - parando"); break
            cmd(0, 0); continue
        perdido = 0
        W, H = V.img.shape[1] / (1000 / V.conv), V.img.shape[0] / (1000 / V.conv)    # tamanho do campo visto, em m
        if not (0.06 < robo[0] < W - 0.06 and 0.06 < robo[1] < H - 0.06): print("robo perto da borda do quadro - parando"); break
        dx, dy = bola[0] - robo[0], bola[1] - robo[1]; dist = math.hypot(dx, dy)
        # rumo pelo deslocamento real (a cada 4 cm andados)
        mov = math.hypot(robo[0] - ref[0], robo[1] - ref[1])
        if mov > 0.04:
            h_d = math.atan2(robo[1] - ref[1], robo[0] - ref[0]); e = ang(h_d - h)
            if abs(e) < math.radians(40): h = ang(h + 0.5 * e)
            ref = (robo[0], robo[1]); t_ref = agora
        elif agora - t_ref > 3.0 and agora - t0 > 3.0: print("o robo nao esta andando - parando"); break
        erro = ang(math.atan2(dy, dx) - h)
        if abs(erro) > math.radians(45): print(f"rumo errado ({math.degrees(erro):.0f} graus) - parando para nao girar"); break
        perto = perto + 1 if dist < 0.10 else 0
        if perto >= 3: print(f"{agora-t0:5.1f}s CHEGOU dist {dist*100:.1f} cm", flush=True); break
        w = max(-0.9, min(0.9, 1.0 * erro))
        lin = LIN if dist > 0.18 else int(LIN * 0.8)
        cmd(lin, w); w_ant = w
        tecla = desenha(robo, bola, f"RETO dist {dist*100:.0f} cm  erro {math.degrees(erro):.0f}  w {w:.2f}", h)
        if tecla == ord("q") or os.path.exists(SAIR): print("interrompido"); break
        if int((agora - t0) * 4) != ultimo:
            ultimo = int((agora - t0) * 4)
            print(f"{agora-t0:5.1f}s dist {dist*100:5.1f} | rumo {math.degrees(h):5.0f} | erro {math.degrees(erro):6.1f} w {w:5.2f} lin {lin} | robo ({robo[0]:.2f},{robo[1]:.2f})", flush=True)
    L.parada(); time.sleep(0.3); L.parada()
    print("=== FIM DO TESTE RETO ===", flush=True)

def olha(n=5, tmax=1.5):
    """Posicao e rumo (bruto, pelo verde) medios de alguns quadros; None se nao ve o robo."""
    xs = []; t = time.time()
    while len(xs) < n and time.time() - t < tmax:
        robo, bola, _ = mostra("medindo")
        if robo and bola: xs.append((robo, bola))
    if len(xs) < 3: return None
    x = sum(r[0] for r, b in xs) / len(xs); y = sum(r[1] for r, b in xs) / len(xs)
    s = sum(math.sin(r[3]) for r, b in xs); c = sum(math.cos(r[3]) for r, b in xs)
    bx = sum(b[0] for r, b in xs) / len(xs); by = sum(b[1] for r, b in xs) / len(xs)
    return (x, y, math.atan2(s, c)), (bx, by)

def pulso_move(vl, vr, dur, texto):
    t = time.time()
    while time.time() - t < dur:
        L.tx(f"move {int(vl)} {int(vr)}"); time.sleep(0.03); mostra(texto)
    L.parada()
    t = time.time()
    while time.time() - t < 0.55: mostra("esperando parar")

def teste_alinha():
    """Gira por toques curtos ate apontar para a bola e so entao anda reto, tudo com 'move' (sem PID do giroscopio)."""
    print("=== TESTE ALINHA E VAI ===", flush=True)
    VG, VF = 700, 750                 # potencia de giro e de avanco
    ganho = 250.0                     # graus de giro por segundo de toque (aprende)
    sinal = 1                         # +1: move(+v,-v) gira no sentido horario (angulo cresce)
    t0 = time.time(); n_giro = 0; h_prev = None; pedido = 0.0
    while time.time() - t0 < 60:
        o = olha()
        if not o: print("perdi o robo - parando"); break
        (x, y, h), (bx, by) = o
        if h_prev is not None:           # a camera as vezes troca a frente por tras: fica com o lado mais perto da previsao
            h_pred = ang(h_prev + pedido)
            if abs(ang(h + math.pi - h_pred)) < abs(ang(h - h_pred)): h = ang(h + math.pi)
        W, H = V.img.shape[1] / (1000 / V.conv), V.img.shape[0] / (1000 / V.conv)
        if not (0.04 < x < W - 0.04 and 0.04 < y < H - 0.04): print("robo perto da borda - parando"); break
        dist = math.hypot(bx - x, by - y); erro = ang(math.atan2(by - y, bx - x) - h)
        print(f"{time.time()-t0:5.1f}s dist {dist*100:5.1f} cm | rumo {math.degrees(h):6.0f} | erro {math.degrees(erro):6.0f} | ganho {ganho:.0f} | pos ({x:.2f},{y:.2f})", flush=True)
        if dist < 0.10: print("CHEGOU", flush=True); break
        if abs(erro) > math.radians(14):
            d = max(0.04, min(0.2, abs(math.degrees(erro)) / ganho))
            if n_giro == 0: d = min(d, 0.12)                 # primeiro toque curto: so para aprender o sentido
            dirp = 1 if erro > 0 else -1
            pedido = dirp * math.radians(ganho * d)
            pulso_move(VG * dirp * sinal, -VG * dirp * sinal, d, f"girando {math.degrees(erro):.0f} graus")
            n_giro += 1
            o2 = olha()
            if o2:
                h2 = o2[0][2]
                if abs(ang(h2 + math.pi - ang(h + pedido))) < abs(ang(h2 - ang(h + pedido))): h2 = ang(h2 + math.pi)
                feito = math.degrees(ang(h2 - h)) * dirp                                  # quanto girou na direcao pedida
                print(f"      toque {d:.2f}s -> girou {feito:.0f} graus (pedido {math.degrees(abs(pedido)):.0f})", flush=True)
                if n_giro <= 2 and feito < -15: sinal = -sinal; print("      sentido contrario: invertendo", flush=True)
                elif feito > 4: ganho = 0.5 * ganho + 0.5 * max(60.0, min(500.0, feito / d))
                h_prev, pedido = h2, 0.0
                continue
            h_prev = h
        else:
            d = 0.3 if dist > 0.25 else 0.18
            pulso_move(VF, VF, d, f"indo reto {dist*100:.0f} cm")
            h_prev, pedido = h, 0.0
        if os.path.exists(SAIR): print("interrompido"); break
    L.parada(); time.sleep(0.2); L.parada()
    print("=== FIM ===", flush=True)

print("camera aberta; aguardando rodar.flag", flush=True)
try:
    while True:
        robo, bola, tecla = mostra("aguardando - posicione o robo")
        if tecla == ord("q") or os.path.exists(SAIR): break
        if os.path.exists(ALINHA):
            os.remove(ALINHA); teste_alinha()
        elif os.path.exists(RETO):
            os.remove(RETO); teste_reto()
        elif os.path.exists(FLAG):
            os.remove(FLAG); teste()
finally:
    L.fecha(); V.fecha(); cv2.destroyAllWindows(); print("encerrado", flush=True)
