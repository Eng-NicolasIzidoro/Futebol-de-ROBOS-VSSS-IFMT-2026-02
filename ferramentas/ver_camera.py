"""Mostra a camera ao vivo (imagem inteira, sem recorte). Fechar: tecla q na janela ou arquivo sair.flag."""
import os, sys, cv2
AQUI = os.path.dirname(os.path.abspath(__file__)); SAIR = os.path.join(AQUI, "sair.flag")
if os.path.exists(SAIR): os.remove(SAIR)
cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
print("camera aberta", flush=True)
while True:
    ok, f = cap.read()
    if ok: cv2.imshow("Camera nova - imagem inteira (q = sair)", f)
    if (cv2.waitKey(1) & 0xFF) == ord("q") or os.path.exists(SAIR): break
cap.release(); cv2.destroyAllWindows(); print("encerrado", flush=True)
