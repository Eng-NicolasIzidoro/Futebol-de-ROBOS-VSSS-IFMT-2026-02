"""
Acha os 4 robos pelas etiquetas de cima (padrao VSSS: metade com a cor do time + 2 quadrados de identificacao).

  Nosso time ....... metade VERDE-AGUA. Robo 1 = marrom + VERMELHO. Robo 2 = marrom + ROSA.
  Time adversario .. metade AZUL.       Robo A = verde + vermelho.  Robo B = laranja + roxo.

A frente do robo e o lado da metade da cor do time (angulo 0 = para a direita da imagem,
90 = para cima, em graus, sentido anti-horario como na matematica).

Uso rapido (mostra o que achou numa foto ou na camera):
    python visao_etiquetas.py                 (camera 0)
    python visao_etiquetas.py foto.jpg        (salva foto_etiquetas.jpg ao lado)
As faixas de cor foram medidas na camera Logitech em 2026-12-10; ajuste FAIXAS se a luz mudar.
"""
import math
import sys

import cv2
import numpy as np

# (H min, S min, V min), (H max, S max, V max) no HSV do OpenCV (H vai de 0 a 180)
FAIXAS = {
    "verdeagua": [((84, 150, 60), (100, 255, 255))],
    "azul":      [((101, 150, 110), (125, 255, 255))],
    "rosa":      [((138, 45, 120), (168, 255, 255))],
    "roxo":      [((120, 40, 50), (142, 255, 150))],
    "vermelho":  [((0, 175, 120), (8, 255, 255)), ((170, 175, 120), (180, 255, 255))],
    "laranja":   [((2, 150, 90), (16, 255, 255))],
    "verde":     [((60, 100, 50), (83, 255, 255))],
}
AREA_MIN_TIME = 200      # px da metade colorida (camera alta, 640x480: ~440 px; camera baixa: ~3000 px)
AREA_MIN_ID = 25         # px minimos de uma cor de identificacao dentro do quadrado


def define_faixa(nome, hmin, hmax, smin, vmin):
    """Muda a faixa de uma cor (usado pela aba Nossos robos do programa principal).
    hmin > hmax = faixa que passa pelo 180/0 (vermelho)."""
    hmin, hmax, smin, vmin = int(hmin), int(hmax), int(smin), int(vmin)
    if hmin <= hmax:
        FAIXAS[nome] = [((hmin, smin, vmin), (hmax, 255, 255))]
    else:
        FAIXAS[nome] = [((hmin, smin, vmin), (180, 255, 255)), ((0, smin, vmin), (hmax, 255, 255))]


def mascara_cor(quadro, nome):
    """Mascara (0/255) de uma cor no quadro BGR, para mostrar na tela de ajuste."""
    return mascara(cv2.cvtColor(cv2.GaussianBlur(quadro, (5, 5), 0), cv2.COLOR_BGR2HSV), nome)


def amostra_cor(quadro, x, y, raio=4):
    """HSV mediano em volta de (x, y): para pegar a cor clicando na imagem."""
    hsv = cv2.cvtColor(quadro, cv2.COLOR_BGR2HSV)
    h, w = hsv.shape[:2]
    x, y = int(min(max(x, raio), w - raio - 1)), int(min(max(y, raio), h - raio - 1))
    p = hsv[y - raio:y + raio + 1, x - raio:x + raio + 1].reshape(-1, 3)
    hs = p[:, 0].astype(int)
    if hs.max() - hs.min() > 90:                 # vermelho: parte perto de 0 e parte perto de 180
        hs = np.where(hs < 90, hs + 180, hs)
    return int(np.median(hs)) % 180, int(np.median(p[:, 1])), int(np.median(p[:, 2]))


def mascara(hsv, nome):
    m = None
    for lo, hi in FAIXAS[nome]:
        k = cv2.inRange(hsv, lo, hi)
        m = k if m is None else (m | k)
    return m


def _identifica(time, contagem):
    if time == "nosso":
        if contagem["rosa"] >= AREA_MIN_ID and contagem["rosa"] >= 0.5 * contagem["vermelho"]:
            return 2
        if contagem["vermelho"] >= AREA_MIN_ID:
            return 1
        return None
    contagem = {**{n: 0 for n in ("rosa", "roxo", "vermelho", "laranja", "verde")}, **contagem}
    if contagem["verde"] >= AREA_MIN_ID:
        return "A"
    if contagem["roxo"] >= AREA_MIN_ID or contagem["laranja"] >= AREA_MIN_ID:
        return "B"
    return None


