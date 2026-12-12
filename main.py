import os
import time
from cmath import polar, rect
from math import floor
import cv2
import numpy as np

from vision_thread import vision, complex_to_xy
from detector_livre import DetectorLivre
import main_gui as gui
import piloto as modulo_piloto
from piloto import PilotoRadio, trave
from visao_extra import Refinador
import visao_etiquetas
from visao_etiquetas import acha_robos, desenha as desenha_etiquetas
from controle import new_pid as pid, get_force, constrain
import datalogger as saver

PX2CM = 0.1
img = np.zeros((10, 10, 3), np.uint8)
FILE = os.path.abspath(__file__)
path = os.path.dirname(FILE) + os.sep
os.chdir(path)

detector = DetectorLivre(os.path.join(path, 'calibracao_visao.npz'))
frame_limpo = None      # ultimo quadro recortado, sem desenhos (usado nos cliques)
marcando = None         # None, 'bola', 'robo' ou 'frente'

bot_control_lin = pid()
bot_control_ang = pid()

# Piloto automatico por camera (aba Piloto): toques curtos, sem giroscopio
piloto_radio = PilotoRadio(gui.serial.tx.println)
refino = Refinador()
ultimo_passo = [time.perf_counter()]
parado_enviado = [0, 0.0]          # quantos stops ja mandou parado, e quando


def numero(var, padrao, lo, hi):
    try:
        return max(lo, min(hi, float(var.get())))
    except ValueError:
        return padrao

LAST_MODE = ''
vs_flag_new_data = False
vs = {}
VS_COLORS = VS_IN = VS_OUT = 0

state = 0
kick_step = 0
timeout1 = 0
start_bench = end_bench = 0
rec_data = []


def constrain_angle(x, Min=-np.pi, Max=np.pi):
    return x - (Max - Min) * floor((x - Min) / (Max - Min))


