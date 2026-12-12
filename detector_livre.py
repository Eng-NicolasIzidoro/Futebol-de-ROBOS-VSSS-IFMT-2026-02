"""
Detector de BOLA e ROBO de qualquer cor.

Nao procura cores fixas. A BOLA de golfe e achada automaticamente pelo formato:
uma borda circular do tamanho certo, de qualquer cor. O ROBO e o que e diferente
do campo, quadrado e maior que a bola.

Marcar com o mouse (botoes da interface) e opcional para a bola:
  - bola: aprende o tamanho dela (e usa a cor so como desempate);
  - robo: aprende o tamanho, a cor, a aparencia do topo e para onde e a frente.
"""
import os
from cmath import phase, rect

import cv2
import numpy as np

# Tamanhos aceitos quando o objeto ainda nao foi marcado (cm)
GOLFE_CM = 4.27             # diametro oficial da bola de golfe
BOLA_CM = (2.6, 6.8)        # folga para o ajuste do H nao ficar exato
BORDA_MIN = 0.72            # fracao da volta que precisa ter borda circular
CANTOS_MAX = 0.05           # quanto o raio pode oscilar 4x por volta (quadrados passam disso)
ROBO_CM = (5.5, 12.0)

PESO_L = 0.6            # peso do brilho (menor = ignora mais as sombras)
PESO_CLARO = 0.2        # peso do que e mais claro que o campo (ignora reflexos da luz)
QUADROS_SEGURA = 5      # quadros em que a ultima posicao da bola e mantida
POLAR = (64, 180)       # (raios, angulos) da assinatura de aparencia do robo


def distancia_cor(lab, cor):
    d = lab.astype(np.float32) - np.float32(cor)
    d[..., 0] *= PESO_L
    return np.sqrt((d * d).sum(axis=-1))


class Objeto:
    """Um contorno encontrado, com as medidas usadas na classificacao (em px)."""

    def __init__(self, contorno, mask, lab):
        self.contorno = contorno
        self.area = cv2.contourArea(contorno)
        (cx, cy), self.raio = cv2.minEnclosingCircle(contorno)
        (rx, ry), (w, h), _ = cv2.minAreaRect(contorno)
        self.centro_circulo = complex(cx, cy)
        self.centro_rect = complex(rx, ry)
        self.diametro = 2 * np.sqrt(self.area / np.pi)
        self.lado = np.sqrt(max(w * h, 1))
        self.dimensao = complex(max(w, h), min(w, h))
        self.redondo = self.area / max(np.pi * self.raio ** 2, 1)
        self.retangular = self.area / max(w * h, 1)
        self.proporcao = max(w, h) / max(min(w, h), 1)

        x, y, bw, bh = cv2.boundingRect(contorno)
        dentro = np.zeros((bh, bw), np.uint8)
        cv2.drawContours(dentro, [contorno], -1, 255, -1, offset=(-x, -y))
        pixels = lab[y:y + bh, x:x + bw][(dentro > 0) & (mask[y:y + bh, x:x + bw] > 0)]
        self.cor = np.median(pixels, axis=0) if len(pixels) else np.zeros(3)

    def contem(self, ponto):
        return cv2.pointPolygonTest(self.contorno, (ponto.real, ponto.imag), False) >= 0


def encontrar(mask, lab, area_min):
    contornos, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return [Objeto(c, mask, lab) for c in contornos if cv2.contourArea(c) >= area_min]


def assinatura(cinza, centro, raio):
    """Topo do robo desenrolado em coordenadas polares: girar vira deslocar linhas."""
    p = cv2.warpPolar(cinza, POLAR, (centro.real, centro.imag), raio,
                      cv2.INTER_LINEAR | cv2.WARP_FILL_OUTLIERS).astype(np.float32)
    p -= p.mean(axis=0, keepdims=True)
    norma = np.linalg.norm(p)
    return p / norma if norma > 1e-6 else p


def correlacao_angular(atual, referencia):
    """Semelhanca para cada giro possivel (passo de 360/POLAR[1] graus)."""
    f = np.fft.rfft(atual, axis=0) * np.conj(np.fft.rfft(referencia, axis=0))
    return np.fft.irfft(f.sum(axis=1), n=atual.shape[0])