def acha_robos(quadro, so_nossos=False):
    """Devolve uma lista de dicts: time ('nosso'/'azul'), id (1, 2, 'A', 'B' ou None),
    centro (x, y) do quadrado inteiro, angulo (graus) e lado (px). so_nossos=True ignora o time azul."""
    hsv = cv2.cvtColor(cv2.GaussianBlur(quadro, (5, 5), 0), cv2.COLOR_BGR2HSV)
    nomes = ("rosa", "vermelho") if so_nossos else ("rosa", "roxo", "vermelho", "laranja", "verde")
    ids = {n: mascara(hsv, n) for n in nomes}
    robos = []
    times = (("nosso", "verdeagua"),) if so_nossos else (("nosso", "verdeagua"), ("azul", "azul"))
    for time, cor in times:
        m = cv2.morphologyEx(mascara(hsv, cor), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        conts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in conts:
            if cv2.contourArea(c) < AREA_MIN_TIME:
                continue
            (cx, cy), (w, h), ang = cv2.minAreaRect(c)
            longo, curto = max(w, h), min(w, h)
            if curto < 0.25 * longo:          # fita comprida demais: nao e etiqueta
                continue
            # direcao perpendicular ao lado comprido: a outra metade do quadrado fica de um dos dois lados
            a = math.radians(ang if w < h else ang + 90)
            normal = np.array((math.cos(a), math.sin(a)))
            melhor = None
            for sinal in (1, -1):
                p = np.array((cx, cy)) + sinal * normal * curto
                caixa = cv2.boxPoints(((p[0], p[1]), (w, h), ang)).astype(np.int32)
                regiao = np.zeros(m.shape, np.uint8)
                cv2.fillConvexPoly(regiao, caixa, 255)
                cont = {n: int(cv2.countNonZero(k & regiao)) for n, k in ids.items()}
                total = sum(cont.values())
                # o lado certo tem as cores de id; sem cor nenhuma, o lado escuro (saturacao alta do papel)
                pontos = total + float(cv2.mean(hsv[:, :, 1], regiao)[0]) * 0.01
                if melhor is None or pontos > melhor[0]:
                    melhor = (pontos, sinal, cont, p)
            _, sinal, cont, p = melhor
            if sum(cont.values()) < AREA_MIN_ID:     # sem quadrados de id ao lado: e outra coisa azul/verde
                continue
            centro = (np.array((cx, cy)) + p) / 2
            frente = np.array((cx, cy)) - centro          # do meio do quadrado para a metade do time
            angulo = math.degrees(math.atan2(-frente[1], frente[0]))
            robos.append({"time": time, "id": _identifica(time, cont), "centro": (int(centro[0]), int(centro[1])),
                          "angulo": round(angulo), "lado": int(longo), "cores": cont})
    return robos


def desenha(quadro, robos):
    out = quadro.copy()
    for r in robos:
        x, y = r["centro"]
        cor = (0, 200, 0) if r["time"] == "nosso" else (255, 120, 0)
        a = math.radians(r["angulo"])
        ponta = (int(x + math.cos(a) * r["lado"]), int(y - math.sin(a) * r["lado"]))
        cv2.circle(out, (x, y), r["lado"] // 2 + 6, cor, 2)
        cv2.arrowedLine(out, (x, y), ponta, (0, 255, 255), 3, tipLength=0.3)
        nome = f"{'R' if r['time'] == 'nosso' else 'Adv '}{r['id'] if r['id'] is not None else '?'} {r['angulo']}"
        cv2.putText(out, nome, (x - 40, y - r["lado"] // 2 - 14), 0, 0.8, (0, 0, 0), 4)
        cv2.putText(out, nome, (x - 40, y - r["lado"] // 2 - 14), 0, 0.8, (255, 255, 255), 2)
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1:
        q = cv2.imdecode(np.fromfile(sys.argv[1], np.uint8), cv2.IMREAD_COLOR)
        rs = acha_robos(q)
        for r in rs:
            print(r)
        saida = sys.argv[1].rsplit(".", 1)[0] + "_etiquetas.jpg"
        cv2.imencode(".jpg", desenha(q, rs))[1].tofile(saida)
        print("salvo:", saida)
    else:
        cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        cam.set(3, 1280); cam.set(4, 720)
        while True:
            ok, q = cam.read()
            if not ok:
                break
            cv2.imshow("etiquetas (ESC sai)", desenha(q, acha_robos(q)))
            if cv2.waitKey(1) == 27:
                break
