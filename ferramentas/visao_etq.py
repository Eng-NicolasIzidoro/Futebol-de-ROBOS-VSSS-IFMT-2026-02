"""Camera + visao ORIGINAL por etiquetas (vision_thread.vision) usando interface_config.json do programa.
pose() -> (robo=(x,y,angulo) em m / rad, bola=(x,y) em m)."""
import sys, os, json, math, cv2
import numpy as np
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
import vision_thread as vt

class VisaoEtq:
    def __init__(self):
        self.cfg = json.load(open(os.path.join(RAIZ, "interface_config.json")))
        nomes = ["orange", "yellow", "green", "blue", "darkblue", "pink", "red"]
        mn = {n: self.cfg[n] for n in nomes}
        self.cores = {"MIN": mn, "MAX": {}, "MEAN": {}}
        for i, n in enumerate(nomes):
            mx = mn[nomes[i + 1]] if i + 1 < len(nomes) else mn["orange"]
            self.cores["MAX"][n] = mx
            self.cores["MEAN"][n] = (mn[n] + mx) // 2 if mn[n] < mx else ((180 + mn[n] + mx) // 2) % 180
        self.IN = dict(self.cfg); self.IN["S max bola"] = self.cfg["S min"]
        self.cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        for _ in range(10): self.cap.read()
        self.img = None; self.conv = None
    def quadro(self):
        ok, raw = self.cap.read()
        if not ok: return None
        h, w, _ = raw.shape; c = self.cfg
        a = int((h - 1) * c["Y0"] / 100); b = int((h - 1) * c["Y fim"] / 100); k = (b - a) / h
        return raw[a:b, int((0.5 - k / 2) * w): int((0.5 + k / 2) * w)].copy()
    def pose(self):
        img = self.quadro()
        if img is None: return None, None
        conv = 10 * self.cfg["H"] / img.shape[0]
        self.img, self.conv = img.copy(), conv
        vs, _ = vt.vision(img.copy(), self.cores, self.IN, conv)
        r = next(iter(vs["team_yellow"].values()), None)
        robo = None
        if r:
            ang = self._rumo(img, r["pos"].real / conv, r["pos"].imag / conv, conv)
            self.rumo_etiqueta = ang is not None
            robo = (r["pos"].real / 1000, r["pos"].imag / 1000, ang if ang is not None else r["orientation"])
        b = vs["ball"]; bola = (b["pos"].real / 1000, b["pos"].imag / 1000) if b["ok"] else None
        return robo, bola
    def _rumo(self, img, cx, cy, conv):
        """Rumo = do centro do quadrado de TRAS (vermelho) para o centro do quadrado da FRENTE (verde-agua)."""
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV); c = self.cfg
        raio = int(120 / conv)                       # 12 cm em volta do robo
        x0, x1 = max(0, int(cx) - raio), min(img.shape[1], int(cx) + raio)
        y0, y1 = max(0, int(cy) - raio), min(img.shape[0], int(cy) + raio)
        h = hsv[y0:y1, x0:x1]
        base = (h[:, :, 1] >= c["S min"]) & (h[:, :, 2] >= c["V min"])
        frente = base & (h[:, :, 0] >= c["yellow"]) & (h[:, :, 0] < c["green"])
        tras = base & ((h[:, :, 0] >= c["red"]) | (h[:, :, 0] < c["orange"]))
        if frente.sum() < 30 or tras.sum() < 30: return None
        def centro(m): ys, xs = np.nonzero(m); return xs.mean(), ys.mean()
        (fx, fy), (tx, ty) = centro(frente), centro(tras)
        return math.atan2(fy - ty, fx - tx)
    def campo(self):
        return self.img.shape[1] * self.conv / 1000, self.img.shape[0] * self.conv / 1000
    def fecha(self): self.cap.release()