def bordas(img):
    """Gradiente do canal que mais muda em cada pixel: funciona em qualquer cor."""
    suave = cv2.GaussianBlur(img, (5, 5), 1.2)
    gx = cv2.Sobel(suave, cv2.CV_32F, 1, 0)
    gy = cv2.Sobel(suave, cv2.CV_32F, 0, 1)
    bx, gx, rx = cv2.split(gx)
    by, gy, ry = cv2.split(gy)
    forca = gx * gx + gy * gy
    for cx, cy in ((bx, by), (rx, ry)):
        f = cx * cx + cy * cy
        maior = f > forca
        np.copyto(gx, cx, where=maior)
        np.copyto(gy, cy, where=maior)
        np.maximum(forca, f, out=forca)
    return suave, gx, gy, cv2.sqrt(forca)


_ANGULOS = np.linspace(0, 2 * np.pi, 72, endpoint=False)
_COS, _SEN = np.cos(_ANGULOS), np.sin(_ANGULOS)


def medir_borda(gx, gy, mag, centro, raio):
    """Fracao da volta com borda apontando para o centro, e os pontos dessa borda."""
    folga = max(2.0, 0.1 * raio)
    r = np.arange(raio - folga, raio + folga + 0.5, 1.0)[:, None]
    x = np.rint(centro.real + r * _COS).astype(np.int32)
    y = np.rint(centro.imag + r * _SEN).astype(np.int32)
    h, w = mag.shape
    dentro = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    x, y = np.clip(x, 0, w - 1), np.clip(y, 0, h - 1)
    m = mag[y, x]
    radial = np.abs(gx[y, x] * _COS + gy[y, x] * _SEN) / (m + 1e-6)
    forca = np.where(dentro & (m > 60) & (radial > 0.85), m, 0)
    i = forca.argmax(axis=0)
    j = np.arange(len(_ANGULOS))
    ok = forca[i, j] > 0
    return ok.mean(), x[i, j][ok] + 1j * y[i, j][ok]


def ajustar_circulo(pontos):
    """Circulo que melhor passa pelos pontos (minimos quadrados)."""
    x, y = pontos.real, pontos.imag
    a = np.column_stack([2 * x, 2 * y, np.ones(len(x))])
    cx, cy, c = np.linalg.lstsq(a, x * x + y * y, rcond=None)[0]
    return complex(cx, cy), float(np.sqrt(max(c + cx * cx + cy * cy, 0)))


_HARMONICOS = np.column_stack([np.ones(72), _COS, _SEN, np.cos(4 * _ANGULOS), np.sin(4 * _ANGULOS)])


def medir_cantos(gx, gy, mag, centro, raio):
    """Quanto o contorno tem cantos: ~0 em uma bola, alto em etiquetas e pecas quadradas."""
    r = np.arange(0.7 * raio, 1.45 * raio, 0.5)[:, None]
    h, w = mag.shape
    x = np.clip(np.rint(centro.real + r * _COS).astype(np.int32), 0, w - 1)
    y = np.clip(np.rint(centro.imag + r * _SEN).astype(np.int32), 0, h - 1)
    m = mag[y, x]
    radial = np.abs(gx[y, x] * _COS + gy[y, x] * _SEN)
    f = np.where(radial > 0.5 * m, m, 0)
    maximo = f.max(axis=0)
    j = np.arange(len(_ANGULOS))
    i = (f >= 0.6 * maximo).argmax(axis=0)         # primeira borda forte, de dentro para fora
    for _ in range(int(0.3 * raio) + 2):            # sobe ate o pico dessa borda
        prox = np.minimum(i + 1, len(r) - 1)
        i = np.where(f[prox, j] > f[i, j], prox, i)
    dist = r[i, 0]
    ok = maximo > 60
    if ok.sum() < 20:
        return 1.0
    usar = ok
    for _ in range(3):                              # descarta pontos fora (objeto encostado)
        coef = np.linalg.lstsq(_HARMONICOS[usar], dist[usar], rcond=None)[0]
        erro = np.abs(dist - _HARMONICOS @ coef)
        usar = ok & (erro < max(1.5, 2.0 * np.median(erro[ok])))
    return float(np.hypot(coef[3], coef[4]) / coef[0])


