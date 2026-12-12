"""Camera ao vivo (recorte da visao por etiquetas) com robo e bola marcados. Sair: q ou arquivo sair.flag."""
import os, sys, math, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from visao_etq import VisaoEtq
SAIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sair.flag")
V = VisaoEtq(); print("camera aberta", flush=True)
while not os.path.exists(SAIR):
    r, b = V.pose()
    if V.img is None: continue
    im = V.img.copy(); k = 1000 / V.conv
    if b: cv2.circle(im, (int(b[0] * k), int(b[1] * k)), 12, (0, 255, 0), 2)
    if r:
        p = (int(r[0] * k), int(r[1] * k)); cv2.circle(im, p, 6, (255, 128, 0), -1)
        cv2.arrowedLine(im, p, (int(p[0] + 50 * math.cos(r[2])), int(p[1] + 50 * math.sin(r[2]))), (0, 0, 255), 3)
    txt = ("ROBO %.0f,%.0f cm %.0f graus" % (r[0] * 100, r[1] * 100, math.degrees(r[2]))) if r else "ROBO nao encontrado"
    cv2.putText(im, txt, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0) if r else (0, 0, 255), 2)
    cv2.putText(im, "BOLA " + ("ok" if b else "nao encontrada"), (8, 46), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0) if b else (0, 0, 255), 2)
    cv2.imshow("Camera - recorte da visao (q = sair)", im)
    if (cv2.waitKey(1) & 0xFF) == ord("q"): break
V.fecha(); cv2.destroyAllWindows(); print("encerrado", flush=True)
