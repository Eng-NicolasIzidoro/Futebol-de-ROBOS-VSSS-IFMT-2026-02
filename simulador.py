"""Simulador do robo VSSS com a mesma logica do firmware robo_esp32s3_supermini.

    py -3.12 simulador.py

W/S frente e re | A/D gira | Q/E gira o robo "com a mao" | Espaco para tudo
Clique no campo para mover a bola.

Modo camera: mostra a webcam com o robo e a bola reconhecidos (detector_livre.py)
e o comando que levaria o robo ate a bola. Esse comando so e enviado pelo piloto.

Piloto automatico (piloto.py), com camera ligada e "Enviar tambem" marcado:
  1. Testar movimento  2. IR ATE A BOLA  3. EMPURRAR A BOLA  4. FAZER GOL | Espaco ou PARAR interrompem.

A velocidade maxima, a zona morta e a largura entre as rodas sao APROXIMACOES:
o simulador serve para testar a logica de controle, nao para acertar ganhos finos.
"""
import math
import os
import threading
import time
import tkinter as tk
from tkinter import ttk

from piloto import Piloto, trave, LINHA_GOL, PARADA, comando_direto
from visao_extra import ESCURO, robo_escuro, tira_da_sombra, frente_pelo_interruptor, segura_frente

CAMPO_X, CAMPO_Y = 1.50, 1.30   # m
LADO = 0.075                    # lado do robo (m)
BITOLA = 0.065                  # distancia entre as rodas (m)
V_MAX = 0.8                     # velocidade da roda com PWM 1023 (m/s)
PWM_MIN = 220                   # abaixo disso o motor nao gira
TAU = 0.08                      # atraso do motor (s)
PASSO = 0.002                   # passo da simulacao (s)
PWM_FRENTE, PWM_GIRO, W_GIRO = 580, 350, 4.0
W_MAO = 1.5                     # giro com a mao (rad/s)
ESCALA = 560                    # pixels por metro


def limita(x, lo, hi):
    return max(lo, min(hi, x))