def achar_circulos(img, raio_min, raio_max):
    """Todos os circulos da imagem nessa faixa de raio: [(centro, raio, borda)]."""
    suave, gx, gy, mag = bordas(img)
    sementes = []
    for canal in cv2.split(suave):
        achados = cv2.HoughCircles(canal, cv2.HOUGH_GRADIENT, dp=1.2, minDist=max(raio_min, 6),
                                   param1=70, param2=12,
                                   minRadius=int(raio_min), maxRadius=int(np.ceil(raio_max)))
        if achados is not None:
            sementes += [(complex(x, y), float(r)) for x, y, r in achados[0][:25]]

    circulos = []
    for centro, raio in sementes:
        borda, pontos = medir_borda(gx, gy, mag, centro, raio)
        if borda < 0.5:
            continue
        centro, raio = ajustar_circulo(pontos)
        if not raio_min <= raio <= raio_max:
            continue
        borda, _ = medir_borda(gx, gy, mag, centro, raio)
        if borda >= BORDA_MIN and medir_cantos(gx, gy, mag, centro, raio) <= CANTOS_MAX:
            circulos.append((centro, raio, borda))

    circulos.sort(key=lambda c: -c[2])
    unicos = []
    for c in circulos:
        if all(abs(c[0] - u[0]) > u[1] for u in unicos):
            unicos.append(c)
    return unicos


