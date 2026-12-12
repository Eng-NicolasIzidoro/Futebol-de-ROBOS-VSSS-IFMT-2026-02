"""Anda reto com o PID do giroscopio (w alvo = 0) e mede a curva pela camera (visao por etiquetas)."""
import sys, os, time, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.stdout.reconfigure(encoding="utf-8")
from lab import Lab
from visao_etq import VisaoEtq
POT = int(sys.argv[1]) if len(sys.argv) > 1 else 700
DUR = float(sys.argv[2]) if len(sys.argv) > 2 else 1.5
V = VisaoEtq(); L = Lab()
def pose():
    xs = []
    for _ in range(30):
        r, b = V.pose()
        if r: xs.append(r)
        if len(xs) >= 4: break
    if not xs: return None
    s = sum(math.sin(p[2]) for p in xs); c = sum(math.cos(p[2]) for p in xs)
    return sum(p[0] for p in xs) / len(xs), sum(p[1] for p in xs) / len(xs), math.atan2(s, c)
def envia(txt, d):
    s = time.time()
    while time.time() - s < d: L.tx(txt); time.sleep(0.05)
    L.parada(); time.sleep(1.3)
try:
    time.sleep(1)
    for _ in range(3): L.tx("motor.gl 1.0"); L.tx("motor.gr 1.0"); time.sleep(0.1)   # o PID compensa; ganhos neutros
    imu = L.imu(); print("IMU:", "ok" if imu else "sem resposta (retorno do radio nao chega ao PC)", flush=True)
    L.tx("bip"); time.sleep(3)
    for i in range(3):
        p0 = pose()
        if not p0: print("sem visao do robo"); break
        cw, ch = V.campo()
        if not (0.10 < p0[0] < cw - 0.10 and 0.10 < p0[1] < ch - 0.10): print("robo perto da borda"); break
        envia(f"pid_w.I 0 pid.auto 1 pid.auto_speed {POT} pid.auto_angle 0", DUR); p1 = pose()
        if not p1: print("perdeu o robo"); break
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        dth = (p1[2] - p0[2] + math.pi) % (2 * math.pi) - math.pi
        desvio = (math.atan2(dy, dx) - p0[2] + math.pi) % (2 * math.pi) - math.pi
        print(f"[{i+1}] PID: andou {math.hypot(dx,dy)*100:5.1f} cm | girou {math.degrees(dth):6.1f} graus | direcao vs frente {math.degrees(desvio):6.1f} graus", flush=True)
        envia(f"move {-POT} {-POT}", 1.0)
finally:
    L.fecha(); V.fecha()
