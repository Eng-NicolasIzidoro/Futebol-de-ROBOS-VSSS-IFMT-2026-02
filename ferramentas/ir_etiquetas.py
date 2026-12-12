"""Vai ate a bola em pulsos (gira parado, anda reto) usando a visao original por etiquetas."""
import sys, os, time, math, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.stdout.reconfigure(encoding="utf-8")
from lab import Lab
from visao_etq import VisaoEtq
POT_GIRO = int(sys.argv[1]) if len(sys.argv) > 1 else 700
POT_ANDA = int(sys.argv[2]) if len(sys.argv) > 2 else 750
V = VisaoEtq(); L = Lab()
def pi(a): return (a + math.pi) % (2 * math.pi) - math.pi
def pulso(vl, vr, d):
    s = time.time()
    while time.time() - s < d: L.tx(f"move {int(vl)} {int(vr)}"); time.sleep(0.03)
    L.parada(); time.sleep(0.5)
def olha(n=4):
    rs = []
    for _ in range(n * 3):
        r, b = V.pose()
        if r and b: rs.append((r, b))
        if len(rs) >= n: break
    if not rs: return None
    x = sum(p[0][0] for p in rs) / len(rs); y = sum(p[0][1] for p in rs) / len(rs)
    s = sum(math.sin(p[0][2]) for p in rs); c = sum(math.cos(p[0][2]) for p in rs)
    return (x, y, math.atan2(s, c)), rs[-1][1]
trilha = []; chegou = False
try:
    time.sleep(1); print("comeca em 3 s - bipe", flush=True); L.tx("bip"); time.sleep(3)
    t0 = time.time(); falhas = 0
    while time.time() - t0 < 45:
        o = olha()
        if not o:
            falhas += 1; print("sem visao do robo/bola", falhas, flush=True)
            if falhas >= 4: break
            time.sleep(0.4); continue
        falhas = 0; (x, y, th), (bx, by) = o; trilha.append((x, y))
        cw, ch = V.campo()
        if not (0.06 < x < cw - 0.06 and 0.06 < y < ch - 0.03): print("robo na borda - parando", round(x, 2), round(y, 2)); break
        dx, dy = bx - x, by - y; dist = math.hypot(dx, dy); err = pi(math.atan2(dy, dx) - th)
        print(f"robo ({x*100:5.1f},{y*100:5.1f}) {math.degrees(th):6.0f}deg  bola ({bx*100:5.1f},{by*100:5.1f})  dist {dist*100:5.1f} cm  erro {math.degrees(err):6.0f}deg", flush=True)
        if dist < 0.08: chegou = True; print("CHEGOU na bola", flush=True); break
        if abs(err) > math.radians(25):
            d = max(0.03, min(0.10, math.degrees(abs(err)) * 0.6 / 1100))   # giro ~1100 graus/s por pulso
            pulso(POT_GIRO, -POT_GIRO, d) if err > 0 else pulso(-POT_GIRO, POT_GIRO, d)
        else:
            pulso(POT_ANDA, POT_ANDA, 0.20)
finally:
    L.fecha()
    if V.img is not None:
        im = V.img.copy()
        for (a, b) in trilha: cv2.circle(im, (int(a * 1000 / V.conv), int(b * 1000 / V.conv)), 3, (0, 0, 255), -1)
        cv2.imwrite(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ir_etiquetas_fim.png"), im)
    V.fecha()
print("RESULTADO:", "chegou" if chegou else "nao chegou", flush=True)