class DetectorLivre:
    def __init__(self, arquivo=None):
        self.arquivo = arquivo
        self.fundo = None           # imagem do campo vazio (opcional)
        self.bola = None            # {'cor', 'diametro'}
        self.robo = None            # {'cor', 'lado'}
        self.ref_polar = None       # aparencia do topo quando a frente foi marcada
        self.ref_angulo = 0.0
        self.esquecer_posicoes()
        self.carregar()

    def esquecer_posicoes(self):
        self.pos_bola = None
        self.dim_bola = 0
        self.perdida_bola = 0
        self.pos_robo = None
        self.perdido_robo = 0
        self.angulo = None
        self.pendente = None        # centro do robo esperando o clique da frente

    # CALIBRACAO ============================================================
    def carregar(self):
        if not self.arquivo or not os.path.exists(self.arquivo):
            return
        try:
            with np.load(self.arquivo) as d:
                if 'fundo' in d:
                    self.fundo = d['fundo']
                if 'bola' in d:
                    self.bola = {'cor': d['bola'][:3], 'diametro': float(d['bola'][3])}
                if 'robo' in d:
                    self.robo = {'cor': d['robo'][:3], 'lado': float(d['robo'][3])}
                if 'ref_polar' in d:
                    self.ref_polar = d['ref_polar']
                    self.ref_angulo = float(d['ref_angulo'])
        except (OSError, ValueError, KeyError) as erro:
            print('[VISAO] calibracao ignorada:', erro)

    def salvar(self):
        if not self.arquivo:
            return
        d = {}
        if self.fundo is not None:
            d['fundo'] = self.fundo
        if self.bola is not None:
            d['bola'] = np.append(self.bola['cor'], self.bola['diametro'])
        if self.robo is not None:
            d['robo'] = np.append(self.robo['cor'], self.robo['lado'])
        if self.ref_polar is not None:
            d['ref_polar'] = self.ref_polar
            d['ref_angulo'] = self.ref_angulo
        np.savez_compressed(self.arquivo, **d)

    def capturar_fundo(self, img):
        self.fundo = cv2.GaussianBlur(img, (5, 5), 0)
        self.salvar()

    def limpar(self):
        self.fundo = self.bola = self.robo = self.ref_polar = None
        self.esquecer_posicoes()
        if self.arquivo and os.path.exists(self.arquivo):
            os.remove(self.arquivo)

    # SEGMENTACAO ===========================================================
    def segmentar(self, img, contraste):
        """Mascara de tudo que e diferente do campo."""
        suave = cv2.GaussianBlur(img, (5, 5), 0)
        lab = cv2.cvtColor(suave, cv2.COLOR_BGR2LAB)

        if self.fundo is not None and self.fundo.shape == img.shape:
            referencia = cv2.cvtColor(self.fundo, cv2.COLOR_BGR2LAB).astype(np.float32)
        else:
            # Sem foto do campo vazio: a cor do campo e a mais comum no meio da imagem
            h, w = lab.shape[:2]
            meio = lab[h // 6: h - h // 6, w // 6: w - w // 6][::4, ::4].reshape(-1, 3)
            q = (meio // 24).astype(np.int32)
            chave = q[:, 0] * 121 + q[:, 1] * 11 + q[:, 2]
            valores, contagem = np.unique(chave, return_counts=True)
            referencia = np.median(meio[chave == valores[contagem.argmax()]], axis=0)

        d = lab.astype(np.float32) - np.float32(referencia)
        d[..., 0] *= np.where(d[..., 0] > 0, PESO_CLARO, PESO_L)
        mask = np.uint8(np.sqrt((d * d).sum(axis=-1)) > contraste) * 255
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))
        return mask, lab

    def _juntar(self, mask, cm_px):
        """Une partes proximas (etiquetas, pecas) que pertencem ao mesmo robo."""
        folga = 0.8 / cm_px if self.robo is None else self.robo['lado'] * 0.11
        k = int(np.clip(folga, 3, 41)) | 1
        return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k)))

    # MARCACAO COM O MOUSE ==================================================
    def marcar_bola(self, img, ponto, contraste):
        mask, lab = self.segmentar(img, contraste)
        achados = [o for o in encontrar(mask, lab, 20) if o.contem(ponto)]
        if not achados:
            return False
        o = min(achados, key=lambda o: o.area)
        if o.area > 0.05 * mask.size:
            return False
        self.bola = {'cor': o.cor, 'diametro': float(o.diametro)}
        self.pos_bola = o.centro_circulo
        self.perdida_bola = 0
        self.salvar()
        return True

    def marcar_robo(self, img, ponto, contraste, cm_px):
        """1o clique: no robo."""
        mask, lab = self.segmentar(img, contraste)
        anterior, self.robo = self.robo, None   # junta as partes sem usar o tamanho antigo
        achados = [o for o in encontrar(self._juntar(mask, cm_px), lab, 60) if o.contem(ponto)]
        self.robo = anterior
        if not achados:
            return False
        o = min(achados, key=lambda o: o.area)
        if o.area > 0.15 * mask.size:
            return False
        self.robo = {'cor': o.cor, 'lado': float(o.lado)}
        self.pos_robo = o.centro_rect
        self.perdido_robo = 0
        self.angulo = None
        self.ref_polar = None
        self.pendente = o.centro_rect
        return True

    def marcar_frente(self, img, ponto):
        """2o clique: na direcao da frente do robo."""
        if self.pendente is None or abs(ponto - self.pendente) < 3:
            return False
        cinza = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        self.ref_angulo = phase(ponto - self.pendente)
        self.ref_polar = assinatura(cinza, self.pendente, self.robo['lado'] * 0.6)
        self.angulo = self.ref_angulo
        self.pendente = None
        self.salvar()
        return True

    # DETECCAO ==============================================================
    def _faixa_bola(self, cm_px):
        """Raio minimo e maximo da bola, em px."""
        if self.bola is not None:
            d = self.bola['diametro']
            return max(0.35 * d, 4), max(0.68 * d, 6)
        return max(BOLA_CM[0] / 2 / cm_px, 4), max(BOLA_CM[1] / 2 / cm_px, 6)

    def _achar_bola(self, img, mask, lab, cm_px):
        """Retorna (centro, raio) da bola ou None."""
        raio_min, raio_max = self._faixa_bola(cm_px)
        esperado = self.bola['diametro'] / 2 if self.bola is not None else GOLFE_CM / 2 / cm_px
        rastreando = self.pos_bola is not None and self.perdida_bola <= QUADROS_SEGURA
        objetos = encontrar(mask, lab, max(0.5 * np.pi * raio_min ** 2, 20))
        # circulo desenhado no topo de um robo (adesivo, furo) nao e a bola
        robos = [o for o in encontrar(self._juntar(mask, cm_px), lab, np.pi * raio_min ** 2)
                 if self._parece_robo(o, cm_px)]

        # primeiro procura so em volta da ultima posicao (rapido); se nao achar, na imagem toda
        circulos = []
        if rastreando:
            janela = int(max(6 * raio_max, 18 / cm_px))
            x0 = max(int(self.pos_bola.real) - janela, 0)
            y0 = max(int(self.pos_bola.imag) - janela, 0)
            parte = img[y0:int(self.pos_bola.imag) + janela, x0:int(self.pos_bola.real) + janela]
            if min(parte.shape[:2]) > 2 * raio_max:
                circulos = [(c + complex(x0, y0), r, b) for c, r, b in achar_circulos(parte, raio_min, raio_max)]
        if not circulos:
            circulos = achar_circulos(img, raio_min, raio_max)
        # com pouco contraste a borda falha, mas a mancha inteira ainda e redonda
        # (um quadrado preenche so 0.64 do circulo em volta dele)
        circulos += [(o.centro_circulo, o.diametro / 2, 0.8) for o in objetos
                     if raio_min <= o.diametro / 2 <= raio_max and o.redondo >= 0.8 and o.proporcao <= 1.2
                     and all(abs(o.centro_circulo - c) > r for c, r, _ in circulos)]

        melhor, nota_melhor = None, -1e9
        for centro, raio, borda in circulos:
            p = (centro.real, centro.imag)
            if any(cv2.pointPolygonTest(o.contorno, p, True) > 1.15 * raio for o in robos):
                continue
            nota = borda - 0.5 * abs(1 - raio / esperado)
            x, y = int(np.clip(p[0], 0, lab.shape[1] - 1)), int(np.clip(p[1], 0, lab.shape[0] - 1))
            if mask[y, x]:
                nota += 0.15
            if self.bola is not None and distancia_cor(lab[y, x][None], self.bola['cor'])[0] < 35:
                nota += 0.2
            if rastreando:
                nota -= min(abs(centro - self.pos_bola) * cm_px / 60, 0.5)
            if nota > nota_melhor:
                melhor, nota_melhor = (centro, raio), nota

        # bola rapida vira um borrao alongado: segue a mancha perto da ultima posicao
        if melhor is None and rastreando:
            perto = [o for o in objetos
                     if raio_min <= o.diametro / 2 <= raio_max and o.redondo > 0.5
                     and abs(o.centro_circulo - self.pos_bola) * cm_px < 12]
            if perto:
                o = min(perto, key=lambda o: abs(o.centro_circulo - self.pos_bola))
                melhor = (o.centro_circulo, o.diametro / 2)
        return melhor

    def _parece_robo(self, o, cm_px):
        if o.retangular < 0.6 or o.proporcao > 1.7:
            return False
        if self.robo is None:
            return ROBO_CM[0] <= o.lado * cm_px <= ROBO_CM[1]
        return 0.7 <= o.lado / self.robo['lado'] <= 1.35

    def _escolher_robo(self, robos, cm_px):
        if not robos:
            return None
        if self.pos_robo is not None and self.perdido_robo <= 15:
            o = min(robos, key=lambda o: abs(o.centro_rect - self.pos_robo))
            # o robo nao anda mais que isso entre dois quadros
            return o if abs(o.centro_rect - self.pos_robo) * cm_px < 15 + 3 * self.perdido_robo else None
        if self.robo is not None:
            return min(robos, key=lambda o: float(distancia_cor(o.cor[None], self.robo['cor'])[0]))
        return max(robos, key=lambda o: o.area)

    def _orientacao(self, cinza, centro):
        """Angulo atual do robo comparando o topo com o da marcacao (None = desconhecido)."""
        if self.ref_polar is None or self.robo is None:
            return None
        c = correlacao_angular(assinatura(cinza, centro, self.robo['lado'] * 0.6), self.ref_polar)
        pico = c.max()
        if pico < 0.2:              # aparencia irreconhecivel (mao na frente, borrao)
            return self.angulo
        passo = 2 * np.pi / len(c)
        i = int(c.argmax())
        if self.angulo is not None:
            # topo simetrico gera varios picos parecidos: fica o mais perto do anterior
            picos = np.flatnonzero((c >= 0.92 * pico) & (c >= np.roll(c, 1)) & (c >= np.roll(c, -1)))
            anterior = rect(1, self.angulo)
            if len(picos):
                i = int(min(picos, key=lambda k: abs(rect(1, self.ref_angulo + k * passo) - anterior)))
        a, b, d = c[i - 1], c[i], c[(i + 1) % len(c)]
        curva = a - 2 * b + d
        fino = 0.5 * (a - d) / curva if curva < 0 else 0.0
        return phase(rect(1, self.ref_angulo + (i + fino) * passo))

    def detectar(self, img, conv, contraste):
        """conv = mm por pixel. Retorna (game, imagens) no mesmo formato de vision()."""
        cm_px = conv / 10.0
        mask, lab = self.segmentar(img, contraste)
        raio_min = self._faixa_bola(cm_px)[0]
        area_min = max(0.5 * np.pi * raio_min ** 2, 20)

        # Bola
        bola = self._achar_bola(img, mask, lab, cm_px)
        resto = mask.copy()
        if bola is not None:
            self.pos_bola, self.dim_bola = bola
            self.perdida_bola = 0
            # tira a bola da mascara para ela nao grudar no robo
            cv2.circle(resto, (int(self.pos_bola.real), int(self.pos_bola.imag)), int(self.dim_bola * 1.15) + 1, 0, -1)
        else:
            self.perdida_bola += 1

        # Robos
        objetos = encontrar(self._juntar(resto, cm_px), lab, area_min)
        robos = [o for o in objetos if self._parece_robo(o, cm_px)]
        nosso = self._escolher_robo(robos, cm_px)

        game = {'ball': {'ok': False, 'pos': 0, 'dimension': 0}, 'team_blue': {}, 'team_yellow': {}}
        if self.pos_bola is not None and self.perdida_bola <= QUADROS_SEGURA:
            game['ball'] = {'ok': True, 'pos': self.pos_bola * conv,
                            'dimension': complex(self.dim_bola, self.dim_bola) * conv}

        def dados(o, ident, angulo, time):
            return {
                'id': ident,
                'pos': o.centro_rect * conv,
                'orientation': 0 if angulo is None else angulo,
                'orientation_ok': angulo is not None,
                'dimension': o.dimensao * conv,
                'vector': 0 if angulo is None else rect(1, angulo),
                'colors': [time, time],
            }

        if nosso is not None:
            self.pos_robo = nosso.centro_rect
            self.perdido_robo = 0
            cinza = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            self.angulo = self._orientacao(cinza, self.pos_robo)
            game['team_yellow'][1] = dados(nosso, 1, self.angulo, 'yellow')
        else:
            self.perdido_robo += 1

        outros = [o for o in robos if o is not nosso]
        for i, o in enumerate(sorted(outros, key=lambda o: -o.area)[:5]):
            game['team_blue'][60 + i] = dados(o, 60 + i, None, 'darkblue')

        return game, self._desenhar(img, mask, objetos, bola, nosso, outros, cm_px)

    def _desenhar(self, img, mask, objetos, bola, nosso, outros, cm_px):
        # as telas da interface esperam imagens em HSV
        tela = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        cores = cv2.cvtColor(cv2.bitwise_and(img, img, mask=mask), cv2.COLOR_BGR2HSV)

        def texto(o, txt, hue):
            p = (int(o.centro_rect.real - o.raio), int(o.centro_rect.imag - o.raio - 4))
            cv2.putText(tela, txt, p, cv2.FONT_HERSHEY_SIMPLEX, 0.55, (hue, 255, 255), 2, cv2.LINE_AA)

        # objetos rejeitados, com o tamanho em cm (ajuda a calibrar o H)
        usados = [o.centro_rect for o in [nosso] + outros if o is not None]
        if bola is not None:
            usados.append(bola[0])
        for o in objetos:
            if all(abs(o.centro_rect - u) > o.raio * 0.5 for u in usados):
                cv2.drawContours(tela, [o.contorno], -1, (0, 0, 160), 1)
                texto(o, f'{o.lado * cm_px:.1f}', 0)
        if bola is not None:
            centro, raio = bola
            c = (int(centro.real), int(centro.imag))
            cv2.circle(tela, c, int(raio) + 2, (60, 255, 255), 2)
            cv2.putText(tela, f'BOLA {2 * raio * cm_px:.1f}', (int(centro.real - raio), int(centro.imag - raio - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (60, 255, 255), 2, cv2.LINE_AA)
        for o, nome, hue in [(nosso, 'ROBO', 30)] + [(o, 'OBST', 150) for o in outros]:
            if o is None:
                continue
            box = np.int32(cv2.boxPoints(cv2.minAreaRect(o.contorno)))
            cv2.drawContours(tela, [box], 0, (hue, 255, 255), 2)
            texto(o, f'{nome} {o.lado * cm_px:.1f}', hue)
        if nosso is not None:
            c = nosso.centro_rect
            ini = (int(c.real), int(c.imag))
            if self.angulo is not None:
                p = c + rect(nosso.raio * 1.3, self.angulo)
                cv2.arrowedLine(tela, ini, (int(p.real), int(p.imag)), (0, 255, 255), 3, tipLength=0.3)
            else:
                texto(nosso, '             sem frente', 0)
        return {'vision': tela, 'colors': cores}
