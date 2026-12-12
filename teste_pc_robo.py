"""Teste da serial do PC para o transmissor ESP32 e ESP-NOW até o robô."""

import time
import threading
import serial
import serial.tools.list_ports


def encontrar_porta_esp():
    portas = list(serial.tools.list_ports.comports())
    if not portas:
        return None
    print("Portas disponíveis:")
    for idx, p in enumerate(portas):
        print(f"  [{idx}] {p.device} - {p.description}")
    escolha = input("Digite o número da porta (ou Enter para cancelar): ").strip()
    if escolha.isdigit() and int(escolha) < len(portas):
        return portas[int(escolha)].device
    return None


def leitor_serial(ser: serial.Serial, stop_event: threading.Event):
    while not stop_event.is_set():
        try:
            if ser.in_waiting:
                linha = ser.readline().decode('utf-8', errors='ignore').strip()
                if linha:
                    print(f"\n[ESP32] {linha}\n> ", end="", flush=True)
            else:
                time.sleep(0.02)
        except Exception:
            break


def main():
    porta = encontrar_porta_esp()
    if not porta:
        print("Nenhum ESP32-S3 encontrado no USB. Conecte a placa e tente novamente.")
        return

    print(f"Conectando em {porta} (115200 baud)...")
    ser = serial.Serial(porta, 115200, timeout=0.1)
    stop_event = threading.Event()
    t = threading.Thread(target=leitor_serial, args=(ser, stop_event), daemon=True)
    t.start()

    atalhos = {
        'w': 'move 550 550',
        's': 'move -550 -550',
        'a': 'move -450 450',
        'd': 'move 450 -450',
        'x': 'stop',
        ' ': 'stop',
        'b': 'bip',
        'i': 'IMU',
        'm': 'mac',
    }

    print("\n=== CONTROLE PC -> ROBÔ VSSS ===")
    print("Atalhos + Enter:")
    print("  w = Frente        | s = Ré")
    print("  a = Girar Esq     | d = Girar Dir")
    print("  x (ou Enter) = Parar (STOP)")
    print("  b = Bip           | i = Ler MPU-6500 | m = Ver MAC")
    print("  q = Sair")
    print("Ou digite qualquer comando completo (ex: move 700 400)\n")

    try:
        while True:
            cmd = input("> ").strip()
            cmd_lower = cmd.lower()
            if cmd_lower == 'q':
                break
            if cmd == '':
                envio = 'stop'
            elif cmd_lower in atalhos:
                envio = atalhos[cmd_lower]
            else:
                envio = cmd

            ser.write((envio + '\n').encode())
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        try:
            ser.write(b'stop\n')
            time.sleep(0.1)
            ser.close()
        except Exception:
            pass
        print("\nDesconectado com segurança (motores parados).")


if __name__ == '__main__':
    main()
