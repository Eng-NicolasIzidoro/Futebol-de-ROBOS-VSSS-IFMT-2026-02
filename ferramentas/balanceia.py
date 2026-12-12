"""Mede, pela camera, se o robo anda reto para a frente e acha o fator que equilibra as duas rodas."""
import sys, os, time, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.stdout.reconfigure(encoding="utf-8")
from lab import Lab
from visao_lab import Visao
V = Visao(); L = Lab()
def ang(a): return (a + math.pi) % (2 * math.pi) - math.pi
def corrida(vl, vr, dur):
    pts = []; t0 = time.time()
    while time.time() - t0 < dur:
        L.tx(f"move {int(vl)} {int(vr)}"); r, _ = V.pose()
        if r: pts.append((time.time() - t0, r[0], r[1]))
    L.parada(); time.sleep(0.8)
    return pts
def curva(pts):
    """(deslocamento em cm, mudanca de direcao em graus; + = curvou para a direita/horario)."""
    if len(pts) < 6: return None
    m = len(pts) // 2
    a = (pts[m][1] - pts[0][1], pts[m][2] - pts[0][2]); b = (pts[-1][1] - pts[m][1], pts[-1][2] - pts[m][2])
    if math.hypot(*a) < 0.02 or math.hypot(*b) < 0.02: return (math.hypot(pts[-1][1]-pts[0][1], pts[-1][2]-pts[0][2]) * 100, None)
    return (math.hypot(pts[-1][1] - pts[0][1], pts[-1][2] - pts[0][2]) * 100, math.degrees(ang(math.atan2(b[1], b[0]) - math.atan2(a[1], a[0]))))
def seguro():
    r, _ = V.pose()
    return r and 0.10 < r[0] < 0.85 and 0.10 < r[1] < 0.62
POT = int(sys.argv[1]) if len(sys.argv) > 1 else 700
fl, fr = 1.0, 1.0                    # fatores das rodas esquerda e direita
for it in range(8):
    if not seguro(): print("robo perto da borda/sem visao - parando"); break
    pts = corrida(POT * fl, POT * fr, 0.8)
    res = curva(pts)
    print(f"[{it}] esq x{fl:.2f} dir x{fr:.2f}: {res and tuple(round(x,1) if x is not None else None for x in res)}", flush=True)
    if not res or res[1] is None: 
        corrida(-POT, -POT, 0.8); continue
    desvio = res[1]
    if abs(desvio) < 8: print("  reto o bastante"); corrida(-POT, -POT, 0.8); break
    # curvou para a direita (+) => a roda direita esta mais fraca: SOBE a direita (nunca baixa a outra)
    ajuste = max(-0.3, min(0.3, desvio / 100.0))
    if ajuste > 0: fr = min(1.45, fr * (1 + ajuste))
    else: fl = min(1.45, fl * (1 - ajuste))
    corrida(-POT, -POT, 0.8)
print(f"RESULTADO: esquerda x{fl:.2f}, direita x{fr:.2f} (potencia {POT})", flush=True)
L.fecha(); V.fecha()
