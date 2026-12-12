"""Testa o SENTIDO do PID do giroscopio: pede giro no lugar (w alvo) e mede pela camera para onde o robo vira."""
import sys, os, time, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.stdout.reconfigure(encoding="utf-8")
from lab import Lab
from visao_etq import VisaoEtq
V = VisaoEtq(); L = Lab()
def ang(a): return (a + math.pi) % (2 * math.pi) - math.pi
def rumo():
    for _ in range(6):
        r, b = V.pose()
        if r: return r
    return None
def teste(w, dur=2.0):
    r0 = rumo()
    if not r0: print("sem visao"); return
    ac = 0.0; ant = r0[2]; t0 = time.time(); hist = []
    while time.time() - t0 < dur:
        L.tx(f"pid_w.I 0 pid_w.I_MAX 0.05 pid_w.kd 0.7 pid_w.ki 1500 pid.auto 1 pid.auto_speed 0 pid.auto_angle {w}")
        r, b = V.pose()
        if r:
            ac += ang(r[2] - ant); ant = r[2]; hist.append((time.time() - t0, math.degrees(ac)))
        if abs(ac) > math.radians(330): print("  girou demais - parando"); break
    L.parada(); time.sleep(1.0)
    fim = hist[-1][1] if hist else 0
    print(f"pedido w={w:+.1f} rad/s ({'horario' if w > 0 else 'anti-horario'}): giro medido {fim:6.0f} graus em {hist[-1][0] if hist else 0:.1f} s", flush=True)
    print("   trajeto:", [f"{h[1]:.0f}" for h in hist[::max(1, len(hist)//8)]], flush=True)
try:
    time.sleep(1); L.tx("bip"); time.sleep(3)
    teste(+1.0); time.sleep(1.5); teste(-1.0)
finally:
    L.fecha(); V.fecha()