def normaliza(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


class PID:
    """Igual ao control_pid_t do firmware."""

    def __init__(self):
        self.kp, self.ki, self.kd, self.i_max = 100.0, 1500.0, 0.8, 1.0
        self.zera()

    def zera(self):
        self.i = 0.0
        self.ultimo = 0.0

    def calcula(self, erro, dt):
        d = (erro - self.ultimo) / dt
        self.i = limita(self.i + erro * dt, -self.i_max, self.i_max)
        self.ultimo = erro
        return self.kp * erro + self.ki * self.i + self.kd * d


def mistura(lin, dif):
    """Mesma divisao entre as rodas que o pid_w() do firmware faz."""
    if abs(lin) < 200:
        vl, vr = lin + dif * 0.5, lin - dif * 0.5
    elif (lin > 0) == (dif < 0):
        vl, vr = lin + dif, lin
    else:
        vl, vr = lin, lin - dif
    return int(limita(vl, -1023, 1023)), int(limita(vr, -1023, 1023))


def velocidade_roda(pwm):
    if abs(pwm) <= PWM_MIN:
        return 0.0
    return math.copysign((abs(pwm) - PWM_MIN) / (1023 - PWM_MIN) * V_MAX, pwm)


class Robo:
    """Angulos como na imagem da camera: x para a direita, y para baixo, positivo = horario."""

    def __init__(self):
        self.pid = PID()
        self.reinicia()

    def reinicia(self):
        self.x, self.y, self.th = 0.35, CAMPO_Y / 2, 0.0
        self.vl = self.vr = 0.0      # velocidade real das rodas (m/s)
        self.pwm_l = self.pwm_r = 0
        self.w = 0.0                 # giro real do corpo (rad/s)
        self.pid.zera()

    def passo(self, dt, lin, w_alvo, usa_gyro, gyro_invertido=False, mao=0.0, bancada=False, giro_direto=0):
        """lin: PWM linear | w_alvo: rad/s (com giroscopio) | giro_direto: PWM (sem giroscopio)."""
        parado = lin == 0 and w_alvo == 0 and giro_direto == 0
        if parado:
            self.pwm_l = self.pwm_r = 0
            self.pid.zera()
        elif usa_gyro:
            w_medido = -self.w if gyro_invertido else self.w
            dif = int(self.pid.calcula(w_alvo - w_medido, dt))
            self.pwm_l, self.pwm_r = mistura(int(lin), dif)
        else:
            self.pid.zera()
            self.pwm_l = int(limita(lin + giro_direto, -1023, 1023))
            self.pwm_r = int(limita(lin - giro_direto, -1023, 1023))

        a = min(1.0, dt / TAU)
        self.vl += (velocidade_roda(self.pwm_l) - self.vl) * a
        self.vr += (velocidade_roda(self.pwm_r) - self.vr) * a

        if bancada:                  # rodas levantadas: so a mao move o robo
            self.w = mao
        else:
            self.w = (self.vl - self.vr) / BITOLA + mao
            v = (self.vl + self.vr) / 2
            self.x = limita(self.x + v * math.cos(self.th) * dt, LADO / 2, CAMPO_X - LADO / 2)
            self.y = limita(self.y + v * math.sin(self.th) * dt, LADO / 2, CAMPO_Y - LADO / 2)
        self.th = normaliza(self.th + self.w * dt)


def vai_ate(robo, bx, by):
    """Perseguicao simples como o modo CENTRO do main.py. Devolve (lin, w_alvo)."""
    dx, dy = bx - robo.x, by - robo.y
    dist_mm = 1000 * math.hypot(dx, dy)
    if dist_mm < 60:
        return 0, 0.0
    erro = normaliza(math.atan2(dy, dx) - robo.th)
    lin = limita(300 + 1.8 * dist_mm, 0, 800)
    if abs(erro) > math.pi / 4:
        lin = 0
    return lin, limita(3.5 * erro, -8.0, 8.0)


class CameraVisao:
    """Le a webcam e roda o detector em uma thread separada."""

    def __init__(self, indice=0):
        import cv2
        import detector_livre
        # Ignora mais as sombras (valores so do simulador; o main.py nao muda)
        detector_livre.PESO_L, detector_livre.PESO_CLARO = 0.15, 0.4
        DetectorLivre = detector_livre.DetectorLivre
        self.cv2 = cv2
        pasta = os.path.dirname(os.path.abspath(__file__))
        self.det = DetectorLivre(os.path.join(pasta, "calibracao_simulador.npz"))
        self.cap = cv2.VideoCapture(indice, cv2.CAP_DSHOW)
        if not self.cap.isOpened():
            raise RuntimeError("a camera nao abriu")
        self.altura_cm, self.contraste = 90.0, 22.0
        self.gol = "cima"            # lado do gol desenhado na imagem
        self.linha = LINHA_GOL       # distancia da linha do gol ate a borda (m)
        self.saida = None            # (imagem RGB, game, mm por px, quadro original)
        self.hora = 0.0              # quando o quadro de self.saida foi capturado
        self.referencia = None       # ultima (posicao, frente) vista pelo interruptor
        self.erro = ""
        self.trava = threading.Lock()
        self.rodando = True
        self.thread = threading.Thread(target=self.le, daemon=True)
        self.thread.start()

    def le(self):
        while self.rodando:
            ok, quadro = self.cap.read()
            hora = time.perf_counter()
            if not ok:
                self.erro = "sem imagem da camera"
                time.sleep(0.1)
                continue
            try:
                conv = 10.0 * self.altura_cm / quadro.shape[0]
                with self.trava:
                    game, telas = self.det.detectar(quadro, conv, self.contraste)
                rgb = self.cv2.cvtColor(telas["vision"], self.cv2.COLOR_HSV2RGB)
                tira_da_sombra(self.cv2, quadro, game, conv)
                robo_escuro(self.cv2, quadro, game, conv)
                frente_pelo_interruptor(self.cv2, quadro, game, conv)
                self.referencia = segura_frente(game, self.referencia)
                if game["ball"]["ok"]:            # cruz azul: bola usada pelo piloto
                    b = game["ball"]["pos"] / conv
                    self.cv2.drawMarker(rgb, (int(b.real), int(b.imag)), (0, 120, 255), 0, 24, 2)
                r = game["team_yellow"].get(1)
                if r and r["orientation_ok"]:      # seta azul: frente usada pelo piloto
                    a = r["pos"] / conv
                    b = a + r["vector"] * 70
                    self.cv2.arrowedLine(rgb, (int(a.real), int(a.imag)), (int(b.real), int(b.imag)),
                                         (0, 120, 255), 2, tipLength=0.3)
                campo = (quadro.shape[1] * conv / 1000, quadro.shape[0] * conv / 1000)
                postes = [(int(x * 1000 / conv), int(y * 1000 / conv)) for x, y in trave(self.gol, campo, self.linha)[:2]]
                self.cv2.line(rgb, postes[0], postes[1], (255, 210, 0), 4)      # amarelo: o gol
                self.saida = (rgb, game, conv, quadro)
                self.hora = hora
                self.erro = ""
            except Exception as erro:
                self.erro = f"detector: {erro}"
                time.sleep(0.1)

    def para(self):
        self.rodando = False
        self.thread.join(timeout=2)
        self.cap.release()


class Janela:
    def __init__(self, root):
        self.root = root
        root.title("Simulador VSSS")
        root.resizable(False, False)
        self.robo = Robo()
        self.bola = [1.10, CAMPO_Y / 2]
        self.teclas = set()
        self.serial = None
        self.ultimo_envio = 0.0
        self.paradas = 0
        self.ultimo = time.perf_counter()
        self.camera = None
        self.marcando = 0            # 1: clicar no robo | 2: clicar na frente
        self.zoom = 1.0
        self.piloto = Piloto()
        self.piloto_andando = False  # ultimo comando do piloto movia o robo
        self.cmd_piloto = (0, 0)
        self.velocidade = tk.StringVar(value=str(self.piloto.vel))
        self.gol = tk.StringVar(value=self.piloto.gol)
        self.linha_gol = LINHA_GOL
        self.enviado = (0, 0)

        self.usa_camera = tk.BooleanVar(value=False)
        self.altura = tk.StringVar(value="90")
        self.contraste = tk.StringVar(value="22")
        self.usa_gyro = tk.BooleanVar(value=True)
        self.invertido = tk.BooleanVar(value=False)
        self.bancada = tk.BooleanVar(value=False)
        self.auto = tk.BooleanVar(value=False)
        self.real = tk.BooleanVar(value=False)
        self.porta = tk.StringVar()

        self.canvas = tk.Canvas(root, width=int(CAMPO_X * ESCALA), height=int(CAMPO_Y * ESCALA),
                                bg="#111111", highlightthickness=0)
        self.canvas.grid(row=0, column=0)
        self.canvas.bind("<Button-1>", self.move_bola)

        p = ttk.Frame(root, padding=10)
        p.grid(row=0, column=1, sticky="n")
        ttk.Label(p, text="W/S: frente e ré\nA/D: gira\nQ/E: girar com a mão\nEspaço: parar\nClique: mover a bola",
                  justify="left").pack(anchor="w", pady=(0, 4))
        for texto, var in [("Usar giroscópio (PID)", self.usa_gyro),
                           ("Giroscópio invertido (defeito antigo)", self.invertido),
                           ("Rodas levantadas (bancada)", self.bancada),
                           ("Ir até a bola (só na simulação)", self.auto)]:
            ttk.Checkbutton(p, text=texto, variable=var, takefocus=False).pack(anchor="w")
        ttk.Button(p, text="Reiniciar", command=self.reinicia, takefocus=False).pack(fill="x", pady=4)

        self.rodas = tk.Canvas(p, width=250, height=150, bg="#222222", highlightthickness=0)
        self.rodas.pack()
        self.info = ttk.Label(p, font=("Consolas", 10), justify="left")
        self.info.pack(anchor="w", pady=6)

        cam = ttk.LabelFrame(p, text="Câmera", padding=6)
        cam.pack(fill="x")
        ttk.Checkbutton(cam, text="Ver robô e bola", variable=self.usa_camera, command=self.liga_camera,
                        takefocus=False).grid(row=0, column=0, columnspan=2, sticky="w")
        for linha, (texto, var, lo, hi) in enumerate([("Altura vista (cm)", self.altura, 20, 250),
                                                      ("Contraste", self.contraste, 5, 90)], start=1):
            ttk.Label(cam, text=texto).grid(row=linha, column=0, sticky="w")
            ttk.Spinbox(cam, from_=lo, to=hi, textvariable=var, width=6).grid(row=linha, column=1, sticky="e")
        ttk.Button(cam, text="Marcar robô", command=self.pede_marca, takefocus=False).grid(row=3, column=0, sticky="we")
        ttk.Button(cam, text="Limpar", command=self.limpa_marca, takefocus=False).grid(row=3, column=1, sticky="we")
        self.aviso_cam = ttk.Label(cam, text="", wraplength=240)
        self.aviso_cam.grid(row=4, column=0, columnspan=2, sticky="w")

        real = ttk.LabelFrame(p, text="Robô de verdade", padding=6)
        real.pack(fill="x", pady=(10, 0))
        self.lista = ttk.Combobox(real, textvariable=self.porta, width=10, state="readonly",
                                  postcommand=self.atualiza_portas, takefocus=False)
        self.lista.pack(side="left")
        self.lista.bind("<<ComboboxSelected>>", lambda e: self.root.focus_set())
        ttk.Checkbutton(real, text="Enviar também", variable=self.real, command=self.liga_real,
                        takefocus=False).pack(side="left", padx=6)
        self.aviso = ttk.Label(p, text="Desligado", wraplength=250)
        self.aviso.pack(anchor="w", pady=4)

        barra = ttk.Frame(root, padding=8)
        barra.grid(row=1, column=0, columnspan=2, sticky="we")
        for texto, modo in (("1. Testar movimento", "testar"), ("2. IR ATÉ A BOLA", "ir"),
                            ("3. EMPURRAR A BOLA", "empurrar"), ("4. FAZER GOL", "gol")):
            ttk.Button(barra, text=texto, command=lambda m=modo: self.inicia_piloto(m),
                       takefocus=False).pack(side="left", padx=(0, 6))
        lados = ttk.Combobox(barra, textvariable=self.gol, values=("cima", "baixo", "esquerda", "direita"),
                             width=9, state="readonly", takefocus=False)
        lados.pack(side="left", padx=(0, 8))
        lados.bind("<<ComboboxSelected>>", lambda e: self.root.focus_set())
        ttk.Button(barra, text="PARAR (espaço)", command=lambda: self.para_piloto("parado por você"),
                   takefocus=False).pack(side="left")
        ttk.Label(barra, text="Força máxima").pack(side="left", padx=(14, 4))
        ttk.Spinbox(barra, from_=400, to=750, increment=20, textvariable=self.velocidade, width=5).pack(side="left")
        self.aviso_piloto = ttk.Label(barra, text="", font=("Segoe UI", 11, "bold"))
        self.aviso_piloto.pack(side="left", padx=14)

        root.bind("<KeyPress>", self.aperta)
        root.bind("<KeyRelease>", lambda e: self.teclas.discard(e.keysym.lower()))
        root.bind("<FocusOut>", self.perde_foco)
        root.protocol("WM_DELETE_WINDOW", self.fecha)
        self.atualiza_portas()
        self.tick()

    # ---------------- entrada ----------------
    def aperta(self, e):
        k = e.keysym.lower()
        if k in {"space", "escape", "w", "a", "s", "d", "up", "down", "left", "right"}:
            self.para_piloto("parado por você")
        if k == "space":
            self.teclas.clear()
            self.auto.set(False)
            self.paradas = 3
        else:
            self.teclas.add(k)

    def perde_foco(self, _):
        self.teclas.clear()
        self.root.after(80, self.confere_foco)

    def confere_foco(self):
        try:
            fora = self.root.focus_displayof() is None
        except KeyError:             # lista aberta de um combobox
            fora = False
        if fora:
            self.para_piloto("parado: a janela perdeu o foco")

    def move_bola(self, e):
        self.root.focus_set()
        if self.camera:
            self.clica_camera(complex(e.x, e.y) / self.zoom)
            return
        self.bola = [e.x / ESCALA, e.y / ESCALA]

    def reinicia(self):
        self.robo.reinicia()
        self.teclas.clear()
        self.auto.set(False)
        self.root.focus_set()

    # ---------------- camera ----------------
    def liga_camera(self):
        self.root.focus_set()
        if not self.usa_camera.get():
            self.desliga_camera("")
            return
        try:
            self.camera = CameraVisao()
            self.aviso_cam["text"] = "Abrindo a câmera..."
        except Exception as erro:
            self.desliga_camera(f"Falha: {erro}")

    def desliga_camera(self, texto):
        self.para_piloto("parado: câmera desligada")
        if self.camera:
            self.camera.para()
        self.camera = None
        self.marcando = 0
        self.usa_camera.set(False)
        self.aviso_cam["text"] = texto
        self.robo.reinicia()

    def pede_marca(self):
        self.root.focus_set()
        if self.camera:
            self.para_piloto("parado: marcando o robô")
            self.piloto.testado = False
            self.marcando = 1

    def limpa_marca(self):
        self.root.focus_set()
        self.para_piloto("parado: marcação apagada")
        self.piloto.testado = False
        self.marcando = 0
        if self.camera:
            with self.camera.trava:
                self.camera.det.limpar()

    def clica_camera(self, ponto):
        if not self.marcando or not self.camera.saida:
            return
        _, _, conv, quadro = self.camera.saida
        with self.camera.trava:
            if self.marcando == 1:
                if self.camera.det.marcar_robo(quadro, ponto, self.camera.contraste, conv / 10):
                    self.marcando = 2
            elif self.camera.det.marcar_frente(quadro, ponto):
                self.marcando = 0

    @staticmethod
    def numero(var, padrao, lo, hi):
        try:
            return limita(float(var.get()), lo, hi)
        except ValueError:
            return padrao

    def tick_camera(self):
        from PIL import Image, ImageTk
        cam = self.camera
        cam.altura_cm = self.numero(self.altura, 90, 20, 250)
        cam.contraste = self.numero(self.contraste, 22, 5, 90)
        cam.gol, cam.linha = self.gol.get(), self.linha_gol
        if not cam.saida:
            self.aviso_cam["text"] = cam.erro or "Abrindo a câmera..."
            return
        rgb, game, conv, _ = cam.saida
        c = self.canvas
        self.zoom = min(int(c["width"]) / rgb.shape[1], int(c["height"]) / rgb.shape[0])
        tamanho = (int(rgb.shape[1] * self.zoom), int(rgb.shape[0] * self.zoom))
        self.foto = ImageTk.PhotoImage(Image.fromarray(rgb).resize(tamanho))
        c.delete("all")
        c.create_image(0, 0, image=self.foto, anchor="nw")

        bola = game["ball"] if game["ball"]["ok"] else None
        robo = next(iter(game["team_yellow"].values()), None)
        self.aviso_cam["text"] = cam.erro or {1: "Clique no MEIO do robô.", 2: "Agora clique na FRENTE dele."}.get(
            self.marcando, "")

        linhas = [f"bola : {'vista' if bola else 'NÃO vista'}", f"robô : {'visto' if robo else 'NÃO visto'}"]
        pwm = (0, 0)
        if robo and not robo["orientation_ok"]:
            linhas.append("marque o robô e a frente")
        if robo and bola:
            virtual = Robo()
            virtual.x, virtual.y = robo["pos"].real / 1000, robo["pos"].imag / 1000
            bx, by = bola["pos"].real / 1000, bola["pos"].imag / 1000
            linhas.append(f"distância: {100 * math.hypot(bx - virtual.x, by - virtual.y):.0f} cm")
            if robo["orientation_ok"]:
                virtual.th = robo["orientation"]
                lin, w = vai_ate(virtual, bx, by)
                pwm = mistura(int(lin), int(100 * w)) if (lin or w) else (0, 0)
                erro = normaliza(math.atan2(by - virtual.y, bx - virtual.x) - virtual.th)
                linhas.append(f"virar    : {math.degrees(erro):+.0f}° (+ = horário)")
                if not self.piloto.ativo:
                    linhas.append("barras: calculado, não enviado")
        if self.piloto.ativo:        # barras: o que o piloto esta pedindo agora
            pwm = self.cmd_piloto
            linhas.append(f"piloto   : motores {pwm[0]} {pwm[1]}")
        self.desenha_rodas(*pwm)
        self.info["text"] = "\n".join(linhas)

    # ---------------- robo real ----------------
    def atualiza_portas(self):
        try:
            from serial.tools import list_ports
        except ImportError:
            return
        portas = list(list_ports.comports())
        self.lista["values"] = [p.device for p in portas]
        usb = [p.device for p in portas if "USB" in p.description.upper()]
        if not self.porta.get() and usb:
            self.porta.set(usb[0])

    def liga_real(self):
        self.root.focus_set()
        if not self.real.get():
            self.desliga_real("Desligado")
            return
        try:
            import serial
            self.serial = serial.Serial(self.porta.get(), 115200, timeout=0, write_timeout=0.2)
            self.paradas = 3
            self.aviso["text"] = "Enviando para " + self.porta.get() + ". Levante as rodas no 1º teste!"
        except Exception as erro:
            self.desliga_real(f"Falha ao abrir a porta: {erro}")

    def desliga_real(self, texto):
        self.para_piloto("parado: envio desligado")
        if self.serial:
            try:
                self.serial.write((PARADA + "\n").encode())
                self.serial.close()
            except Exception:
                pass
        self.serial = None
        self.real.set(False)
        self.aviso["text"] = texto

    def envia(self, lin, w, giro, ativo):
        if not self.serial or time.perf_counter() - self.ultimo_envio < 0.1:
            return
        if ativo:
            cmd = comando_direto(lin + giro, lin - giro)
            self.paradas = 3
        elif self.paradas > 0:
            cmd = PARADA
            self.paradas -= 1
        else:
            return
        try:
            self.serial.write((f"@{os.environ.get('ROBO', '1')} {cmd}\n").encode())   # ROBO=1 ou 2
            self.serial.reset_input_buffer()
            self.ultimo_envio = time.perf_counter()
        except Exception as erro:
            self.desliga_real(f"Porta caiu: {erro}")

    # ---------------- piloto automatico ----------------
    def visao(self, agora):
        """(robo, bola) em metros pela camera; None quando nao visto ou quadro velho."""
        cam = self.camera
        if not cam or not cam.saida or agora - cam.hora > 0.4:
            return None, None
        game = cam.saida[1]
        r = next(iter(game["team_yellow"].values()), None)
        robo = (r["pos"].real / 1000, r["pos"].imag / 1000, r["orientation"]) \
            if r and r["orientation_ok"] else None
        b = game["ball"]
        return robo, ((b["pos"].real / 1000, b["pos"].imag / 1000) if b["ok"] else None)

    def inicia_piloto(self, modo):
        self.root.focus_set()
        self.para_piloto("reiniciando")
        agora = time.perf_counter()
        robo, bola = self.visao(agora)
        if not self.camera:
            falta = "ligue a câmera (Ver robô e bola)"
        elif not self.serial:
            falta = "marque 'Enviar também' com a porta do transmissor"
        elif robo is None:
            falta = "marque o robô e a frente dele"
        elif modo != "testar" and bola is None:
            falta = "não estou vendo a bola"
        else:
            self.teclas.clear()
            self.piloto.vel = int(self.numero(self.velocidade, 600, 400, 750))
            self.piloto_andando = False
            self.ultimo_envio = 0.0
            _, _, conv, quadro = self.camera.saida
            self.piloto.gol, self.piloto.linha = self.gol.get(), self.linha_gol
            self.piloto.campo = (quadro.shape[1] * conv / 1000, quadro.shape[0] * conv / 1000)
            self.piloto.inicia(modo, agora)
            return
        self.piloto.status = falta

    def para_piloto(self, motivo):
        if self.piloto.ativo:
            self.piloto.para(motivo)
            self.manda_parada()

    def manda_parada(self):
        self.piloto_andando = False
        self.paradas = 3             # envia() repete a parada
        if self.serial:
            try:
                for i in range(3):       # o radio nao confirma: repete para nao perder a parada
                    self.serial.write((PARADA + "\n").encode())
                    if i < 2:
                        time.sleep(0.015)
            except Exception as erro:
                self.desliga_real(f"Porta caiu: {erro}")

    def pilota(self, agora):
        vl, vr = self.piloto.passo(agora, *self.visao(agora))
        self.cmd_piloto = (vl, vr)
        if not self.piloto.ativo or (vl, vr) == (0, 0):
            if self.piloto_andando or not self.piloto.ativo:
                self.manda_parada()  # fim do pulso: para na hora
            return
        novo = not self.piloto_andando or (vl, vr) != self.enviado
        if not self.serial or (not novo and agora - self.ultimo_envio < 0.1):
            return
        try:
            self.serial.write((comando_direto(vl, vr) + "\n").encode())
            self.serial.reset_input_buffer()
            self.ultimo_envio, self.enviado = agora, (vl, vr)
            self.piloto_andando = True
        except Exception as erro:
            self.desliga_real(f"Porta caiu: {erro}")

    def fecha(self):
        self.desliga_real("Desligado")
        if self.camera:
            self.camera.para()
        self.root.destroy()

    # ---------------- laco ----------------
    def comandos(self):
        t = self.teclas
        frente = bool(t & {"w", "up"}) - bool(t & {"s", "down"})
        lado = bool(t & {"d", "right"}) - bool(t & {"a", "left"})
        if frente or lado:
            return frente * PWM_FRENTE, lado * W_GIRO, lado * PWM_GIRO, True
        return 0, 0.0, 0, False

    def tick(self):
        agora = time.perf_counter()
        resto = min(agora - self.ultimo, 0.1)
        self.ultimo = agora
        lin, w, giro, manual = self.comandos()
        mao = W_MAO * (("e" in self.teclas) - ("q" in self.teclas))
        auto = self.auto.get() and not manual

        self.aviso_piloto["text"] = self.piloto.status
        if self.camera:
            if self.piloto.ativo:
                self.pilota(agora)
            else:
                self.envia(lin, w, giro, manual)
            self.tick_camera()
            self.root.after(30, self.tick)
            return

        while resto >= PASSO:
            resto -= PASSO
            if auto:
                lin, w = vai_ate(self.robo, *self.bola)
                giro = 0
            self.robo.passo(PASSO, lin, w, self.usa_gyro.get() or auto, self.invertido.get(),
                            mao, self.bancada.get(), giro)
        self.ultimo -= resto
        # a posicao da bola e virtual: o modo automatico nunca vai para o robo real
        self.envia(lin, w, giro, manual)
        self.desenha(w)
        self.root.after(15, self.tick)

    # ---------------- desenho ----------------
    def desenha(self, w_alvo):
        c, r, s = self.canvas, self.robo, ESCALA
        c.delete("all")
        cx, cy = CAMPO_X * s / 2, CAMPO_Y * s / 2
        c.create_line(cx, 0, cx, CAMPO_Y * s, fill="#555555", width=2)
        c.create_oval(cx - 0.2 * s, cy - 0.2 * s, cx + 0.2 * s, cy + 0.2 * s, outline="#555555", width=2)
        for x0 in (0, CAMPO_X - 0.15):
            c.create_rectangle(x0 * s, (CAMPO_Y / 2 - 0.35) * s, (x0 + 0.15) * s, (CAMPO_Y / 2 + 0.35) * s,
                               outline="#555555", width=2)
        bx, by, br = self.bola[0] * s, self.bola[1] * s, 0.021 * s
        c.create_oval(bx - br, by - br, bx + br, by + br, fill="#ff8c00", outline="")

        def ponto(frente, direita):
            co, se = math.cos(r.th), math.sin(r.th)
            return ((r.x + frente * co - direita * se) * s, (r.y + frente * se + direita * co) * s)

        m = LADO / 2
        c.create_polygon(*ponto(m, -m), *ponto(m, m), *ponto(-m, m), *ponto(-m, -m), fill="#2d6cdf")
        for lado, cor in ((-m, "#00e676"), (m, "#ff5252")):   # esquerda verde, direita vermelha
            c.create_line(*ponto(-0.022, lado), *ponto(0.022, lado), fill=cor, width=7)
        c.create_line(*ponto(0, 0), *ponto(m + 0.02, 0), fill="white", width=3, arrow="last")

        self.desenha_rodas(r.pwm_l, r.pwm_r)
        self.info["text"] = (f"giro pedido : {w_alvo:+.1f} rad/s\n"
                             f"giro real   : {r.w:+.1f} rad/s\n"
                             f"direção     : {math.degrees(r.th):+.0f}° (+ = horário)")

    def desenha_rodas(self, pwm_l, pwm_r):
        g = self.rodas
        g.delete("all")
        for i, (nome, pwm, cor) in enumerate((("ESQUERDA (A)", pwm_l, "#00e676"),
                                              ("DIREITA (B)", pwm_r, "#ff5252"))):
            x = 65 + i * 120
            alto = 60 * pwm / 1023
            g.create_line(x - 35, 85, x + 35, 85, fill="#777777")
            g.create_rectangle(x - 20, 85, x + 20, 85 - alto, fill=cor, outline="")
            g.create_text(x, 12, text=nome, fill=cor)
            g.create_text(x, 140, text=str(pwm), fill="white", font=("Consolas", 12))


if __name__ == "__main__":
    root = tk.Tk()
    Janela(root)
    root.mainloop()
