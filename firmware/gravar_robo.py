"""
Grava o firmware do robo na placa ligada no USB, escolhendo o ROBO_ID pelo MAC da placa.

  python gravar_robo.py            (acha a porta sozinho)
  python gravar_robo.py COM8       (porta escolhida)

Robo 1 = MAC A8:48:FA:65:CF:30 (ESP32 de 38 pinos)
Robo 2 = MAC 08:A6:F7:B1:78:8C (ESP32 de 30 pinos)
Os ajustes das rodas salvos com "motor.salva" ficam na memoria do robo e nao se perdem ao regravar.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROBOS = {"A8:48:FA:65:CF:30": 1, "08:A6:F7:B1:78:8C": 2}
AQUI = os.path.dirname(os.path.abspath(__file__))
SKETCH = os.path.join(AQUI, "robo_esp32_devkit", "robo_esp32_devkit.ino")
ESPTOOL = os.path.expandvars(r"%LOCALAPPDATA%\Arduino15\packages\esp32\tools\esptool_py\5.3.1\esptool.exe")


def portas():
    saida = subprocess.run(["arduino-cli", "board", "list"], capture_output=True, text=True).stdout
    return [l.split()[0] for l in saida.splitlines() if l.startswith("COM")]


def mac_da_porta(porta):
    r = subprocess.run([ESPTOOL, "--port", porta, "chip-id"], capture_output=True, text=True)
    m = re.search(r"MAC:\s*([0-9a-fA-F:]{17})", r.stdout + r.stderr)
    return m.group(1).upper() if m else None


def main():
    candidatas = [sys.argv[1]] if len(sys.argv) > 1 else [p for p in portas() if p not in ("COM1", "COM2")]
    for porta in candidatas:
        mac = mac_da_porta(porta)
        if mac in ROBOS:
            rid = ROBOS[mac]
            print(f"{porta}: MAC {mac} = ROBO {rid}")
            pasta = os.path.join(tempfile.gettempdir(), "robo_build", "robo_esp32_devkit")
            os.makedirs(pasta, exist_ok=True)
            texto = open(SKETCH, encoding="utf-8").read()
            texto, n = re.subn(r"^#define ROBO_ID \d+", f"#define ROBO_ID {rid}", texto, flags=re.M)
            assert n == 1, "nao achei #define ROBO_ID no firmware"
            open(os.path.join(pasta, "robo_esp32_devkit.ino"), "w", encoding="utf-8").write(texto)
            r = subprocess.run(["arduino-cli", "compile", "--fqbn", "esp32:esp32:esp32", "--upload", "-p", porta, pasta])
            print("GRAVADO" if r.returncode == 0 else "ERRO NA GRAVACAO", f"(robo {rid})")
            shutil.rmtree(os.path.dirname(pasta), ignore_errors=True)
            return r.returncode
        print(f"{porta}: MAC {mac} nao e de nenhum robo, pulei")
    print("Nenhum robo encontrado no USB.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
