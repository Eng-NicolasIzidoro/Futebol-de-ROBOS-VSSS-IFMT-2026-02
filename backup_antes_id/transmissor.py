import serial
from serial.tools import list_ports as serial_list_ports
from time import sleep

host = None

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

def println(msg):
    return write(msg + "\n")

def stop():
    return println("pid.auto 0 bot.stop")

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

