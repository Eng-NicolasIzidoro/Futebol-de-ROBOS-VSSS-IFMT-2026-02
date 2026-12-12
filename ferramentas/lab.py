"""Laboratorio do robo pelo transmissor (COM4): envia comandos e le as respostas [ROBO]."""
import sys, time, re, os, serial
ROBO = int(os.environ.get("ROBO", "1"))   # 1 ou 2 (0 = todos): prefixo "@N " de cada comando
PARADA = "pid.auto 0 stop pid_w.kp 100 pid_w.ki 1500 pid_w.kd 0.8 pid_w.I 0 pid_w.I_MAX 1"

class Lab:
    def __init__(self, porta="COM6"):
        self.s = serial.Serial(porta, 115200, timeout=0.02, write_timeout=0.5)
        time.sleep(3.0); self.s.reset_input_buffer()   # o ESP32 reinicia ao abrir a porta
        self.buf = ""
    def tx(self, txt):
        self.s.write((f"@{ROBO} {txt}\n").encode())
    def parada(self, n=3):
        for _ in range(n):
            self.tx(PARADA); time.sleep(0.015)
    def le(self):
        d = self.s.read(self.s.in_waiting or 1).decode("utf-8", "replace")
        self.buf += d
        linhas = self.buf.split("\n"); self.buf = linhas.pop()
        return [l.strip() for l in linhas if l.strip()]
    def imu(self, espera=0.25):
        """Pede a leitura do IMU e devolve (ax,ay,az,gx,gy,gz,temp) ou None."""
        self.tx("imu"); t = time.time()
        while time.time() - t < espera:
            for l in self.le():
                m = re.search(r"IMU\(init=(\d).*?\):\s*(.*)", l)
                if m and m.group(1) == "1":
                    v = [float(x) for x in m.group(2).split()]
                    if len(v) >= 7: return v
        return None
    def fecha(self):
        try: self.parada()
        finally: self.s.close()
