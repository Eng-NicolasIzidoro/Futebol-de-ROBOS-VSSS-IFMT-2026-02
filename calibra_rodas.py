"""
Calibracao das rodas pela camera (robo 1 e robo 2), com ajuste manual pelo teclado.

A camera acha o robo pela etiqueta (visao_etiquetas.py). Aperte ESPACO: o robo anda para frente
devagar por alguns segundos e a tela mostra quanto ele curvou. Ajuste a roda e repita ate ficar reto.
Quando ficar bom, aperte G: o robo guarda os ajustes na memoria dele (nao perde ao desligar).

TECLAS
  1 / 2 ........ escolhe o robo
  ESPACO ....... teste para FRENTE          B ...... teste de RE
  Q / A ........ forca da roda ESQUERDA +/- (ganho)
  W / S ........ forca da roda DIREITA  +/- (ganho)
  E / D ........ forca minima ESQUERDA +/- (para a roda que demora a "pegar" devagar)
  R / F ........ forca minima DIREITA  +/-
  V / C ........ velocidade do teste +/-    T / Y .. tempo do teste +/-
  X ............ aplica a sugestao da tela (ajuste automatico de um passo)
  G ............ GRAVA os ajustes na memoria do robo
  P ............ volta o robo ao padrao (ganhos 1,0 e forca minima 150)
  ESC .......... para tudo e sai

Uso:  python calibra_rodas.py            (transmissor na COM7, camera 0)
      python calibra_rodas.py --porta COM6 --camera 1
"""
import argparse
import math
import re
import threading
import time

import cv2
import numpy as np
import serial

from visao_etiquetas import acha_robos, desenha

ap = argparse.ArgumentParser()
ap.add_argument("--porta", default="COM7")
ap.add_argument("--camera", type=int, default=0)
a = ap.parse_args()

# ---------------- camera em thread (sempre o quadro mais novo) ----------------
cam = cv2.VideoCapture(a.camera, cv2.CAP_DSHOW)
cam.set(3, 1280); cam.set(4, 720)
quadro = [None]
rodando = [True]


def le_camera():
    while rodando[0]:
        ok, f = cam.read()
        if ok:
            quadro[0] = f


threading.Thread(target=le_camera, daemon=True).start()

# ---------------- transmissor ----------------
ser = serial.Serial()
ser.port, ser.baudrate, ser.timeout = a.porta, 115200, 0.02
ser.dtr = False; ser.rts = False
ser.open()
time.sleep(0.4); ser.read(100000)
respostas = []
cfg = {1: None, 2: None}


def le_serial():
    buf = ""
    while rodando[0]:
        try:
            buf += ser.read(4096).decode("ascii", "replace")
        except Exception:
            time.sleep(0.05); continue
        while "\n" in buf:
            l, buf = buf.split("\n", 1)
            l = l.strip()
            if "[ROBO]" in l:
                respostas.append(l[l.index("[ROBO]") + 7:])
                del respostas[:-6]
                m = re.search(r"ROBO_ID=(\d) gl=([\d.]+) gr=([\d.]+) dminl=(\d+) dminr=(\d+)", l)
                if m:
                    cfg[int(m.group(1))] = dict(gl=float(m.group(2)), gr=float(m.group(3)),
                                                dl=int(m.group(4)), dr=int(m.group(5)))
        time.sleep(0.01)


threading.Thread(target=le_serial, daemon=True).start()


def envia(rid, cmd):
    ser.write(f"@{rid} {cmd}\n".encode())


def para_todos():
    for _ in range(3):
        ser.write(b"stop\n"); time.sleep(0.03)


# ---------------- estado ----------------
robo = 1
vel = 150
tempo = 2.0
par = {1: dict(gl=1.0, gr=1.0, dl=150, dr=150), 2: dict(gl=1.0, gr=1.0, dl=150, dr=150)}
resultado = {1: "", 2: ""}
sugestao = {1: None, 2: None}
trilha = []
teste = None      # dict quando um teste esta rodando
aviso = ""

for r in (1, 2):
    envia(r, "motor.cfg"); time.sleep(0.15)
