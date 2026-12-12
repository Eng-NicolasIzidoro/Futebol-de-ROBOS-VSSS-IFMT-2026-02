"""
Painel de Controle Preciso de RPM & Giroscopio - Robo VSSS (Motores N20 2 fios + ESP-NOW)
Recursos:
- Controle em RPM calibravel (RPM nominal do motor + Zona Morta/PWM minimo de partida)
- Controle individual preciso do Motor Esquerdo (A) e Motor Direito (B) com ajuste fino (-50/-10/+10/+50 RPM)
- Ajuste de Trim (%) Esquerdo/Direito para igualar os dois motores e andar perfeitamente reto
- Rampa suave de aceleracao (RPM/s) para evitar trancos
- Modo PID com Giroscopio (MPU-6500): corrige diferenca de RPM em tempo real para linha reta e giro preciso (rad/s)
- Controle WASD / Setas em tempo real: soltou a tecla -> envia STOP 3x automaticamente
- Salva automaticamente a calibracao em config_motores.json
"""

import json
import math
import os
import time
import threading
import tkinter as tk
from tkinter import ttk
import serial
import serial.tools.list_ports

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config_motores.json")

DEFAULT_CONFIG = {
    "rpm_max": 1000,       # RPM nominal do motor N20 em 7,4V (PWM 1023)
    "pwm_min": 220,        # Zona morta (PWM minimo onde o motor comeca a girar)
    "trim_esq": 100.0,     # Balanceamento Motor Esquerdo A (%)
    "trim_dir": 100.0,     # Balanceamento Motor Direito B (%)
    "inv_esq": False,      # Inverter sentido Motor Esquerdo A
    "inv_dir": False,      # Inverter sentido Motor Direito B
    "rpm_frente": 450,     # RPM alvo ao segurar W / S
    "rpm_giro": 350,       # RPM alvo ao segurar A / D (modo manual)
    "rampa_rpm_s": 0,      # 0 = instantaneo; ex: 1500 = rampa suave de 1500 RPM/s
    "usar_gyro_pid": False,# Usa PID do MPU-6500 no firmware para linha reta e giro em rad/s
    "w_giro_rads": 4.0,    # Velocidade angular alvo (rad/s) no modo PID giroscopio
    "modo_ad": "So 1 roda (A=Esq, D=Dir)",
}


def carregar_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    cfg.update(data)
        except Exception:
            pass
    return cfg


def salvar_config(cfg: dict):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def encontrar_porta_esp():
    portas = list(serial.tools.list_ports.comports())
    for p in portas:
        hwid = p.hwid.upper()
        if "90:DA:72:75:00:F8" in hwid or "AC:27:6E:5E:9B:9C" in hwid:
            return p.device, f"{p.device} (Mestre ESP-NOW)"
    for p in portas:
        if "90:DA:72:75:0C:28" in p.hwid.upper():
            return p.device, f"{p.device} (Robo USB Direto)"
    for p in portas:
        if "303A" in p.hwid.upper() or "1A86" in p.hwid.upper() or "USB" in p.description.upper():
            return p.device, f"{p.device} ({p.description})"
    return None, "Nenhuma placa ESP32 encontrada"


