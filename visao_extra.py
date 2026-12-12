"""Refino da deteccao do robo e da bola, para o piso e a luz reais (sem depender de um tom fixo).

Usado pelo simulador e pelo main.py. Todas as funcoes recebem o quadro BGR recortado, o dicionario
"game" devolvido pelo detector e a escala em mm por pixel.
"""
import math

import numpy as np


def normaliza(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


ESCURO = 42      # tons abaixo disso: papel do topo e interruptor (a sombra fica em ~55)


def robo_escuro(cv2, quadro, game, conv):
    """Acha o robo de topo azul-escuro: o melhor quadrado de 6 a 11 cm entre varios limites de tom.

    A exposicao da camera muda o tempo todo, entao um limite fixo falha; a sombra e a madeira
    nao formam um quadrado cheio desse tamanho. Sem candidato, mantem o que o detector achou.
    """
    azul, _, vermelho = cv2.split(quadro)
    cinza = cv2.cvtColor(quadro, cv2.COLOR_BGR2GRAY)
    cor = cv2.subtract(azul, vermelho)
    campo = sorted(cinza[::8, ::8].ravel())[cinza[::8, ::8].size // 2]
    mascaras = [cinza < lim for lim in (14, 18, 22, 28, 34, 40, 48)]
    mascaras += [cinza < parte * campo for parte in (0.4, 0.5, 0.6)]
    # papel azul sob luz forte fica claro: ai vale so o tom, comparado com a claridade do campo
    mascaras += [(cor > folga) & (cinza < 0.8 * campo) for folga in (15, 30, 45)]
    mascaras += [(cor > folga) & (cinza < 75) for folga in (3, 6, 10, 18, 28)]   # sombra puxa p/ vermelho
    melhor = None
    # a fita verde da frente faz parte do robo: sem ela o topo escuro fica furado e deixa de ser um quadrado
    verde = cv2.inRange(cv2.cvtColor(quadro, cv2.COLOR_BGR2HSV), VERDE[0], VERDE[1]) > 0
    tem_verde = verde.sum() > 150
    for mascara in mascaras:
        mascara = (mascara | verde).astype("uint8")
        for operacao, k in ((cv2.MORPH_CLOSE, 9), (cv2.MORPH_OPEN, 9)):
            mascara = cv2.morphologyEx(mascara, operacao, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))
        contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in contornos:
            (x, y), (w, h), _ = cv2.minAreaRect(c)
            if min(w, h) * conv < 62 or max(w, h) * conv > 135 or max(w, h) > 1.35 * min(w, h):
                continue
            if tem_verde:           # com a fita no quadro, o robo e o quadrado que a contem
                dentro = np.zeros(verde.shape, "uint8")
                cv2.drawContours(dentro, [c], -1, 1, -1)
                if (verde & (dentro > 0)).sum() < 0.4 * verde.sum():
                    continue
            cheio = cv2.contourArea(c) / (w * h)
            nota = cheio - 0.2 * (max(w, h) / min(w, h) - 1)       # prefere cheio e quadrado
            if cheio > 0.78 and (melhor is None or nota > melhor[0]):
                cantos = cv2.boxPoints(cv2.minAreaRect(c))
                dx, dy = cantos[1] - cantos[0]
                melhor = (nota, complex(x, y), complex(max(w, h), min(w, h)), math.atan2(float(dy), float(dx)))
    if melhor:
        game["team_yellow"][1] = {"id": 1, "pos": melhor[1] * conv, "dimension": melhor[2] * conv,
                                  "eixo": melhor[3],        # direcao de uma das bordas da caixa
                                  "orientation": 0, "orientation_ok": False, "vector": 0,
                                  "colors": ["yellow", "yellow"]}


def tira_da_sombra(cv2, quadro, game, conv):
    """Se o circulo achado for a sombra da bola (escuro), procura a bola colada nele.

    A bola e mais azulada que a madeira em volta; a sombra nao.
    """
    if not game["ball"]["ok"]:
        return
    centro = game["ball"]["pos"] / conv
    x, y, m = int(centro.real), int(centro.imag), int(55 / conv)     # janela de +-5,5 cm
    x0, y0 = max(x - m, 0), max(y - m, 0)
    janela = quadro[y0:y + m, x0:x + m]
    if janela.size == 0:
        return
    cinza = cv2.cvtColor(janela, cv2.COLOR_BGR2GRAY)
    cy, cx = min(y - y0, cinza.shape[0] - 1), min(x - x0, cinza.shape[1] - 1)
    meio = cinza[max(cy - 5, 0):cy + 6, max(cx - 5, 0):cx + 6]
    azul, _, vermelho = cv2.split(janela.astype("int16"))
    tom = azul - vermelho
    local = sorted(tom.ravel())[tom.size // 2]
    tom_meio = tom[max(cy - 5, 0):cy + 6, max(cx - 5, 0):cx + 6]
    escuro = sorted(meio.ravel())[meio.size // 2] < 0.6 * sorted(cinza.ravel())[cinza.size // 2]
    if not escuro and sorted(tom_meio.ravel())[tom_meio.size // 2] > local - 12:
        return                      # centro claro e sem tom de sombra: e a propria bola
    mascara = ((tom > local + 12) & (cinza > 55)).astype("uint8")
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    n, _, medidas, centros = cv2.connectedComponentsWithStats(mascara)
    if n < 2:
        return
    i = max(range(1, n), key=lambda k: medidas[k][4])
    if medidas[i][4] * conv ** 2 < 200:      # menor que 2 cm2: ruido
        return
    game["ball"] = {"ok": True, "pos": (complex(*centros[i]) + complex(x0, y0)) * conv,
                    "dimension": game["ball"]["dimension"]}


def frente_pelo_interruptor(cv2, quadro, game, conv):
    """Topo escuro e liso nao diz qual lado e a frente: usa o interruptor, que sai por ela.

    Altera a orientacao do robo em game. Nao faz nada se o topo for claro.
    """
    robo = game["team_yellow"].get(1)
    if not robo:
        return
    cinza = cv2.cvtColor(quadro, cv2.COLOR_BGR2GRAY)
    centro = robo["pos"] / conv
    x, y = int(centro.real), int(centro.imag)
    meio = cinza[max(y - 10, 0):y + 10, max(x - 10, 0):x + 10]
    if meio.size == 0 or ("eixo" not in robo and sorted(meio.ravel())[meio.size // 2] >= ESCURO):
        return
    lado = abs(robo["dimension"].imag) / conv          # o menor lado do contorno, em px
    melhor = None
    # 1o: os fios amarelos do interruptor, que aparecem ate dentro da sombra
    m = int(1.2 * lado)
    x0, y0 = max(x - m, 0), max(y - m, 0)
    hsv = cv2.cvtColor(quadro[y0:y + m, x0:x + m], cv2.COLOR_BGR2HSV)
    amarelo = cv2.inRange(hsv, (14, 95, 55), (38, 255, 255))
    pontos = [complex(c + x0, l + y0) - centro for l, c in zip(*amarelo.nonzero())]
    pontos = [d for d in pontos if 0.35 * lado <= abs(d) <= 1.15 * lado]
    if len(pontos) >= 6:
        melhor = (len(pontos), sum(pontos) / len(pontos))
    # 2o: o proprio interruptor, escuro, fora da caixa
    n, _, medidas, centros = cv2.connectedComponentsWithStats((cinza < ESCURO).astype("uint8"))
    for i in range(1, n if melhor is None else 1):
        area = medidas[i][4]
        d = complex(*centros[i]) - centro
        if 0.012 * lado ** 2 <= area <= 0.15 * lado ** 2 and 0.55 * lado <= abs(d) <= 1.25 * lado:
            if melhor is None or area > melhor[0]:
                melhor = (area, d)
    robo["orientation_ok"] = melhor is not None
    if melhor:
        d = melhor[1]
        angulo = math.atan2(d.imag, d.real)
        if "eixo" in robo:      # o fio do interruptor entorta: a direcao exata vem das bordas
            quarto = math.pi / 2
            angulo = normaliza(robo["eixo"] + quarto * round(normaliza(angulo - robo["eixo"]) / quarto))
        robo["orientation"] = angulo
        robo["vector"] = complex(math.cos(angulo), math.sin(angulo))


AMARELO = ((18, 110, 110), (36, 255, 255))      # bola amarela


def bola_amarela(cv2, quadro, game, conv):
    """Se o detector perdeu a bola, acha a mancha amarela redonda do tamanho dela (o gol amarelo e comprido)."""
    if game["ball"]["ok"]:
        return
    mascara = cv2.inRange(cv2.cvtColor(quadro, cv2.COLOR_BGR2HSV), AMARELO[0], AMARELO[1])
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
    n, _, medidas, centros = cv2.connectedComponentsWithStats(mascara)
    melhor = None
    for i in range(1, n):
        x, y, w, h, area = medidas[i]
        d_mm = 2 * math.sqrt(area / math.pi) * conv
        if 18 <= d_mm <= 55 and max(w, h) <= 1.5 * min(w, h) and area >= 0.6 * w * h * 0.785:
            if melhor is None or area > medidas[melhor][4]:
                melhor = i
    if melhor is not None:
        game["ball"] = {"ok": True, "pos": complex(*centros[melhor]) * conv, "dimension": game["ball"]["dimension"]}


VERDE = ((45, 90, 70), (112, 255, 255))    # fita verde-agua (matiz ~93) colada na frente do robo


def frente_pelo_verde(cv2, quadro, game, conv):
    """A fita verde na frente do robo manda: a frente e o lado para onde o verde esta. True se achou."""
    robo = game["team_yellow"].get(1)
    if not robo:
        return False
    centro = robo["pos"] / conv
    x, y = int(centro.real), int(centro.imag)
    lado = abs(robo["dimension"].imag) / conv
    m = int(1.2 * lado)
    x0, y0 = max(x - m, 0), max(y - m, 0)
    hsv = cv2.cvtColor(quadro[y0:y + m, x0:x + m], cv2.COLOR_BGR2HSV)
    verde = cv2.inRange(hsv, VERDE[0], VERDE[1])
    pontos = [complex(c + x0, l + y0) - centro for l, c in zip(*verde.nonzero())]
    pontos = [d for d in pontos if abs(d) <= 0.9 * lado]
    if len(pontos) < 0.03 * lado ** 2:
        return False
    d = sum(pontos) / len(pontos)
    # a perspectiva desloca o topo para cima: o vetor mais limpo vai do miolo escuro ate o verde
    cinza = cv2.cvtColor(quadro[y0:y + m, x0:x + m], cv2.COLOR_BGR2GRAY)
    escuro = (cinza < 45) & (verde == 0)
    escuro = escuro.nonzero()
    if len(escuro[0]) > 0.15 * lado ** 2:
        miolo = complex(escuro[1].mean() + x0, escuro[0].mean() + y0) - centro
        d = sum(pontos) / len(pontos) - miolo
    if abs(d) < 0.04 * lado:                # verde espalhado por igual: nao diz o lado
        return False
    angulo = math.atan2(d.imag, d.real)
    robo["angulo_bruto"] = angulo               # direcao medida pelo verde, sem arredondar para os eixos da caixa
    if "eixo" in robo:
        quarto = math.pi / 2
        angulo = normaliza(robo["eixo"] + quarto * round(normaliza(angulo - robo["eixo"]) / quarto))
    robo["orientation"], robo["orientation_ok"] = angulo, True
    robo["vector"] = complex(math.cos(angulo), math.sin(angulo))
    return True


def segura_frente(game, anterior):
    """Se o interruptor sumir com o robo parado, mantem a frente de antes. Devolve a nova referencia."""
    robo = game["team_yellow"].get(1)
    if not robo:
        return anterior
    if robo["orientation_ok"]:
        return robo["pos"], robo["orientation"]
    if anterior and "eixo" in robo and abs(robo["pos"] - anterior[0]) < 12:
        quarto = math.pi / 2
        angulo = normaliza(robo["eixo"] + quarto * round(normaliza(anterior[1] - robo["eixo"]) / quarto))
        if abs(normaliza(angulo - anterior[1])) < math.radians(12):
            robo["orientation"], robo["orientation_ok"] = angulo, True
            robo["vector"] = complex(math.cos(angulo), math.sin(angulo))
    return anterior


class Refinador:
    """Aplica as quatro etapas, na ordem certa, guardando a frente do quadro anterior."""

    def __init__(self):
        self.referencia = None

    def aplica(self, cv2, quadro, game, conv):
        tira_da_sombra(cv2, quadro, game, conv)
        bola_amarela(cv2, quadro, game, conv)
        robo_escuro(cv2, quadro, game, conv)
        if not frente_pelo_verde(cv2, quadro, game, conv):
            frente_pelo_interruptor(cv2, quadro, game, conv)
        self.referencia = segura_frente(game, self.referencia)
