import serial
from serial.tools import list_ports as serial_list_ports
from time import sleep
import os

host = None

# Robo que recebe os comandos: 1 ou 2 (0 = todos). Muda com a variavel de ambiente ROBO
# (ex.: no PowerShell  $env:ROBO=2; python main_gui.py) ou chamando set_robo(n).
# O firmware so obedece a linha com "@N " se N for o ROBO_ID dele (ou 0).
robo_alvo = int(os.environ.get("ROBO", "1"))

def set_robo(n):
    global robo_alvo
    robo_alvo = int(n)
    print('[SERIAL] robo alvo ->', robo_alvo if robo_alvo else 'todos')

def begin(porta):
    global host
    if porta != 'x':
        if host is not None:
            if host.port == porta and host.is_open:
                print('[SERIAL] port ->', host.port)
                return True
            if host.is_open:
                host.close()
        host = serial.Serial(porta, 115200, timeout=0.1, write_timeout=0.1)
        print('[SERIAL] port ->', host.port)
        return True
    else:
        print('[SERIAL] port -> None [not connected]')
        if host is not None and host.is_open:
            host.close()
        host = None
        return False

def begin_host(porta):
    global host
    if porta != 'x':
        if host is not None:
            if host.port == porta and host.is_open:
                print('[SERIAL] port ->', host.port)
                return True
            if host.is_open:
                host.close()
        host = serial.Serial(porta, 115200, timeout=0.1, write_timeout=0.1)
        print('[SERIAL] port ->', host.port)
        return (host, True)
    else:
        print('[SERIAL] port -> None [not connected]')
        if host is not None and host.is_open:
            host.close()
        host = None
        return (host, False)

def list_ports():
    return [port.device for port in serial_list_ports.comports()]

def send_ch_333(data: list[int]) -> bool:
    return send([333] + data)

def send(data: list[int]) -> bool:
    msg = "Send "
    for d in data:
        msg += f"{d} "
    return write(msg + " \n")

def write(msg):
    global host
    if host is not None:
        try:
            print('[SERIAL] msg:', msg.strip())
            host.write(msg.encode())
            return True
        except (OSError, serial.SerialException) as e:
            print('[SERIAL] Erro de escrita:', e)
            host = None
    return False

def println(msg, robo=None):
    r = robo_alvo if robo is None else robo
    return write(f"@{r} {msg}\n")

def stop():
    return println("pid.auto 0 bot.stop", robo=0)   # parada vale para todos os robos

def close():
    if host is not None:
        stop()
        print('[SERIAL] close')
        host.close()

if __name__ == '__main__':
    L = list_ports()
    print("Portas encontradas:", L)
    if len(L) > 0:
        begin(L[0])
        while True:
            if host is not None:
                if not host.isOpen():
                    host.open()
                else:
                    if host.in_waiting:
                        print(host.readline().decode('utf-8', errors='ignore').strip())
                    println('bot.bip')
                    sleep(1)
            else:
                L = list_ports()
                if len(L) > 0:
                    begin(L[0])

