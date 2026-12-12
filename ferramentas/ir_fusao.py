"""Ir ate a bola com rumo fundido: previsao pelo giro comandado (o PID do giroscopio do robo segura a
velocidade) + correcoes lentas da camera (que so conhece o rumo a menos de multiplos de 90 graus)."""
import sys, time, math
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); sys.stdout.reconfigure(encoding="utf-8")
from lab import Lab
from visao_lab import Visao
KW = float(sys.argv[1]) if len(sys.argv) > 1 else 1.6
LIN = int(sys.argv[2]) if len(sys.argv) > 2 else 450
WMAX = 2.6
V = Visao(); L = Lab()
def ang(a): return (a + math.pi) % (2 * math.pi) - math.pi
def cmd(lin, w): L.tx(f"pid.auto 1 pid.auto_speed {int(lin)} pid.auto_angle {w:.2f}")

# 1) rumo inicial: um empurrao para frente e olha para onde o robo andou
def rumo_inicial():
    for tentativa, (lin, d) in enumerate(((500, 0.5), (600, 0.7), (700, 0.9))):
        p0 = V.pose_media(6)
        if not p0: continue
        s = time.time()
        while time.time() - s < d: cmd(lin, 0); time.sleep(0.04)
        L.parada(); time.sleep(0.9)
        p1 = V.pose_media(6)
        if not p1: continue
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        print(f"  empurrao {lin}: andou {math.hypot(dx,dy)*100:.1f} cm", flush=True)
        if math.hypot(dx, dy) > 0.025: return math.atan2(dy, dx), p1
    return None, None

h, p1 = rumo_inicial()
if h is None: print("nao consegui descobrir o rumo (robo nao andou)"); L.fecha(); V.fecha(); sys.exit()
print(f"rumo inicial {math.degrees(h):.0f} graus (camera dizia {math.degrees(p1[2]):.0f})", flush=True)

t0 = time.time(); t_ant = t0; w_ant = 0.0; perto = 0; perdido = 0; ultimo = None
while time.time() - t0 < 30:
    agora = time.time(); dt = agora - t_ant; t_ant = agora
    h = ang(h + w_ant * dt)                       # previsao pelo giro comandado
    robo, bola = V.pose()
    if not robo or not bola:
        perdido += 1
        if perdido > 15: print("perdi robo/bola"); break
        cmd(0, 0); continue
    perdido = 0
    # correcao pela camera: aceita so o candidato (cam + k*90) mais proximo da previsao
    cand = min((ang(robo[2] + k * math.pi / 2) for k in range(4)), key=lambda c: abs(ang(c - h)))
    e = ang(cand - h)
    if abs(e) < math.radians(35): h = ang(h + 0.12 * e)
    dx, dy = bola[0] - robo[0], bola[1] - robo[1]
    dist = math.hypot(dx, dy)
    erro = ang(math.atan2(dy, dx) - h)
    perto = perto + 1 if dist < 0.10 else 0
    if perto >= 3: print(f"{agora-t0:5.1f}s CHEGOU dist {dist*100:.1f} cm"); break
    w = max(-WMAX, min(WMAX, KW * erro))
    lin = LIN if abs(erro) < math.radians(30) else 0
    if abs(erro) < math.radians(30) and dist < 0.18: lin = int(LIN * 0.8)
    cmd(lin, w); w_ant = w
    if int((agora - t0) * 4) != ultimo:
        ultimo = int((agora - t0) * 4)
        print(f"{agora-t0:5.1f}s dist {dist*100:5.1f} | rumo {math.degrees(h):5.0f} cam {math.degrees(robo[2]):5.0f} | erro {math.degrees(erro):6.1f} w {w:5.2f} lin {lin}", flush=True)
L.parada(); time.sleep(0.3); L.parada()
L.s.close(); V.fecha()