def plot_text(tela, p, text, color=(30, 255, 255)):
    p = p / (10 * PX2CM)
    cv2.putText(tela, text, (int(p.real), int(p.imag)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(tela, text, (int(p.real), int(p.imag)), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2, cv2.LINE_AA)


def plot_x(tela, p, color=(110, 255, 255), l=10):
    p = p / (10 * PX2CM)
    cv2.line(tela, (int(p.real - l), int(p.imag)), (int(p.real + l), int(p.imag)), color, 2)
    cv2.line(tela, (int(p.real), int(p.imag - l)), (int(p.real), int(p.imag + l)), color, 2)


def plot_arrow(img_canvas, center, v, hue=0):
    center = center / (10 * PX2CM)
    if abs(v) > 0:
        v = 30 * v / abs(v)
    cv2.arrowedLine(img_canvas, complex_to_xy(center), complex_to_xy(center + v), (hue, 255, 255), 3, tipLength=0.2)


def get_ball():
    return (vs['ball']['pos'], vs['ball']['ok'])


def robo_escolhido():
    try:
        return int(gui.piloto_robo.get())
    except (ValueError, AttributeError):
        return 1


BOLA_HSV = ((18, 80, 120), (40, 255, 255))     # bola amarela (medida 2026-12-11: H 24-28, S 117-133)
_bola_cor = {'pos': None}


def bola_pela_cor(quadro, conv):
    """Bola amarela pela cor (uns 2 ms). conv = mm por px. Devolve (game, monitors) ou None se nao achou."""
    hsv = cv2.cvtColor(quadro, cv2.COLOR_BGR2HSV)
    m = cv2.inRange(hsv, *BOLA_HSV)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, _, st, centros = cv2.connectedComponentsWithStats(m)
    raio_min, raio_max = 3, 60 / conv                  # em px; folgado para H errado
    melhor, nota_melhor = None, 0
    for i in range(1, n):
        x, y, w, h, area = st[i]
        r = (w + h) / 4
        if not (raio_min <= r <= raio_max) or not (0.6 < w / max(h, 1) < 1.6) or area < 0.5 * np.pi * r * r:
            continue
        c = complex(*centros[i])
        nota = area - (abs(c - _bola_cor['pos']) if _bola_cor['pos'] is not None else 0)
        if melhor is None or nota > nota_melhor:
            melhor, nota_melhor = (c, r), nota
    if melhor is None:
        return None
    c, r = melhor
    _bola_cor['pos'] = c
    game = {'ball': {'ok': True, 'pos': c * conv, 'dimension': complex(2 * r, 2 * r) * conv},
            'team_blue': {}, 'team_yellow': {}}
    tela = hsv.copy()
    cv2.circle(tela, (int(c.real), int(c.imag)), int(r) + 2, (60, 255, 255), 2)
    cv2.putText(tela, f'BOLA {2 * r * conv / 10:.1f}', (int(c.real - r), int(c.imag - r - 6)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (60, 255, 255), 2, cv2.LINE_AA)
    return game, {'vision': tela, 'colors': hsv}


def nossos_pela_etiqueta(game, quadro, conv, tela):
    """Troca os robos do detector pelos nossos robos 1 e 2 achados pela etiqueta (o time azul fica de fora)."""
    for nome, (hmin, hmax, smin, vmin) in gui.faixas_etiquetas().items():
        visao_etiquetas.define_faixa(nome, hmin, hmax, smin, vmin)
    todos = acha_robos(quadro, so_nossos=True)
    achados = [r for r in todos if r['id'] in (1, 2)]
    sem_id = len(todos) - len(achados)
    gui.etq_info.set(f"vendo: robô 1 {'SIM' if any(r['id'] == 1 for r in achados) else 'não'} | "
                     f"robô 2 {'SIM' if any(r['id'] == 2 for r in achados) else 'não'}"
                     + (f" | {sem_id} etiqueta(s) verde sem cor de número" if sem_id else ''))
    game['team_yellow'] = {}
    game['team_blue'] = {}
    for r in achados:
        if r['id'] in game['team_yellow']:
            continue
        ang = -np.radians(r['angulo'])          # imagem: y para baixo, mesmo sentido do detector
        pos = complex(r['centro'][0], r['centro'][1]) * conv
        game['team_yellow'][r['id']] = {
            'id': r['id'], 'pos': pos, 'orientation': ang, 'orientation_ok': True,
            'dimension': complex(r['lado'], r['lado']) * conv, 'vector': rect(1, ang),
            'colors': ['yellow', 'red' if r['id'] == 1 else 'pink'],
        }
    # a "bola" em cima de um dos nossos robos e engano do detector (pega a etiqueta): descarta
    if game['ball']['ok']:
        for r in achados:
            if abs(game['ball']['pos'] - complex(r['centro'][0], r['centro'][1]) * conv) < 0.75 * r['lado'] * conv:
                game['ball']['ok'] = False
    if tela is not None and tela.shape[:2] == quadro.shape[:2]:
        tela[:] = desenha_etiquetas(tela, achados)
    return game


def get_bot_ref():
    TEAM = 'team_yellow'
    ok = False
    p = theta = 0

    if len(vs.get(TEAM, {})) > 0:
        ID = list(vs[TEAM].keys())[0]
        if gui.modo_visao.get() == 'NOSSOS':
            ID = robo_escolhido()
            if ID not in vs[TEAM]:
                return (p, theta, False)
        # sem saber para onde e a frente, nao da para controlar o robo
        if vs[TEAM][ID].get('orientation_ok', True):
            p = vs[TEAM][ID]['pos']
            theta = vs[TEAM][ID]['orientation']
            ok = True

    return (p, theta, ok)


def avisar(texto='Camera'):
    gui.monitor_camera.tela_title.configure(text=texto)


def iniciar_marcacao(alvo):
    global marcando
    marcando = alvo
    gui.modo_visao.set('LIVRE')
    gui.mode.update('STOP')
    avisar('Clique na BOLA' if alvo == 'bola' else 'Clique no meio do ROBO')


def clique_camera(evento):
    global marcando
    if marcando is None or frame_limpo is None:
        return
    if marcando == 'cor_etq':
        mon = gui.monitor_camera
        x = evento.x - (mon.tela_lable.winfo_width() - mon.w) / 2
        y = evento.y - (mon.tela_lable.winfo_height() - mon.h) / 2
        h, w = frame_limpo.shape[:2]
        gui.pega_cor_etiqueta(*visao_etiquetas.amostra_cor(frame_limpo, x * w / mon.w, y * h / mon.h))
        marcando = None
        avisar('Cor pegada! Veja em Mostrar: Máscara')
        return
    mon = gui.monitor_camera
    x = evento.x - (mon.tela_lable.winfo_width() - mon.w) / 2
    y = evento.y - (mon.tela_lable.winfo_height() - mon.h) / 2
    h, w = frame_limpo.shape[:2]
    ponto = complex(x * w / mon.w, y * h / mon.h)
    contraste = gui.contraste.get()

    if marcando == 'bola':
        if detector.marcar_bola(frame_limpo, ponto, contraste):
            marcando = None
            avisar('Bola marcada!')
        else:
            avisar('Nao achei a bola ai. Clique de novo (ou baixe o contr)')
    elif marcando == 'robo':
        if detector.marcar_robo(frame_limpo, ponto, contraste, PX2CM):
            marcando = 'frente'
            avisar('Agora clique na FRENTE do robo')
        else:
            avisar('Nao achei o robo ai. Clique de novo (ou baixe o contr)')
    elif detector.marcar_frente(frame_limpo, ponto):
        marcando = None
        avisar('Robo marcado!')


def capturar_campo():
    if frame_limpo is not None:
        detector.capturar_fundo(frame_limpo)
        avisar('Campo vazio salvo. Coloque a bola e o robo')


def limpar_calibracao():
    global marcando
    marcando = None
    detector.limpar()
    avisar('Calibracao apagada')


gui.btn_det['bola'].configure(command=lambda: iniciar_marcacao('bola'))
gui.btn_det['robo'].configure(command=lambda: iniciar_marcacao('robo'))
gui.btn_det['fundo'].configure(command=capturar_campo)
gui.btn_det['limpar'].configure(command=limpar_calibracao)


def iniciar_pegar_cor():
    global marcando
    marcando = 'cor_etq'
    avisar('Clique na cor ' + gui.etq_cor.get())


gui.btn_pegar_cor.configure(command=iniciar_pegar_cor)
gui.monitor_camera.tela_lable.bind('<Button-1>', clique_camera)


def step_callback():
    global rec_data, vs, vs_flag_new_data
    if gui.rec_step.can_write(True):
        vs_data = vs
        if vs_flag_new_data:
            vs_flag_new_data = False
            if gui.rec_step.n == 0:
                gui.rec_step.save_lable(['x', 'y'])
            if len(vs_data.get('team_yellow', {})) > 0:
                ID = list(vs_data['team_yellow'].keys())[0]
                x = int(vs_data['team_yellow'][ID]['pos'].real)
                y = int(vs_data['team_yellow'][ID]['pos'].imag)
                rec_data = [x, y]
            gui.rec_step.save_line(rec_data)


gui.rec_step.call = step_callback


def bench(frame):
    global end_bench, start_bench
    end_bench = time.time()
    seconds = end_bench - start_bench
    fps = int(1 / max(seconds, 1e-5))
    cv2.putText(frame, f'FPS: {int(fps)}', (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2, cv2.LINE_AA)
    start_bench = end_bench


_tempos = dict(visao=0, tela=0, resto=0, piloto=0, n=0, t=time.perf_counter())


def loop():
    global img, state, kick_step, timeout1, PX2CM
    global VS_COLORS, VS_IN, VS_OUT, vs, vs_flag_new_data, LAST_MODE, frame_limpo

    if hasattr(gui.camera, 'cap') and gui.camera.cap.available() > 0 or gui.camera.mode == 'image':
        _tm = [time.perf_counter()]
        img = gui.camera.read()
        h, w, _ = img.shape
        MIN = int((h - 1) * gui.painel.sliders['Y0'].get() / 100.0)
        MAX = int((h - 1) * gui.painel.sliders['Y fim'].get() / 100.0)
        if MAX <= MIN:
            MIN = max(0, MAX - 1)
        X0 = int((w - 1) * gui.painel.sliders['X0'].get() / 100.0)
        X1 = int((w - 1) * gui.painel.sliders['X fim'].get() / 100.0)
        if X1 <= X0:
            X0 = max(0, X1 - 1)
        # copy: os textos desenhados depois nao podem voltar para o quadro da camera
        img = img[MIN:MAX, X0:X1 + 1].copy()
        frame_limpo = img.copy()

        PX2CM = gui.painel.sliders['H'].get() / max(img.shape[0], 1)
        campo_mm_x = int(10.0 * PX2CM * img.shape[1])
        campo_mm_y = int(10.0 * PX2CM * img.shape[0])
        gui.tag0.set(f"campo: ({campo_mm_x},{campo_mm_y})mm / {10 * PX2CM:0.2f}mm/px")
        gui.campo_mm[:] = [campo_mm_x, campo_mm_y]

        # VISÃO COMPUTACIONAL
        vs_flag_new_data = True
        tela = img.copy()
        if gui.modo_visao.get() == 'NOSSOS':
            rapido = bola_pela_cor(tela, 10 * PX2CM)       # bola amarela pela cor: rapido (30 fps)
            if rapido is None:                              # nao achou: detector completo (lento)
                rapido = detector.detectar(tela, 10 * PX2CM, gui.contraste.get())
            vs, monitors = rapido
            vs = nossos_pela_etiqueta(vs, frame_limpo, 10 * PX2CM, monitors.get('vision'))
            # Mostrar: Mascara = a cor escolhida na aba Nossos robos, em branco
            m = visao_etiquetas.mascara_cor(frame_limpo, gui.CORES_ETQ[gui.etq_cor.get()])
            vis = frame_limpo.copy() // 4
            vis[m > 0] = (255, 255, 255)
            monitors['colors'] = cv2.cvtColor(vis, cv2.COLOR_BGR2HSV)
            if gui.serial.tx.robo_alvo != robo_escolhido():
                gui.serial.tx.set_robo(robo_escolhido())
        elif gui.modo_visao.get() == 'LIVRE':
            vs, monitors = detector.detectar(tela, 10 * PX2CM, gui.contraste.get())
        else:
            vs, monitors = vision(tela, VS_COLORS, VS_IN, 10 * PX2CM)
        if gui.modo_visao.get() == 'LIVRE' and gui.piloto_refino.get():
            refino.aplica(cv2, frame_limpo, vs, 10 * PX2CM)
        _tm.append(time.perf_counter())
        gui.update_tags(vs)
        gui.monitor_colors.update_hsv(monitors['colors'])
        _tm.append(time.perf_counter())

        gui.save.loop(img)
        bench(img)

        # VERIFICA MODO OPERACIONAL
        MODE = gui.mode.read()
        MODE_CHANGE = (MODE != LAST_MODE)
        if MODE_CHANGE:
            if LAST_MODE == 'VECT':
                saver.end()
            state = 0
            gui.serial.tx.stop()
            gui.serial.tx.println("pid_w.I 0.0")
            gui.serial.tx.println("pid_w.I_MAX 1.0")
        LAST_MODE = MODE

        bot_linear_speed = 10 * gui.painel_pid.sliders['vel'].get()
        bot_angular_speed = round((20 / 100) * gui.painel_pid.sliders['w'].get(), 3)

        p, theta, bot_ok = get_bot_ref()
        ball, ball_ok = get_ball()

        # PILOTO AUTOMATICO (aba Piloto)
        agora = time.perf_counter()
        campo = (campo_mm_x / 1000, campo_mm_y / 1000)
        linha_gol = numero(gui.piloto_linha, 7, 2, 60) / 100
        modulo_piloto.MEIA_TRAVE = numero(gui.piloto_trave, 12, 5, 60) / 100
        robo_m = (p.real / 1000, p.imag / 1000, theta) if bot_ok else None
        bola_m = (ball.real / 1000, ball.imag / 1000) if ball_ok else None
        pedido = gui.piloto_pedido.pop('modo', None)
        if pedido == 'parar':
            piloto_radio.para('parado por você')
        elif pedido:
            if gui.serial.tx.host is None:
                piloto_radio.piloto.status = 'conecte o transmissor (rodapé) e escolha a porta'
            else:
                gui.mode.update('STOP')
                piloto_radio.inicia(pedido, agora, robo_m, bola_m, vel=numero(gui.piloto_forca, 520, 400, 750),
                                    gol=gui.piloto_gol.get(), campo=campo, linha=linha_gol,
                                    robo_id=robo_escolhido())
        _tp = time.perf_counter()
        piloto_radio.passo(agora, robo_m, bola_m)
        _tempos['piloto'] += time.perf_counter() - _tp
        ultimo_passo[0] = agora
        gui.piloto_status.set(piloto_radio.status)
        centro = int(campo_mm_x / 2) + 1j * int(campo_mm_y / 2)

        erro_l = abs(centro - p)
        vector_d = centro - p
        if erro_l < 50:
            erro_g = constrain_angle(0 - theta)
        else:
            theta_set = polar(vector_d)[1]
            erro_g = constrain_angle(theta_set - theta)

        if not ball_ok:
            ball = centro
        else:
            plot_x(monitors['vision'], ball)
        plot_x(monitors['vision'], centro)

        x = int(p.real)

        # CONTROLE PID E ESTRATÉGIA DO ROBÔ
        if bot_ok:
            plot_x(monitors['vision'], p, color=(110, 255, 255))
            kl = 0.1 * gui.painel_pid.sliders['kl'].get()
            kth = 5 * 0.01 * gui.painel_pid.sliders['kth'].get()
            Q_ball = -0.2 * gui.painel_pid.sliders['Q_ball'].get()
            Q_obs = 0.2 * gui.painel_pid.sliders['Q_obs'].get()

            bot_control_lin.I_max = 100
            bot_control_lin.kp = kl

            if MODE == 'CENTRO':
                r1 = centro - p
                erro_l = abs(r1)
                a1 = constrain_angle(polar(r1)[1])
                if erro_l < (40 + state * 40):
                    state = 1
                    erro_g = -theta
                    erro_l = 0
                else:
                    state = 0
                    erro_g = a1 - theta

                bot_linear_speed = round(kl * erro_l, 3)
                bot_angular_speed = round(kth * constrain_angle(erro_g), 3)

            elif MODE == 'kick':
                if state == 0:
                    vector_d = (ball - 180) - p
                    erro_l = abs(vector_d)
                    if erro_l < 40:
                        state = 1
                    else:
                        plot_x(monitors['vision'], (ball - 180), color=(0, 255, 255))
                        theta_set = polar(vector_d)[1]
                        erro_g = constrain_angle(theta_set - theta)
                        bot_linear_speed = round(kl * erro_l, 3)
                        bot_angular_speed = round(kth * erro_g, 3)

                if state == 1:
                    vector_d = ball - p
                    erro_l = abs(vector_d)
                    theta_set = polar(vector_d)[1]
                    erro_g = constrain_angle(theta_set - theta)
                    if abs(erro_g) < 0.1:
                        state = 2
                    else:
                        bot_linear_speed = 0
                        bot_angular_speed = round(kth * erro_g, 3)

                if state == 2:
                    vector_d = ball - p
                    erro_l = abs(vector_d)
                    if erro_l < 90:
                        state = 3
                        timeout1 = time.time() + 0.4
                    else:
                        plot_x(monitors['vision'], ball, color=(0, 255, 255))
                        theta_set = polar(vector_d)[1]
                        erro_g = constrain_angle(theta_set - theta)
                        bot_linear_speed = round(kl * erro_l, 3)
                        bot_angular_speed = round(kth * erro_g, 3)

                if state == 3:
                    if timeout1 <= time.time():
                        state = 4
                    else:
                        plot_x(monitors['vision'], ball, color=(80, 255, 255))
                        bot_linear_speed = 1000
                        bot_angular_speed = 0

                if state == 4:
                    bot_linear_speed = 0
                    bot_angular_speed = 0.0
                    gui.mode.update("STOP")

            elif MODE == 'v_kick':
                if state == 0:
                    vector_d = p - centro
                    erro_l = abs(vector_d)
                    if erro_l < 40:
                        erro_g = -theta
                        plot_x(monitors['vision'], centro, color=(80, 255, 255))
                        bot_linear_speed = 0
                        bot_angular_speed = round(kth * erro_g, 3)
                    else:
                        z = p - centro
                        R = 50
                        F1 = get_force(-6 * Q_ball, 1, 0, z)
                        F1 += get_force(Q_ball, 1, rect(R, np.pi / 3), z)
                        F1 += get_force(Q_ball, 1, rect(R, np.pi / 4), z)
                        F1 += get_force(Q_ball, 1, rect(R, 3 * np.pi / 4), z)
                        F1 += get_force(Q_ball, 1, rect(R, 0), z)
                        F1 += get_force(Q_ball, 1, rect(R, np.pi), z)

                        if ball_ok:
                            plot_x(monitors['vision'], centro, color=(120, 255, 255))
                            F1 += get_force(Q_ball, 1, ball - centro, z)

                        v = F1 / abs(F1) if abs(F1) > 0 else 1 + 0j
                        erro_g = constrain_angle(constrain_angle(polar(v)[1]) - theta)
                        plot_x(monitors['vision'], centro, color=(0, 255, 255))
                        bot_linear_speed = round(kl * erro_l, 3)
                        bot_angular_speed = round(kth * erro_g, 3)

                if state == 1:
                    bot_linear_speed = 0
                    bot_angular_speed = 0.0
                    gui.mode.update("STOP")

            elif MODE == 'REPELE':
                if state == 0:
                    vector_d = p - ball
                    erro_l = abs(vector_d)
                    if erro_l > 200:
                        erro_g = polar(vector_d)[1] - theta
                        plot_x(monitors['vision'], centro, color=(80, 255, 255))
                        bot_linear_speed = 0
                        bot_angular_speed = round(kth * erro_g, 3)
                    else:
                        if ball_ok:
                            plot_x(monitors['vision'], centro, color=(120, 255, 255))
                            F1 = get_force(Q_ball, 1, 0, p - ball)
                            v = F1 / abs(F1) if abs(F1) > 0 else 1 + 0j
                            erro_g = constrain_angle(constrain_angle(polar(v)[1]) - theta)
                            plot_x(monitors['vision'], centro, color=(0, 255, 255))
                            bot_linear_speed = round(kl * erro_l, 3)
                            bot_angular_speed = round(kth * erro_g, 3)
                        else:
                            bot_linear_speed = 0
                            bot_angular_speed = 0.0

                if state == 1:
                    bot_linear_speed = 0
                    bot_angular_speed = 0.0
                    gui.mode.update("STOP")

            elif MODE == 'VECT':
                if state == 0:
                    saver.init("vector_path.txt", header="t pos_x pos_y th bola_x bola_y obstaculo_x obstaculo_y", dtn=0.1)
                    state = 1

                TEAM = 'team_blue'
                pb = 0
                plot_x(monitors['vision'], ball, color=(120, 255, 255))
                F = get_force(-Q_ball, 1, 0, ball - p)
                plot_arrow(monitors['vision'], ball, F, 30)
                plot_arrow(monitors['vision'], p, F, 30)
                erro_g = constrain_angle(polar(F)[1] - theta)
                plot_text(monitors['vision'], p + 40 + 40j, f"{int((erro_g) * 180.0 / np.pi)}", (0, 255, 255))

                if len(vs.get(TEAM, {})) > 0:
                    for ID in vs[TEAM]:
                        pb = vs[TEAM][ID]['pos']
                        if abs(p - pb) < 500:
                            f = get_force(-Q_obs, 1, 0, pb - p)
                            F += f
                            plot_arrow(monitors['vision'], pb, f, 30)
                            plot_arrow(monitors['vision'], p, f, 30)

                erro_l = abs(ball - p)
                if erro_l < 80:
                    bot_linear_speed = 0
                    bot_angular_speed = 0.0
                    gui.mode.update("STOP")
                if F == 0:
                    F = 1
                erro_g = constrain_angle(polar(F)[1] - theta)
                bot_linear_speed = int(constrain(300 + kl * abs(F), 0, 1023))
                bot_angular_speed = round(kth * erro_g, 3)
                if abs(erro_g) > np.pi / 4.0:
                    bot_angular_speed += 0.5 if bot_angular_speed > 0 else -0.5
                    bot_linear_speed = 0

                saver.loop(f"{round(p.real, 3)} {round(p.imag, 3)} {round(np.rad2deg(theta), 3)} {round(ball.real, 3)} {round(ball.imag, 3)} {round(pb.real, 3)} {round(pb.imag, 3)}")

        gui.tag_pid.set(f" el:{round(erro_l, 3)} eg:{round(erro_g, 3)} pid.auto 1 pid.lin {int(bot_linear_speed)} pid.w {bot_angular_speed}")

        abertura = 0.70
        x_min = campo_mm_x * 0.5 * (1 - abertura)
        x_max = campo_mm_x * 0.5 * (1 + abertura)
        bot_in_range = x_min < x < x_max

        if piloto_radio.ativo:
            color = (60, 255, 255)      # o piloto manda os proprios comandos
            parado_enviado[0] = 0
        elif MODE != 'STOP' and bot_in_range:
            color = (60, 255, 255)
            parado_enviado[0] = 0
            gui.serial.tx.println(f"pid_w.I_MAX 0.05 pid_w.kd 0.7 pid_w.ki 1500 pid.auto 1 pid.auto_speed {int(bot_linear_speed)} pid.auto_angle {bot_angular_speed}")
        else:
            color = (0, 255, 255)
            # parado: manda o stop poucas vezes, nao a cada quadro (encher o radio faz perder comandos)
            if parado_enviado[0] < 3 and time.perf_counter() - parado_enviado[1] > 0.1:
                gui.serial.tx.stop()
                parado_enviado[0] += 1
                parado_enviado[1] = time.perf_counter()

        if MODE != 'STOP':
            cv2.line(monitors['vision'], (0, int(centro.imag / (10 * PX2CM))), (img.shape[1], int(centro.imag / (10 * PX2CM))), (150, 255, 255), 2)
            cv2.rectangle(monitors['vision'], (int(x_min / (10 * PX2CM)), 0), (int(x_max / (10 * PX2CM)), img.shape[0]), color, 2)
            cv2.circle(monitors['vision'], (int(centro.real / (10 * PX2CM)), int(centro.imag / (10 * PX2CM))), int(5 / PX2CM), (110, 255, 255), 2)

        if gui.piloto_mostra_gol.get():
            a, b, _ = trave(gui.piloto_gol.get(), campo, linha_gol)
            k = 1000 / (10 * PX2CM)
            cv2.line(monitors['vision'], (int(a[0] * k), int(a[1] * k)), (int(b[0] * k), int(b[1] * k)), (30, 255, 255), 3)

        gui.monitor_camera.update_BGR(img)
        gui.monitor_mask.update_hsv(monitors['vision'])

    if piloto_radio.ativo and time.perf_counter() - ultimo_passo[0] > 1.5:
        piloto_radio.para('parado: a câmera parou de enviar imagens')
    _tempos['chamadas'] = _tempos.get('chamadas', 0) + 1
    if '_tm' in locals():
        _tm.append(time.perf_counter())
        _tempos['visao'] += _tm[1] - _tm[0]
        _tempos['tela'] += _tm[2] - _tm[1]
        _tempos['resto'] += _tm[3] - _tm[2]
        _tempos['n'] += 1
        if _tm[3] - _tempos['t'] > 3:
            n = _tempos['n']
            print(f"[TEMPO] {n / (_tm[3] - _tempos['t']):.1f} quadros/s | por quadro: visao {1000 * _tempos['visao'] / n:.0f} ms, "
                  f"tela {1000 * _tempos['tela'] / n:.0f} ms, resto {1000 * _tempos['resto'] / n:.0f} ms "
                  f"(piloto {1000 * _tempos['piloto'] / n:.0f} ms) | camera {(getattr(gui.camera.cap, 'total', 0) - _tempos.get('cam0', 0)) / (_tm[3] - _tempos['t']):.1f} q/s | chamadas {_tempos['chamadas'] / (_tm[3] - _tempos['t']):.0f}/s", flush=True)
            _tempos['cam0'] = getattr(gui.camera.cap, 'total', 0)
            _tempos['chamadas'] = 0
            _tempos.update(visao=0, tela=0, resto=0, piloto=0, n=0, t=_tm[3])
    gui.win.after(15, loop)         # deixa a janela respirar entre um quadro e outro


def gui_loop():
    gui.win.after(300, gui_loop)
    global VS_COLORS, VS_IN, VS_OUT
    VS_COLORS, VS_IN, VS_OUT = gui.loop()


if __name__ == '__main__':
    gui_loop()
    loop()
    gui.win.mainloop()
    gui.camera.close()