time.sleep(0.4)
for r in (1, 2):
    if cfg[r]:
        par[r] = dict(cfg[r])


def aplica(rid):
    p = par[rid]
    envia(rid, f"motor.gl {p['gl']:.3f}"); time.sleep(0.03)
    envia(rid, f"motor.gr {p['gr']:.3f}"); time.sleep(0.03)
    envia(rid, f"motor.dminl {p['dl']}"); time.sleep(0.03)
    envia(rid, f"motor.dminr {p['dr']}")


def pose_parado(rid, n=6):
    """Mediana de varias leituras com o robo parado (angulo em graus, sentido anti-horario)."""
    xs, ys, angs = [], [], []
    for _ in range(n):
        f = quadro[0]
        if f is not None:
            for r in acha_robos(f):
                if r["time"] == "nosso" and r["id"] == rid:
                    xs.append(r["centro"][0]); ys.append(r["centro"][1]); angs.append(r["angulo"])
        time.sleep(0.04)
    if not angs:
        return None
    ref = angs[0]
    rel = [((x - ref + 180) % 360) - 180 for x in angs]           # junta perto do primeiro
    ang = ref + float(np.median(rel))
    return float(np.median(xs)), float(np.median(ys)), ang


def roda_teste(rid, sentido):
    """Anda para frente (+1) ou de re (-1) e mede a curva. Roda numa thread."""
    global teste, aviso
    p0 = pose_parado(rid)
    if p0 is None:
        aviso = f"Nao achei o robo {rid} na camera"; teste = None; return
    trilha.clear()
    giro_acum, ang_ant = 0.0, p0[2]
    t0 = time.time(); ult = 0
    while time.time() - t0 < tempo and teste is not None:
        if time.time() - ult > 0.1:
            envia(rid, f"move {sentido * vel} {sentido * vel}"); ult = time.time()
        f = quadro[0]
        if f is not None:
            for r in acha_robos(f):
                if r["time"] == "nosso" and r["id"] == rid:
                    trilha.append(r["centro"])
                    d = ((r["angulo"] - ang_ant + 180) % 360) - 180
                    if abs(d) < 60:                    # pulo grande = leitura errada, ignora
                        giro_acum += d; ang_ant = r["angulo"]
        time.sleep(0.02)
    for _ in range(3):
        envia(rid, "stop"); time.sleep(0.03)
    time.sleep(0.5)
    p1 = pose_parado(rid)
    if p1 is None:
        aviso = "Perdi o robo no fim do teste"; teste = None; return
    dx, dy = p1[0] - p0[0], -(p1[1] - p0[1])                    # y para cima
    h = math.radians(p0[2])
    frente = (dx * math.cos(h) + dy * math.sin(h)) * sentido
    lado = (-dx * math.sin(h) + dy * math.cos(h))               # + = foi para a esquerda do robo
    giro = giro_acum
    # Para frente, giro + (anti-horario) = virou para a ESQUERDA = roda esquerda mais fraca.
    # Na re o efeito inverte.
    virou_esq = giro * sentido > 0
    txt = (f"{'FRENTE' if sentido > 0 else 'RE'}: andou {frente:.0f}px, "
           f"girou {abs(giro):.0f} graus para a {'ESQUERDA' if virou_esq else 'DIREITA'}")
    if frente < 15:
        txt += "  (quase nao andou: aumente a forca minima)"
    resultado[rid] = txt
    # sugestao de um passo: proporcional ao giro, limitado
    passo = min(0.25, abs(giro) / 400.0)
    if abs(giro) < 5:
        sugestao[rid] = None
        resultado[rid] += "  -> RETO! Aperte G para gravar"
    else:
        p = dict(par[rid])
        if virou_esq:      # esquerda fraca: sobe a esquerda (ou desce a direita se a esquerda ja estiver alta)
            if p["gl"] + passo <= 3.0: p["gl"] = round(p["gl"] + passo, 3)
            else: p["gr"] = round(max(0.3, p["gr"] - passo), 3)
        else:
            if p["gr"] + passo <= 3.0: p["gr"] = round(p["gr"] + passo, 3)
            else: p["gl"] = round(max(0.3, p["gl"] - passo), 3)
        sugestao[rid] = p
    teste = None


