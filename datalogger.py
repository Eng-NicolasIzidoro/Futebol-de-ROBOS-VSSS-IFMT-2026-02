from time import time as t
import os

# Modulo registrador de dados (Data Logger)
FILE = os.path.abspath(__file__)
Path = os.path.join(os.path.dirname(FILE), "resultados") + os.sep
os.makedirs(Path, exist_ok=True)
file = Path + "resultados.txt"

dt = 0.3
result = ""
t0 = t()
timeout = t0 + 0.3
N = 0

def init(f="resultados.txt", path=Path, header="", dtn=0.3):
    global dt, timeout, t0, result, N, file
    file = os.path.join(path, f)
    dt = dtn
    t0 = t()
    timeout = t0 + dt
    result = f"N t {header}\n"
    N = 0

def loop(line):
    global dt, timeout, t0, result, N
    T = t()
    if T >= timeout:
        result += f"{N} {T-t0:.4f} {line}\n"
        timeout = T + dt
        N += 1
    return N

def end():
    with open(file, "w", encoding="utf-8") as f_out:
        f_out.write(result)
    with open(file, "r", encoding="utf-8") as f_in:
        print(f_in.read())
    return N

