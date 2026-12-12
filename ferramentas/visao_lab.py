"""Camera (webcam 0) + detector real: pose do robo (x, y em m; angulo em rad) e da bola."""
import sys, math, time, cv2
sys.path.insert(0, r"C:\Users\guaxi\OneDrive\Área de Trabalho\projeto robotica\projeto_vsss_s3")
from detector_livre import DetectorLivre
from visao_extra import Refinador

class Visao:
    def __init__(self, y0=15, h_cm=51, contraste=70):
        self.cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        self.det = DetectorLivre(r"C:\Users\guaxi\OneDrive\Área de Trabalho\projeto robotica\projeto_vsss_s3\calibracao_visao.npz")
        self.ref = Refinador(); self.y0, self.h_cm, self.contraste = y0, h_cm, contraste
        for _ in range(10): self.cap.read()
    def quadro(self):
        ok, raw = self.cap.read()
        if not ok: return None
        h, w, _ = raw.shape
        a = int((h - 1) * self.y0 / 100); b = h - 1; k = (b - a) / h
        return raw[a:b, int((0.5 - k / 2) * w): int((0.5 + k / 2) * w)].copy()
    def pose(self):
        img = self.quadro()
        if img is None: return None, None
        conv = 10 * self.h_cm / img.shape[0]
        self.img, self.conv = img.copy(), conv
        vs, _ = self.det.detectar(img.copy(), conv, self.contraste)
        self.ref.aplica(cv2, img, vs, conv)
        r = vs["team_yellow"].get(1); robo = None
        if r and r.get("orientation_ok", True):
            robo = (r["pos"].real / 1000, r["pos"].imag / 1000, r["orientation"], r.get("angulo_bruto", r["orientation"]))
        b = vs["ball"]; bola = (b["pos"].real / 1000, b["pos"].imag / 1000) if b["ok"] else None
        return robo, bola
    def pose_media(self, n=8):
        xs = []
        for _ in range(n * 3):
            r, _ = self.pose()
            if r: xs.append(r)
            if len(xs) >= n: break
        if not xs: return None
        x = sum(p[0] for p in xs) / len(xs); y = sum(p[1] for p in xs) / len(xs)
        s = sum(math.sin(p[2]) for p in xs); c = sum(math.cos(p[2]) for p in xs)
        return x, y, math.atan2(s, c)
    def fecha(self): self.cap.release()