def comeca_teste(sentido):
    global teste
    if teste is not None:
        return
    aplica(robo)
    teste = {"robo": robo}
    threading.Thread(target=roda_teste, args=(robo, sentido), daemon=True).start()


cv2.namedWindow("Calibracao das rodas", cv2.WINDOW_NORMAL)
cv2.resizeWindow("Calibracao das rodas", 1280, 860)
while True:
    f = quadro[0]
    if f is None:
        time.sleep(0.05); continue
    tela = desenha(f, acha_robos(f))
    for i in range(1, len(trilha)):
        cv2.line(tela, tuple(map(int, trilha[i - 1])), tuple(map(int, trilha[i])), (255, 0, 255), 2)
    painel = np.zeros((150, tela.shape[1], 3), np.uint8)
    p = par[robo]
    linhas = [
        (f"ROBO {robo}   vel {vel}   tempo {tempo:.1f}s   "
         f"{'TESTANDO...' if teste else 'ESPACO=frente  B=re  G=grava  X=sugestao  ESC=sai'}", (0, 255, 255)),
        (f"ganho  ESQ {p['gl']:.2f} (Q/A)   DIR {p['gr']:.2f} (W/S)      "
         f"forca minima  ESQ {p['dl']} (E/D)   DIR {p['dr']} (R/F)", (255, 255, 255)),
        (resultado[robo] or "Coloque o robo no meio da arena, com espaco na frente, e aperte ESPACO", (120, 255, 120)),
        ((f"sugestao (X): ESQ {sugestao[robo]['gl']:.2f}  DIR {sugestao[robo]['gr']:.2f}" if sugestao[robo] else "")
         + ("   " + aviso if aviso else ""), (120, 200, 255)),
        ("robo: " + (respostas[-1] if respostas else ""), (180, 180, 180)),
    ]
    for i, (t, cor) in enumerate(linhas):
        cv2.putText(painel, t, (10, 26 + i * 28), cv2.FONT_HERSHEY_SIMPLEX, 0.62, cor, 2)
    cv2.imshow("Calibracao das rodas", np.vstack([tela, painel]))
    k = cv2.waitKey(30) & 0xFF
    if k == 255:
        continue
    aviso = ""
    if k == 27:
        teste = None
        para_todos()
        break
    ch = chr(k).lower()
    if teste is not None and ch != " ":
        continue
    if ch in "12":
        robo = int(ch); trilha.clear()
    elif ch == " ":
        comeca_teste(+1)
    elif ch == "b":
        comeca_teste(-1)
    elif ch in "qawsedrf":
        chave, passo = {"q": ("gl", 0.05), "a": ("gl", -0.05), "w": ("gr", 0.05), "s": ("gr", -0.05),
                        "e": ("dl", 5), "d": ("dl", -5), "r": ("dr", 5), "f": ("dr", -5)}[ch]
        if chave in ("gl", "gr"):
            p[chave] = round(min(3.0, max(0.3, p[chave] + passo)), 3)
        else:
            p[chave] = int(min(250, max(0, p[chave] + passo)))
        aplica(robo)
    elif ch == "v":
        vel = min(1023, vel + 25)
    elif ch == "c":
        vel = max(30, vel - 25)
    elif ch == "t":
        tempo = min(6.0, tempo + 0.5)
    elif ch == "y":
        tempo = max(0.5, tempo - 0.5)
    elif ch == "x" and sugestao[robo]:
        par[robo] = sugestao[robo]; sugestao[robo] = None; aplica(robo)
    elif ch == "g":
        aplica(robo); time.sleep(0.1); envia(robo, "motor.salva"); aviso = f"Robo {robo}: pedido de gravacao enviado"
    elif ch == "p":
        envia(robo, "motor.padrao"); par[robo] = dict(gl=1.0, gr=1.0, dl=150, dr=150)

rodando[0] = False
para_todos()
ser.close()
cv2.destroyAllWindows()