class ControleRPMPanel:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Controle Preciso de RPM & Giroscopio - Robo VSSS")
        self.root.geometry("680x725")
        self.root.resizable(False, False)
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(600, lambda: self.root.attributes("-topmost", False))

        self.cfg = carregar_config()
        self.ser = None
        self.stop_reader = threading.Event()

        self.teclas_ativas = set()
        self.modo_fixo_ativo = False
        self.fixo_rpm_esq = 0.0
        self.fixo_rpm_dir = 0.0

        self.atual_rpm_esq = 0.0
        self.atual_rpm_dir = 0.0
        self.ultimo_tick_s = time.monotonic()

        self.ultimo_cmd = None
        self.ultimo_envio_ms = 0
        self.stop_repeticoes = 0

        # Variaveis Tkinter
        self.status_var = tk.StringVar(value="Conectando...")
        self.telemetria_var = tk.StringVar(value="PARADO | Esq: 0 RPM (PWM 0) | Dir: 0 RPM (PWM 0)")

        self.rpm_max_var = tk.IntVar(value=int(self.cfg["rpm_max"]))
        self.pwm_min_var = tk.IntVar(value=int(self.cfg["pwm_min"]))
        self.trim_esq_var = tk.DoubleVar(value=float(self.cfg["trim_esq"]))
        self.trim_dir_var = tk.DoubleVar(value=float(self.cfg["trim_dir"]))
        self.inv_esq_var = tk.BooleanVar(value=bool(self.cfg["inv_esq"]))
        self.inv_dir_var = tk.BooleanVar(value=bool(self.cfg["inv_dir"]))
        self.rpm_frente_var = tk.IntVar(value=int(self.cfg["rpm_frente"]))
        self.rpm_giro_var = tk.IntVar(value=int(self.cfg["rpm_giro"]))
        self.rampa_var = tk.IntVar(value=int(self.cfg["rampa_rpm_s"]))
        self.gyro_pid_var = tk.BooleanVar(value=bool(self.cfg["usar_gyro_pid"]))
        self.w_giro_var = tk.DoubleVar(value=float(self.cfg["w_giro_rads"]))
        self.modo_ad_var = tk.StringVar(value=str(self.cfg.get("modo_ad", "So 1 roda (A=Esq, D=Dir)")))

        self.ind_esq_var = tk.IntVar(value=350)
        self.ind_dir_var = tk.IntVar(value=350)

        self._montar_interface()
        self._conectar()

        self.root.bind("<KeyPress>", self._on_key_press)
        self.root.bind("<KeyRelease>", self._on_key_release)
        self.root.bind("<FocusOut>", self._on_focus_out)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self._tick()

    def _safe_float(self, var, default=0.0):
        try:
            return float(var.get())
        except Exception:
            return default

    def _rpm_para_pwm(self, rpm: float, trim_pct: float, inverter: bool) -> int:
        if abs(rpm) < 1.0:
            return 0
        rpm_max = max(50.0, self._safe_float(self.rpm_max_var, 1000.0))
        pwm_min = max(0.0, min(900.0, self._safe_float(self.pwm_min_var, 220.0)))
        rpm_eff = rpm * (trim_pct / 100.0)
        frac = min(1.0, abs(rpm_eff) / rpm_max)
        pwm_mag = pwm_min + frac * (1023.0 - pwm_min)
        pwm = int(round(math.copysign(min(1023.0, pwm_mag), rpm_eff)))
        return -pwm if inverter else pwm

    def _montar_interface(self):
        # Barra superior de conexao
        top = ttk.Frame(self.root)
        top.pack(fill="x", padx=10, pady=(8, 4))
        ttk.Label(top, textvariable=self.status_var, font=("Segoe UI", 10, "bold")).pack(side="left")
        ttk.Button(top, text="Salvar Calibracao", command=self._salvar_calibracao_manual).pack(side="right", padx=3)
        ttk.Button(top, text="Reconectar", command=self._conectar).pack(side="right", padx=3)

        # Painel de status / telemetria em tempo real
        lbl_tel = tk.Label(
            self.root,
            textvariable=self.telemetria_var,
            font=("Consolas", 11, "bold"),
            bg="#0f172a",
            fg="#38bdf8",
            pady=9,
        )
        lbl_tel.pack(fill="x", padx=10, pady=4)

        # Area principal em 2 colunas
        meio = ttk.Frame(self.root)
        meio.pack(fill="x", padx=10, pady=4)

        # --- COLUNA ESQUERDA: Controle WASD + Velocidades ---
        col_esq = ttk.LabelFrame(meio, text="1. Pilotagem WASD / Setas (Segure p/ andar)")
        col_esq.pack(side="left", fill="both", expand=True, padx=(0, 5))

        grid_f = ttk.Frame(col_esq)
        grid_f.pack(pady=6)
        self.btns = {}
        layout = [
            ("w", "W\nFrente", 0, 1),
            ("a", "A\nEsq", 1, 0),
            ("s", "S\nRé", 1, 1),
            ("d", "D\nDir", 1, 2),
        ]
        for tecla, texto, r, c in layout:
            b = tk.Button(
                grid_f,
                text=texto,
                width=8,
                height=2,
                font=("Segoe UI", 10, "bold"),
                bg="#e2e8f0",
                activebackground="#38bdf8",
            )
            b.grid(row=r, column=c, padx=4, pady=4)
            b.bind("<ButtonPress-1>", lambda e, t=tecla: self._press_virtual(t))
            b.bind("<ButtonRelease-1>", lambda e, t=tecla: self._release_virtual(t))
            self.btns[tecla] = b

        # RPM Alvo Frente/Re
        f1 = ttk.Frame(col_esq)
        f1.pack(fill="x", padx=8, pady=2)
        ttk.Label(f1, text="RPM Frente/Ré:").pack(side="left")
        ttk.Spinbox(f1, from_=50, to=3000, increment=25, textvariable=self.rpm_frente_var, width=7).pack(side="right")
        ttk.Scale(col_esq, from_=50, to=1500, variable=self.rpm_frente_var,
                  command=lambda v: self.rpm_frente_var.set(int(round(float(v) / 10) * 10))).pack(fill="x", padx=8, pady=(0, 4))

        # RPM Alvo Giro (A/D)
        f2 = ttk.Frame(col_esq)
        f2.pack(fill="x", padx=8, pady=2)
        ttk.Label(f2, text="RPM Giro (A/D):").pack(side="left")
        ttk.Spinbox(f2, from_=50, to=3000, increment=25, textvariable=self.rpm_giro_var, width=7).pack(side="right")
        ttk.Scale(col_esq, from_=50, to=1500, variable=self.rpm_giro_var,
                  command=lambda v: self.rpm_giro_var.set(int(round(float(v) / 10) * 10))).pack(fill="x", padx=8, pady=(0, 4))

        # Modo das teclas A / D
        ad_f = ttk.Frame(col_esq)
        ad_f.pack(fill="x", padx=8, pady=(2, 4))
        ttk.Label(ad_f, text="Modo A/D:").pack(side="left")
        cb_ad = ttk.Combobox(
            ad_f,
            textvariable=self.modo_ad_var,
            state="readonly",
            width=23,
            values=[
                "So 1 roda (A=Esq, D=Dir)",
                "Curva pivo (A=Dir, D=Esq)",
                "Giro no eixo (Tanque)",
            ],
        )
        cb_ad.pack(side="right")
        cb_ad.bind("<<ComboboxSelected>>", lambda _e: self.root.focus_set())

        # Modo PID Giroscopio MPU-6500
        gyro_f = ttk.Frame(col_esq)
        gyro_f.pack(fill="x", padx=8, pady=4)
        ttk.Checkbutton(
            gyro_f,
            text="Linha Reta c/ Giroscopio (PID MPU-6500)",
            variable=self.gyro_pid_var,
        ).pack(anchor="w")
        w_f = ttk.Frame(col_esq)
        w_f.pack(fill="x", padx=8, pady=(0, 6))
        ttk.Label(w_f, text="Giro PID (rad/s):").pack(side="left")
        ttk.Spinbox(w_f, from_=0.5, to=15.0, increment=0.5, textvariable=self.w_giro_var, width=7).pack(side="right")

        # --- COLUNA DIREITA: Calibracao de Motor & Trim ---
        col_dir = ttk.LabelFrame(meio, text="2. Calibracao N20 (RPM -> PWM + Trim)")
        col_dir.pack(side="right", fill="both", expand=True, padx=(5, 0))

        def add_row(parent, label, widget):
            r = ttk.Frame(parent)
            r.pack(fill="x", padx=8, pady=3)
            ttk.Label(r, text=label).pack(side="left")
            widget.pack(side="right")

        add_row(col_dir, "RPM Max Motor (PWM 1023):",
                ttk.Spinbox(col_dir, from_=100, to=5000, increment=50, textvariable=self.rpm_max_var, width=8))
        add_row(col_dir, "Zona Morta (PWM minimo):",
                ttk.Spinbox(col_dir, from_=0, to=600, increment=10, textvariable=self.pwm_min_var, width=8))
        add_row(col_dir, "Rampa Aceleracao (RPM/s, 0=OFF):",
                ttk.Spinbox(col_dir, from_=0, to=5000, increment=100, textvariable=self.rampa_var, width=8))

        ttk.Separator(col_dir, orient="horizontal").pack(fill="x", padx=8, pady=5)

        # Trim Esquerdo (%)
        te_f = ttk.Frame(col_dir)
        te_f.pack(fill="x", padx=8, pady=2)
        ttk.Label(te_f, text="Trim Motor Esq (A) %:").pack(side="left")
        ttk.Spinbox(te_f, from_=50, to=150, increment=1, textvariable=self.trim_esq_var, width=7).pack(side="right")
        ttk.Scale(col_dir, from_=70, to=130, variable=self.trim_esq_var,
                  command=lambda v: self.trim_esq_var.set(round(float(v), 1))).pack(fill="x", padx=8)

        # Trim Direito (%)
        td_f = ttk.Frame(col_dir)
        td_f.pack(fill="x", padx=8, pady=2)
        ttk.Label(td_f, text="Trim Motor Dir (B) %:").pack(side="left")
        ttk.Spinbox(td_f, from_=50, to=150, increment=1, textvariable=self.trim_dir_var, width=7).pack(side="right")
        ttk.Scale(col_dir, from_=70, to=130, variable=self.trim_dir_var,
                  command=lambda v: self.trim_dir_var.set(round(float(v), 1))).pack(fill="x", padx=8)

        inv_f = ttk.Frame(col_dir)
        inv_f.pack(fill="x", padx=8, pady=6)
        ttk.Checkbutton(inv_f, text="Inverter Esq (A)", variable=self.inv_esq_var).pack(side="left")
        ttk.Checkbutton(inv_f, text="Inverter Dir (B)", variable=self.inv_dir_var).pack(side="right")

        # --- PAINEL 3: Controle Individual Exato por RPM (Bancada / Calibracao) ---
        ind_f = ttk.LabelFrame(self.root, text="3. Controle Individual Preciso por RPM (Aceita valores negativos p/ Ré)")
        ind_f.pack(fill="x", padx=10, pady=4)

        row_a = ttk.Frame(ind_f)
        row_a.pack(fill="x", padx=8, pady=3)
        ttk.Label(row_a, text="Motor Esquerdo (A) RPM:", width=23).pack(side="left")
        ttk.Button(row_a, text="-50", width=4, command=lambda: self._ajustar_ind(self.ind_esq_var, -50)).pack(side="left", padx=2)
        ttk.Button(row_a, text="-10", width=4, command=lambda: self._ajustar_ind(self.ind_esq_var, -10)).pack(side="left", padx=2)
        ttk.Spinbox(row_a, from_=-3000, to=3000, increment=10, textvariable=self.ind_esq_var, width=8).pack(side="left", padx=4)
        ttk.Button(row_a, text="+10", width=4, command=lambda: self._ajustar_ind(self.ind_esq_var, 10)).pack(side="left", padx=2)
        ttk.Button(row_a, text="+50", width=4, command=lambda: self._ajustar_ind(self.ind_esq_var, 50)).pack(side="left", padx=2)
        ttk.Button(row_a, text="Rodar Só A", command=self._rodar_so_a).pack(side="right", padx=2)

        row_b = ttk.Frame(ind_f)
        row_b.pack(fill="x", padx=8, pady=3)
        ttk.Label(row_b, text="Motor Direito (B) RPM:", width=23).pack(side="left")
        ttk.Button(row_b, text="-50", width=4, command=lambda: self._ajustar_ind(self.ind_dir_var, -50)).pack(side="left", padx=2)
        ttk.Button(row_b, text="-10", width=4, command=lambda: self._ajustar_ind(self.ind_dir_var, -10)).pack(side="left", padx=2)
        ttk.Spinbox(row_b, from_=-3000, to=3000, increment=10, textvariable=self.ind_dir_var, width=8).pack(side="left", padx=4)
        ttk.Button(row_b, text="+10", width=4, command=lambda: self._ajustar_ind(self.ind_dir_var, 10)).pack(side="left", padx=2)
        ttk.Button(row_b, text="+50", width=4, command=lambda: self._ajustar_ind(self.ind_dir_var, 50)).pack(side="left", padx=2)
        ttk.Button(row_b, text="Rodar Só B", command=self._rodar_so_b).pack(side="right", padx=2)

        row_act = ttk.Frame(ind_f)
        row_act.pack(fill="x", padx=8, pady=(4, 6))
        ttk.Button(row_act, text="APLICAR RPM NOS 2 MOTORES (Continuo)", command=self._aplicar_fixo_ambos).pack(side="left", expand=True, fill="x", padx=2)
        ttk.Button(row_act, text="BIP", width=8, command=lambda: self._enviar("bip")).pack(side="left", padx=2)
        btn_stop = tk.Button(
            row_act,
            text="PARAR TUDO (Espaco)",
            bg="#dc2626",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            command=self.forcar_stop,
        )
        btn_stop.pack(side="right", fill="x", padx=2)

        # Log serial
        self.log = tk.Text(self.root, height=7, font=("Consolas", 9), state="disabled", bg="#0f172a", fg="#e2e8f0")
        self.log.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        self._add_log("Pronto! Clique fora das caixas de numero para usar W/A/S/D. Espaco = PARAR TUDO.")

    def _ajustar_ind(self, var: tk.IntVar, delta: int):
        val = int(self._safe_float(var, 0)) + delta
        var.set(max(-3000, min(3000, val)))
        if self.modo_fixo_ativo:
            self.fixo_rpm_esq = self._safe_float(self.ind_esq_var, 0.0)
            self.fixo_rpm_dir = self._safe_float(self.ind_dir_var, 0.0)

    def _aplicar_fixo_ambos(self):
        self.root.focus_set()
        self.teclas_ativas.clear()
        self._atualizar_cores()
        self.modo_fixo_ativo = True
        self.fixo_rpm_esq = self._safe_float(self.ind_esq_var, 0.0)
        self.fixo_rpm_dir = self._safe_float(self.ind_dir_var, 0.0)

    def _rodar_so_a(self):
        self.root.focus_set()
        self.teclas_ativas.clear()
        self._atualizar_cores()
        self.modo_fixo_ativo = True
        self.fixo_rpm_esq = self._safe_float(self.ind_esq_var, 0.0)
        self.fixo_rpm_dir = 0.0

    def _rodar_so_b(self):
        self.root.focus_set()
        self.teclas_ativas.clear()
        self._atualizar_cores()
        self.modo_fixo_ativo = True
        self.fixo_rpm_esq = 0.0
        self.fixo_rpm_dir = self._safe_float(self.ind_dir_var, 0.0)

    def _coletar_config(self):
        return {
            "rpm_max": int(self._safe_float(self.rpm_max_var, 1000)),
            "pwm_min": int(self._safe_float(self.pwm_min_var, 220)),
            "trim_esq": round(self._safe_float(self.trim_esq_var, 100.0), 1),
            "trim_dir": round(self._safe_float(self.trim_dir_var, 100.0), 1),
            "inv_esq": bool(self.inv_esq_var.get()),
            "inv_dir": bool(self.inv_dir_var.get()),
            "rpm_frente": int(self._safe_float(self.rpm_frente_var, 450)),
            "rpm_giro": int(self._safe_float(self.rpm_giro_var, 350)),
            "rampa_rpm_s": int(self._safe_float(self.rampa_var, 0)),
            "usar_gyro_pid": bool(self.gyro_pid_var.get()),
            "w_giro_rads": round(self._safe_float(self.w_giro_var, 4.0), 2),
            "modo_ad": self.modo_ad_var.get(),
        }

    def _salvar_calibracao_manual(self):
        salvar_config(self._coletar_config())
        self._add_log(f"[OK] Calibracao salva em {os.path.basename(CONFIG_PATH)}")
        self.root.focus_set()

    def _add_log(self, msg: str):
        self.log.config(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def _conectar(self):
        self._desconectar()
        porta, desc = encontrar_porta_esp()
        if not porta:
            self.status_var.set("Desconectado: " + desc)
            self._add_log("[ERRO] " + desc)
            return
        try:
            self.ser = serial.Serial(porta, 115200, timeout=0.1, write_timeout=0.3)
            self.status_var.set(f"Conectado: {desc}")
            self._add_log(f"[OK] Conectado em {desc}")
            self.stop_reader.clear()
            threading.Thread(target=self._ler_serial, daemon=True).start()
            self.root.after(200, lambda: self._enviar("tx.mac"))
        except Exception as e:
            self.status_var.set(f"Erro em {porta}")
            self._add_log(f"[ERRO] Falha ao abrir {porta}: {e}")

    def _desconectar(self):
        self.stop_reader.set()
        if self.ser:
            try:
                self.ser.write(b"pid.auto 0 stop\n")
                time.sleep(0.05)
                self.ser.write(b"pid.auto 0 stop\n")
                self.ser.close()
            except Exception:
                pass
            self.ser = None

    def _ler_serial(self):
        while not self.stop_reader.is_set() and self.ser:
            try:
                if self.ser.in_waiting:
                    linha = self.ser.readline().decode("utf-8", errors="ignore").strip()
                    if linha:
                        self.root.after(0, self._add_log, f"[ESP] {linha}")
                else:
                    time.sleep(0.02)
            except Exception:
                break

    def _enviar(self, cmd: str):
        if not self.ser:
            return
        try:
            self.ser.write((cmd + "\n").encode())
        except Exception as e:
            self._add_log(f"[ERRO SERIAL] {e}")

    def _foco_em_texto(self) -> bool:
        w = self.root.focus_get()
        return isinstance(w, (tk.Entry, ttk.Entry, ttk.Spinbox, tk.Spinbox))

    def _mapear_tecla(self, keysym: str):
        k = keysym.lower()
        return {"up": "w", "down": "s", "left": "a", "right": "d"}.get(k, k)

    def _press_virtual(self, tecla: str):
        self.root.focus_set()
        self.modo_fixo_ativo = False
        self.teclas_ativas.add(tecla)
        self._atualizar_cores()

    def _release_virtual(self, tecla: str):
        self.teclas_ativas.discard(tecla)
        self._atualizar_cores()

    def _on_key_press(self, event):
        k = self._mapear_tecla(event.keysym)
        if k == "space":
            self.forcar_stop()
            return
        if k == "return" and self._foco_em_texto():
            self.root.focus_set()
            return
        if self._foco_em_texto():
            return
        if k in ("w", "a", "s", "d"):
            self.modo_fixo_ativo = False
            if k not in self.teclas_ativas:
                self.teclas_ativas.add(k)
                self._atualizar_cores()
        elif k == "x":
            self.forcar_stop()
        elif k == "b":
            self._enviar("bip")

    def _on_key_release(self, event):
        k = self._mapear_tecla(event.keysym)
        if k in self.teclas_ativas:
            self.teclas_ativas.discard(k)
            self._atualizar_cores()

    def _on_focus_out(self, _event):
        if self.teclas_ativas:
            self.forcar_stop()

    def _atualizar_cores(self):
        for t, btn in self.btns.items():
            btn.config(bg="#38bdf8" if t in self.teclas_ativas else "#e2e8f0")

    def forcar_stop(self):
        self.modo_fixo_ativo = False
        self.teclas_ativas.clear()
        self.atual_rpm_esq = 0.0
        self.atual_rpm_dir = 0.0
        self._atualizar_cores()
        self.ultimo_cmd = None
        self.stop_repeticoes = 3
        self.telemetria_var.set("PARADO | Esq: 0 RPM (PWM 0) | Dir: 0 RPM (PWM 0)")
        self._enviar("pid.auto 0 stop")

    def _aplicar_rampa(self, atual: float, alvo: float, dt: float) -> float:
        rampa = self._safe_float(self.rampa_var, 0.0)
        if rampa <= 0 or alvo == 0.0:
            return alvo
        passo = rampa * dt
        diff = alvo - atual
        if abs(diff) <= passo:
            return alvo
        return atual + math.copysign(passo, diff)

    def _tick(self):
        agora_s = time.monotonic()
        dt = max(0.01, min(0.2, agora_s - self.ultimo_tick_s))
        self.ultimo_tick_s = agora_s
        agora_ms = agora_s * 1000.0

        frente = ("w" in self.teclas_ativas) - ("s" in self.teclas_ativas)
        giro = ("d" in self.teclas_ativas) - ("a" in self.teclas_ativas)

        # Modo PID com Giroscopio MPU-6500 ativo durante pilotagem WASD
        if self.gyro_pid_var.get() and not self.modo_fixo_ativo and (frente != 0 or giro != 0):
            rpm_lin = frente * self._safe_float(self.rpm_frente_var, 450.0)
            pwm_lin = self._rpm_para_pwm(rpm_lin, 100.0, False)
            w_alvo = giro * self._safe_float(self.w_giro_var, 4.0)
            cmd = f"pid.auto 1 pid.auto_speed {pwm_lin} pid.auto_angle {w_alvo:.2f}"
            if cmd != self.ultimo_cmd or (agora_ms - self.ultimo_envio_ms >= 120):
                self._enviar(cmd)
                self.ultimo_cmd = cmd
                self.ultimo_envio_ms = agora_ms
                self.stop_repeticoes = 0
                self.telemetria_var.set(
                    f"PID GYRO | Linear: {int(rpm_lin)} RPM (PWM {pwm_lin}) | Giro: {w_alvo:+.1f} rad/s"
                )
            self.root.after(50, self._tick)
            return

        # Calcula RPM alvo das duas rodas (WASD ou Modo Fixo Individual)
        if self.modo_fixo_ativo:
            alvo_esq = self.fixo_rpm_esq
            alvo_dir = self.fixo_rpm_dir
        elif frente != 0 or giro != 0:
            vf = self._safe_float(self.rpm_frente_var, 450.0)
            vg = self._safe_float(self.rpm_giro_var, 350.0)
            modo_ad = self.modo_ad_var.get()
            sentido = -1.0 if frente < 0 else 1.0

            if frente != 0 and giro == 0:
                # W = duas rodas p/ frente | S = inverso do W (duas rodas p/ tras)
                alvo_esq, alvo_dir = frente * vf, frente * vf
            elif modo_ad.startswith("So 1 roda"):
                # A = so roda esquerda | D = so roda direita (com S inverte o sentido)
                if "a" in self.teclas_ativas and "d" not in self.teclas_ativas:
                    alvo_esq, alvo_dir = sentido * vg, 0.0
                elif "d" in self.teclas_ativas and "a" not in self.teclas_ativas:
                    alvo_esq, alvo_dir = 0.0, sentido * vg
                else:
                    alvo_esq, alvo_dir = frente * vf, frente * vf
            elif modo_ad.startswith("Curva pivo"):
                # A = so roda direita (vira p/ esquerda) | D = so roda esquerda (vira p/ direita)
                if "a" in self.teclas_ativas and "d" not in self.teclas_ativas:
                    alvo_esq, alvo_dir = 0.0, sentido * vg
                elif "d" in self.teclas_ativas and "a" not in self.teclas_ativas:
                    alvo_esq, alvo_dir = sentido * vg, 0.0
                else:
                    alvo_esq, alvo_dir = frente * vf, frente * vf
            else:
                # Giro no proprio eixo (Tanque)
                if frente == 0:
                    alvo_esq, alvo_dir = giro * vg, -giro * vg
                else:
                    alvo_esq = frente * vf + giro * (vg * 0.55)
                    alvo_dir = frente * vf - giro * (vg * 0.55)
        else:
            alvo_esq, alvo_dir = 0.0, 0.0

        self.atual_rpm_esq = self._aplicar_rampa(self.atual_rpm_esq, alvo_esq, dt)
        self.atual_rpm_dir = self._aplicar_rampa(self.atual_rpm_dir, alvo_dir, dt)

        pwm_esq = self._rpm_para_pwm(self.atual_rpm_esq, self._safe_float(self.trim_esq_var, 100.0), self.inv_esq_var.get())
        pwm_dir = self._rpm_para_pwm(self.atual_rpm_dir, self._safe_float(self.trim_dir_var, 100.0), self.inv_dir_var.get())

        if pwm_esq == 0 and pwm_dir == 0:
            cmd = "pid.auto 0 stop"
            if self.ultimo_cmd != cmd:
                self.stop_repeticoes = 3
                self.telemetria_var.set("PARADO | Esq: 0 RPM (PWM 0) | Dir: 0 RPM (PWM 0)")
            if self.stop_repeticoes > 0 and (agora_ms - self.ultimo_envio_ms >= 50):
                self._enviar(cmd)
                self.ultimo_cmd = cmd
                self.ultimo_envio_ms = agora_ms
                self.stop_repeticoes -= 1
        else:
            cmd = f"move {pwm_esq} {pwm_dir}"
            if cmd != self.ultimo_cmd or (agora_ms - self.ultimo_envio_ms >= 140):
                self._enviar(cmd)
                self.ultimo_cmd = cmd
                self.ultimo_envio_ms = agora_ms
                self.stop_repeticoes = 0
                modo_txt = "FIXO" if self.modo_fixo_ativo else "WASD"
                self.telemetria_var.set(
                    f"{modo_txt} | Esq: {int(round(self.atual_rpm_esq)):+d} RPM (PWM {pwm_esq:+d}) | "
                    f"Dir: {int(round(self.atual_rpm_dir)):+d} RPM (PWM {pwm_dir:+d})"
                )

        self.root.after(50, self._tick)

    def _on_close(self):
        salvar_config(self._coletar_config())
        self._desconectar()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    ControleRPMPanel(root)
    root.mainloop()
