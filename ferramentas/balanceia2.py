import sys, os, time, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.stdout.reconfigure(encoding="utf-8")
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "balanceia.py"), encoding="utf-8").read().split("POT = int")[0])
POT = 700
for fr in (1.0, 1.12, 1.25, 1.0):
    r, _ = V.pose()
    if not r or not (0.12 < r[0] < 0.85 and 0.12 < r[1] < 0.60): print("robo perto da borda - parando"); break
    pts = corrida(POT, POT * fr, 0.8); res = curva(pts)
    print(f"dir x{fr:.2f}: deslocou/curvou {res and tuple(round(x,1) if x is not None else None for x in res)}", flush=True)
    corrida(-POT, -POT, 0.8)
L.fecha(); V.fecha()
