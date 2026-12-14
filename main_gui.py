import json
import os
import sys
import time

# Abrir este arquivo direto tambem inicia o programa completo (main.py)
if __name__ == '__main__':
    import runpy
    pasta = os.path.dirname(os.path.abspath(__file__))
    runpy.run_path(os.path.join(pasta, 'main.py'), run_name='__main__')
    sys.exit()
import tkinter as tk
from tkinter import ttk, StringVar, BooleanVar
from types import SimpleNamespace

import cv2
import numpy as np
from PIL import Image, ImageTk

import widgets as wg
from piloto import PARADA

FILE = os.path.abspath(__file__)
path = os.path.dirname(FILE) + os.sep
os.chdir(path)

CONFIG = os.path.join(path, 'interface_config.json')

# INICIA A JANELA PRINCIPAL ===============================================
window_gui = wg.window("Futebol VSSS - Estação de Controle", ico=os.path.join(path, 'gui', 'icon.ico'),
                       width=1280, height=700)
win = window_gui.win
try:
    win.state('zoomed')
except Exception:
    pass


def encaixar(frame, **opcoes):
    """Os componentes de widgets.py se posicionam com place(); aqui passam a usar pack()."""
    frame.place_forget()
    frame.pack(**opcoes)


# LAYOUT: barra de cima / imagem a esquerda / painel a direita / serial embaixo
barra = ttk.Frame(win, padding=(8, 6))
barra.pack(side='top', fill='x')
rodape = ttk.Frame(win, padding=(8, 4))
rodape.pack(side='bottom', fill='x')
lateral = ttk.Frame(win, padding=(4, 0, 8, 0))
lateral.pack(side='right', fill='y')
centro = ttk.Frame(win, padding=(8, 0))
centro.pack(side='left', fill='both', expand=True)

# BARRA DE CIMA ===========================================================
camera = wg.Camera(0, 0, 'Câmera', barra)
encaixar(camera.frame, side='left')

ttk.Label(barra, text='   Detecção:').pack(side='left')
# NOSSOS = robos 1 e 2 pela etiqueta (verde-agua + vermelho/rosa) e bola pelo detector livre
modo_visao = StringVar(value='NOSSOS')
ttk.OptionMenu(barra, modo_visao, 'NOSSOS', 'NOSSOS', 'ETIQUETAS', 'LIVRE').pack(side='left', padx=4)

ttk.Label(barra, text='   Mostrar:').pack(side='left')
vista = StringVar(value='Detecção')
for nome in ('Detecção', 'Câmera', 'Máscara'):
    ttk.Radiobutton(barra, text=nome, value=nome, variable=vista).pack(side='left', padx=4)


# IMAGEM PRINCIPAL ========================================================
class Tela:
    """Uma unica imagem grande, sem distorcer, que mostra a vista escolhida."""

    def __init__(self, root, max_w, max_h):
        self.max_w, self.max_h = max_w, max_h
        self.w, self.h = max_w, max_h
        self.title = ttk.Label(root, text='Câmera', font=('Segoe UI', 14, 'bold'), foreground='#00FF88')
        self.title.pack()
        self.info = ttk.Label(root, foreground='#bbbbbb')
        self.info.pack()
        self.label = ttk.Label(root)
        self.label.pack(pady=4)
        self.mini = ttk.Label(root)                 # minimapa, embaixo da imagem
        self.mini.pack(pady=(2, 0))

    def mostrar(self, rgb):
        h, w = rgb.shape[:2]
        k = min(self.max_w / w, self.max_h / h)
        self.w, self.h = int(w * k), int(h * k)
        quadro = cv2.resize(rgb, (self.w, self.h))
        try:
            atualiza_minimapa(self.mini)
        except Exception as e:                  # o minimapa nunca pode travar a imagem
            print('[MINIMAPA]', e)
        foto = ImageTk.PhotoImage(Image.fromarray(quadro))
        self.label.configure(image=foto)
        self.label.image = foto


class Vista:
    """Mesma interface do wg.monitor; so desenha quando e a vista selecionada."""

    def __init__(self, tela, nome):
        self.tela, self.nome = tela, nome
        self.tela_lable = tela.label
        self.tela_title = tela.title

    w = property(lambda self: self.tela.w)
    h = property(lambda self: self.tela.h)

    def update_BGR(self, img):
        if vista.get() == self.nome:
            self.tela.mostrar(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))

    def update_hsv(self, img):
        if vista.get() == self.nome:
            self.tela.mostrar(cv2.cvtColor(img, cv2.COLOR_HSV2RGB))


MINI_H = 200                        # altura reservada para o minimapa embaixo da imagem
tela = Tela(centro, max_w=min(win.winfo_screenwidth() - 480, 1000), max_h=min(win.winfo_screenheight() - 290 - MINI_H, 750))
monitor_camera = Vista(tela, 'Câmera')
monitor_mask = Vista(tela, 'Detecção')
monitor_colors = Vista(tela, 'Máscara')
tag0 = SimpleNamespace(set=lambda txt: tela.info.configure(text=txt))
tagHZ = SimpleNamespace(set=lambda txt: None)

# PAINEL DA DIREITA: estado, modos de jogo e abas ==========================
caixa = ttk.LabelFrame(lateral, text=' Estado ', padding=8)
caixa.pack(fill='x', pady=(0, 6))
estado = {}
for chave in ('bola', 'robo', 'fps'):
    estado[chave] = ttk.Label(caixa, font=('Consolas', 12, 'bold'), width=40)
    estado[chave].pack(anchor='w')

mode = wg.mode_selection(
    lateral, 0, 0, 30,
    'modo de jogo  (Esc = PARAR)',
    ['STOP', 'CENTRO', 'REPELE', 'VECT', 'v_kick', 'kick'],
    ['stop.png', 'caminho.png', 'raio.png', 'happy.png', 'ball.png', 'kick2.png']
)
encaixar(mode.frame, fill='x', pady=(0, 6))

abas = ttk.Notebook(lateral)
abas.pack(fill='both', expand=True)


def nova_aba(nome):
    frame = ttk.Frame(abas, padding=6)
    abas.add(frame, text=f' {nome} ')
    return frame


# Aba VISAO
aba_visao = nova_aba('Visão')
ttk.Label(aba_visao, text='A bola é achada sozinha. Marque o robô e a frente dele.',
          wraplength=370).pack(anchor='w', pady=(0, 6))
botoes = ttk.Frame(aba_visao)
botoes.pack(fill='x')
btn_det = {}
for i, (chave, texto) in enumerate([('robo', 'Marcar robô'), ('bola', 'Marcar bola (opcional)'),
                                    ('fundo', 'Salvar campo vazio'), ('limpar', 'Apagar marcações')]):
    btn_det[chave] = ttk.Button(botoes, text=texto, padding=8)
    btn_det[chave].grid(column=i % 2, row=i // 2, padx=2, pady=2, sticky='ew')
botoes.columnconfigure((0, 1), weight=1)

frame_contraste = ttk.Frame(aba_visao)
frame_contraste.pack(anchor='w', pady=(8, 0))
contraste = wg.slider(8, 90, 'contraste', frame_contraste, length=200, default=28)

painel_camera = wg.panel('Câmera: luz e velocidade', aba_visao)
painel_camera.add_slider(-10, -3, 'exposição', 1, default=-6)
painel_camera.add_slider(0, 255, 'ganho', 2, default=255)
encaixar(painel_camera.frame, anchor='w', pady=(8, 0))
exposicao_auto = BooleanVar(value=False)
ttk.Checkbutton(aba_visao, text='Exposição automática (fica mais clara, mas cai para 15 fps)',
                variable=exposicao_auto).pack(anchor='w')
ttk.Label(aba_visao, text='Para 30 fps use exposição -6 ou menor. Imagem escura: suba o ganho. '
          'Depois de mudar, confira as cores na aba Nossos robôs.', wraplength=370, foreground='#bbbbbb').pack(anchor='w')


_cam_fps = {'t': time.time(), 'n': 0}


def _aplica_camera():
    cap = getattr(camera, 'cap', None)
    if cap is not None and hasattr(cap, 'ajusta_exposicao') and getattr(camera, 'mode', None) != 'IP':
        # vigia: com exposicao fixa a camera deve dar ~30 q/s. Se cair (ela as vezes volta sozinha para
        # a exposicao automatica), manda os ajustes de novo
        agora, total = time.time(), getattr(cap, 'total', 0)
        if agora - _cam_fps['t'] > 2.0:
            fps = (total - _cam_fps['n']) / (agora - _cam_fps['t'])
            _cam_fps.update(t=agora, n=total)
            if fps < 22 and not exposicao_auto.get():
                try:
                    print(f"[CAMERA] {fps:.0f} q/s: reaplicando exposicao (estava auto={cap.cap.get(cv2.CAP_PROP_AUTO_EXPOSURE)}"
                          f" exp={cap.cap.get(cv2.CAP_PROP_EXPOSURE)})", flush=True)
                except Exception:
                    pass
                cap.exposicao_aplicada = None
        try:
            cap.ajusta_exposicao(None if exposicao_auto.get() else painel_camera.sliders['exposição'].get(),
                                 painel_camera.sliders['ganho'].get())
        except Exception:
            pass
    win.after(400, _aplica_camera)


win.after(400, _aplica_camera)

painel_campo = wg.panel('Recorte e escala', aba_visao)
painel_campo.add_slider(0, 100, 'Y0', 1, default=21)
painel_campo.add_slider(0, 100, 'Y fim', 2, default=94)
painel_campo.add_slider(10, 200, 'H', 3, default=71, unit='cm')
painel_campo.add_slider(0, 100, 'X0', 4, default=0)
painel_campo.add_slider(0, 100, 'X fim', 5, default=100)
encaixar(painel_campo.frame, anchor='w', pady=(8, 0))
ttk.Label(aba_visao, text='Y0 / Y fim: topo e base do recorte. X0 / X fim: esquerda e direita. H: altura real, em cm, da área mostrada.',
          wraplength=370, foreground='#bbbbbb').pack(anchor='w')

# Aba NOSSOS ROBOS: cores das etiquetas (deteccao NOSSOS). Robo 1 = verde-agua + vermelho, robo 2 = verde-agua + rosa
aba_nossos = nova_aba('Nossos robôs')
ttk.Label(aba_nossos, wraplength=370, foreground='#bbbbbb',
          text='Escolha a cor, clique em "Pegar cor" e clique nela na imagem. Em Mostrar: Máscara aparece '
               'em branco o que a visão está vendo dessa cor. Ajuste até só a etiqueta ficar branca.'
          ).pack(anchor='w', pady=(0, 6))
CORES_ETQ = {'verde-água (frente)': 'verdeagua', 'vermelho (robô 1)': 'vermelho', 'rosa (robô 2)': 'rosa'}
etq_cor = StringVar(value='verde-água (frente)')
linha_cor = ttk.Frame(aba_nossos)
linha_cor.pack(fill='x')
ttk.Combobox(linha_cor, textvariable=etq_cor, values=list(CORES_ETQ), width=20,
             state='readonly').pack(side='left')
btn_pegar_cor = ttk.Button(linha_cor, text='Pegar cor (clique na imagem)', padding=4)
btn_pegar_cor.pack(side='left', padx=6)
ETQ_PADRAO = {'verdeagua': (84, 100, 150, 60), 'vermelho': (170, 8, 175, 120), 'rosa': (138, 168, 45, 120)}
paineis_etq = {}
for _rot, _nome in CORES_ETQ.items():
    _p = wg.panel(_rot, aba_nossos)
    _hmin, _hmax, _smin, _vmin = ETQ_PADRAO[_nome]
    _p.add_slider(0, 180, f'{_nome} H min', 1, default=_hmin, length=150)
    _p.add_slider(0, 180, f'{_nome} H max', 2, default=_hmax, length=150)
    _p.add_slider(0, 255, f'{_nome} S min', 3, default=_smin, length=150)
    _p.add_slider(0, 255, f'{_nome} V min', 4, default=_vmin, length=150)
    encaixar(_p.frame, anchor='w', pady=(4, 0))
    paineis_etq[_nome] = _p
etq_info = StringVar(value='')
ttk.Label(aba_nossos, textvariable=etq_info, foreground='#00FF88', wraplength=370).pack(anchor='w', pady=4)


def faixas_etiquetas():
    """{nome: (hmin, hmax, smin, vmin)} lido dos sliders da aba Nossos robos."""
    return {n: tuple(p.sliders[f'{n} {k}'].get() for k in ('H min', 'H max', 'S min', 'V min'))
            for n, p in paineis_etq.items()}


def pega_cor_etiqueta(h, s, v):
    """Ajusta os sliders da cor escolhida em volta do HSV clicado."""
    n = CORES_ETQ[etq_cor.get()]
    sl = paineis_etq[n].sliders
    sl[f'{n} H min'].update((h - 9) % 180)
    sl[f'{n} H max'].update((h + 9) % 180)
    sl[f'{n} S min'].update(max(30, int(s * 0.55)))
    sl[f'{n} V min'].update(max(40, int(v * 0.55)))
    etq_info.set(f'{etq_cor.get()}: clicado H={h} S={s} V={v}')


# Aba PILOTO: ir ate a bola e fazer gol so com a camera (sem giroscopio)
aba_piloto = nova_aba('Piloto')
ttk.Label(aba_piloto, wraplength=370, foreground='#bbbbbb',
          text='Calibre antes a aba Visão (robô, frente e bola). Ponha o robô longe das bordas, '
               'ligue o transmissor (rodapé) e faça o teste 1 antes dos outros. Esc ou PARAR interrompe.'
          ).pack(anchor='w', pady=(0, 6))
piloto_pedido = {}                  # main.py le: {'modo': 'testar'|'ir'|'empurrar'|'gol'|'parar'}
piloto_status = StringVar(value='parado')
piloto_botoes = ttk.Frame(aba_piloto)
piloto_botoes.pack(fill='x')
for i, (texto, modo) in enumerate([('1. Testar movimento', 'testar'), ('2. IR ATÉ A BOLA', 'ir'),
                                   ('3. EMPURRAR A BOLA', 'empurrar'), ('4. FAZER GOL', 'gol')]):
    ttk.Button(piloto_botoes, text=texto, padding=8,
               command=lambda m=modo: piloto_pedido.__setitem__('modo', m)
               ).grid(column=i % 2, row=i // 2, padx=2, pady=2, sticky='ew')
ttk.Button(piloto_botoes, text='5. ATACAR: seguir a bola e fazer gol (sempre)', padding=8,
           command=lambda: piloto_pedido.__setitem__('modo', 'seguir')
           ).grid(column=0, row=2, columnspan=2, padx=2, pady=2, sticky='ew')
ttk.Button(piloto_botoes, text='6. TESTE DE VELOCIDADE (anda reto e mede cm/s)', padding=8,
           command=lambda: piloto_pedido.__setitem__('modo', 'velocidade')
           ).grid(column=0, row=3, columnspan=2, padx=2, pady=2, sticky='ew')
piloto_botoes.columnconfigure((0, 1), weight=1)
for _tecla, _modo in (('<F1>', 'testar'), ('<F2>', 'ir'), ('<F3>', 'empurrar'), ('<F4>', 'gol'), ('<F5>', 'parar'),
                      ('<F6>', 'seguir'), ('<F7>', 'velocidade')):
    win.bind(_tecla, lambda e, m=_modo: piloto_pedido.__setitem__('modo', m))
ttk.Label(aba_piloto, text='Atalhos: F1 testar | F2 ir | F3 empurrar | F4 gol | F6 seguir | F7 velocidade | F5/Esc parar',
          foreground='#bbbbbb').pack(anchor='w', pady=(4, 0))
ttk.Button(aba_piloto, text='PARAR', padding=8,
           command=lambda: piloto_pedido.__setitem__('modo', 'parar')).pack(fill='x', padx=2, pady=4)
ttk.Label(aba_piloto, textvariable=piloto_status, wraplength=370, font=('Segoe UI', 11, 'bold'),
          foreground='#00FF88').pack(anchor='w', pady=4)

piloto_gol = StringVar(value='direita')   # arena VSSS: gols nas laterais esquerda e direita
piloto_forca = StringVar(value='520')
piloto_vel = StringVar(value='25')     # velocidade REAL andando (cm/s), medida pela camera; muda na hora
piloto_linha = StringVar(value='10')   # plano VSSS: o gol e uma caixa de 10 cm de fundo atras da linha
piloto_trave = StringVar(value='20')   # gol VSSS: 40 cm de largura
piloto_refino = BooleanVar(value=True)
piloto_mostra_gol = BooleanVar(value=True)
piloto_robo = StringVar(value='1')      # robo que o piloto comanda (detecção NOSSOS): 1 = vermelho, 2 = rosa, ou '1 e 2'
piloto_funcao2 = StringVar(value='goleiro')   # com '1 e 2': o que o robo 2 faz enquanto o 1 joga
opcoes = ttk.LabelFrame(aba_piloto, text=' Opções ', padding=6)
opcoes.pack(fill='x', pady=(6, 0))
for linha, (texto, var, lo, hi, passo) in enumerate([('Força máxima (400-750)', piloto_forca, 400, 750, 20),
                                                      ('Linha do gol: cm da borda', piloto_linha, 2, 60, 1),
                                                      ('Meia largura do gol (cm)', piloto_trave, 5, 60, 1),
                                                      ('Velocidade andando (cm/s)', piloto_vel, 5, 100, 5)], start=1):
    ttk.Label(opcoes, text=texto).grid(column=0, row=linha, sticky='w')
    ttk.Spinbox(opcoes, from_=lo, to=hi, increment=passo, textvariable=var, width=6).grid(column=1, row=linha, sticky='e')
ttk.Checkbutton(opcoes, text='Refinar a detecção do robô (papel escuro, fios amarelos)',
                variable=piloto_refino).grid(column=0, row=5, columnspan=2, sticky='w')
ttk.Checkbutton(opcoes, text='Desenhar o gol na imagem',
                variable=piloto_mostra_gol).grid(column=0, row=6, columnspan=2, sticky='w')
ttk.Label(opcoes, text='Robô controlado (1 vermelho, 2 rosa)').grid(column=0, row=7, sticky='w')
ttk.Combobox(opcoes, textvariable=piloto_robo, values=('1', '2', '1 e 2'), width=9,
             state='readonly').grid(column=1, row=7, sticky='e')
ttk.Label(opcoes, text='Com "1 e 2", o robô 2 é').grid(column=0, row=8, sticky='w')
ttk.Combobox(opcoes, textvariable=piloto_funcao2, values=('goleiro', 'mesmo modo do 1'), width=14,
             state='readonly').grid(column=1, row=8, sticky='e')
opcoes.columnconfigure(0, weight=1)

# ONDE FAZER O GOL: lado (VSSS: gols nas laterais esquerda e direita) e o ponto dentro do gol
GOL_PONTOS = ('meio', 'canto de cima/esq.', 'canto de baixo/dir.', 'ponto clicado')
piloto_gol_ponto = StringVar(value='meio')
piloto_gol_clicado = [0.0]                  # m a partir do meio do gol (main.py preenche ao clicar)
quadro_gol = ttk.LabelFrame(aba_piloto, text=' Onde fazer o gol ', padding=6)
quadro_gol.pack(fill='x', pady=(6, 0))
ttk.Label(quadro_gol, text='Atacar o gol da').grid(column=0, row=0, sticky='w')
_lados = ttk.Frame(quadro_gol)
_lados.grid(column=1, row=0, sticky='e')
for _l in ('esquerda', 'direita', 'cima', 'baixo'):
    ttk.Radiobutton(_lados, text=_l, value=_l, variable=piloto_gol).pack(side='left')
ttk.Label(quadro_gol, text='Mirar no').grid(column=0, row=1, sticky='w')
ttk.Combobox(quadro_gol, textvariable=piloto_gol_ponto, values=GOL_PONTOS, width=18,
             state='readonly').grid(column=1, row=1, sticky='e')
btn_marcar_gol = ttk.Button(quadro_gol, text='Clicar na imagem onde quer o gol')     # main.py liga o comando
btn_marcar_gol.grid(column=0, row=2, columnspan=2, sticky='ew', pady=(4, 0))
quadro_gol.columnconfigure(0, weight=1)

# Aba RODAS: calibracao das rodas de cada robo pelo transmissor (precisa do firmware com motor.salva)
aba_rodas = nova_aba('Rodas')
ttk.Label(aba_rodas, wraplength=370, foreground='#bbbbbb',
          text='Escolha o robô, ponha ele no meio da arena e aperte TESTE FRENTE. Se curvar para a '
               'ESQUERDA, aumente a força ESQ (ou diminua a DIR); se curvar para a DIREITA, o contrário. '
               'Força mínima: suba na roda que demora a girar devagar. Andou reto: GRAVAR NO ROBÔ.'
          ).pack(anchor='w', pady=(0, 6))
rodas_robo = StringVar(value='1')
linha_rodas = ttk.Frame(aba_rodas)
linha_rodas.pack(fill='x')
ttk.Label(linha_rodas, text='Robô:').pack(side='left')
for _r in ('1', '2'):
    ttk.Radiobutton(linha_rodas, text=f'{_r} ({"vermelho" if _r == "1" else "rosa"})', value=_r,
                    variable=rodas_robo).pack(side='left', padx=6)
paineis_rodas = {}
for _r in ('1', '2'):
    _p = wg.panel(f'robô {_r}', aba_rodas)
    _p.frame.place_forget()
    _p.add_slider(30, 300, f'r{_r} força esq', 1, default=100, length=150, unit='%')
    _p.add_slider(30, 300, f'r{_r} força dir', 2, default=100, length=150, unit='%')
    _p.add_slider(0, 250, f'r{_r} mín esq', 3, default=150, length=150)
    _p.add_slider(0, 250, f'r{_r} mín dir', 4, default=150, length=150)
    paineis_rodas[_r] = _p
teste_rodas = wg.panel('teste', aba_rodas)
teste_rodas.add_slider(30, 600, 'vel teste', 1, default=150, length=150)
teste_rodas.add_slider(3, 40, 'tempo x0.1s', 2, default=15, length=150)
encaixar(teste_rodas.frame, anchor='w', pady=(4, 0))


def _mostra_painel_rodas(*_):
    for p in paineis_rodas.values():
        p.frame.pack_forget()
    paineis_rodas[rodas_robo.get()].frame.pack(anchor='w', pady=(4, 0), before=teste_rodas.frame)


rodas_robo.trace_add('write', _mostra_painel_rodas)
_mostra_painel_rodas()
rodas_msg = StringVar(value='')


def _rodas_envia(cmd, r=None):
    r = int(rodas_robo.get()) if r is None else r
    if serial.tx.host is None:
        rodas_msg.set('Conecte o transmissor no rodapé (porta COM) primeiro')
        return False
    serial.tx.println(cmd, robo=r)
    return True


def rodas_aplica():
    r = rodas_robo.get()
    sl = paineis_rodas[r].sliders
    cmds = [f"motor.gl {sl[f'r{r} força esq'].get() / 100:.2f}", f"motor.gr {sl[f'r{r} força dir'].get() / 100:.2f}",
            f"motor.dminl {sl[f'r{r} mín esq'].get()}", f"motor.dminr {sl[f'r{r} mín dir'].get()}"]
    for i, c in enumerate(cmds):
        win.after(200 * i, lambda c=c, r=int(r): _rodas_envia(c, r))
    rodas_msg.set(f'Robô {r}: ajustes enviados')


_teste = {'fim': 0.0}


def _rodas_passo(r, vl, vr):
    if time.time() < _teste['fim']:
        _rodas_envia(f'move {vl} {vr}', r)
        win.after(100, lambda: _rodas_passo(r, vl, vr))
    else:
        for i in range(3):
            win.after(30 * i, lambda: _rodas_envia('stop', r))
        rodas_msg.set(f'Robô {r}: teste terminado')


def rodas_teste(sentido):
    if time.time() < _teste['fim']:
        return
    rodas_aplica()
    r = int(rodas_robo.get())
    v = sentido * teste_rodas.sliders['vel teste'].get()
    _teste['fim'] = time.time() + 1.0 + teste_rodas.sliders['tempo x0.1s'].get() / 10
    rodas_msg.set(f'Robô {r}: andando {"para frente" if sentido > 0 else "de ré"}...')
    win.after(1000, lambda: _rodas_passo(r, v, v))


def rodas_parar():
    _teste['fim'] = 0.0
    for i in range(3):
        win.after(30 * i, lambda: _rodas_envia('stop', 0))


def rodas_grava():
    rodas_aplica()
    win.after(1000, lambda: _rodas_envia('motor.salva'))
    rodas_msg.set(f'Robô {rodas_robo.get()}: pedido de gravação enviado (a resposta aparece no rodapé)')


def rodas_padrao():
    r = rodas_robo.get()
    for nome, v in (('força esq', 100), ('força dir', 100), ('mín esq', 150), ('mín dir', 150)):
        paineis_rodas[r].sliders[f'r{r} {nome}'].update(v)
    _rodas_envia('motor.padrao')
    rodas_msg.set(f'Robô {r}: voltou ao padrão de fábrica')


rodas_frente_inv = BooleanVar(value=False)


def rodas_inverte_frente():
    r = rodas_robo.get()
    v = 1 if rodas_frente_inv.get() else 0
    if _rodas_envia(f'motor.frente {v}'):
        rodas_msg.set(f'Robô {r}: frente {"INVERTIDA" if v else "normal"}. Teste e depois GRAVAR NO ROBÔ.')


ttk.Checkbutton(aba_rodas, text='Frente invertida (marque se o TESTE FRENTE anda para trás)',
                variable=rodas_frente_inv, command=rodas_inverte_frente).pack(anchor='w', pady=(6, 0))
botoes_rodas = ttk.Frame(aba_rodas)
botoes_rodas.pack(fill='x', pady=(6, 0))
for _i, (_texto, _cmd) in enumerate([('TESTE FRENTE', lambda: rodas_teste(1)), ('TESTE RÉ', lambda: rodas_teste(-1)),
                                     ('Enviar ajustes', rodas_aplica), ('PARAR', rodas_parar),
                                     ('GRAVAR NO ROBÔ', rodas_grava), ('Padrão de fábrica', rodas_padrao)]):
    ttk.Button(botoes_rodas, text=_texto, padding=6, command=_cmd).grid(column=_i % 2, row=_i // 2, padx=2, pady=2,
                                                                         sticky='ew')
botoes_rodas.columnconfigure((0, 1), weight=1)
ttk.Label(aba_rodas, textvariable=rodas_msg, foreground='#00FF88', wraplength=370).pack(anchor='w', pady=4)

# Aba CONTROLE
aba_controle = nova_aba('Controle')
painel_pid = wg.panel('Controlador', aba_controle)
painel_pid.add_slider(0, 100, 'vel', 1, default=0, unit='%')
painel_pid.add_slider(0, 100, 'w', 2, default=0, unit='%')
painel_pid.add_slider(0, 100, 'kl', 3, default=18)
painel_pid.add_slider(0, 100, 'kth', 4, default=70)
painel_pid.add_slider(0, 100, 'Q_ball', 5, default=30)
painel_pid.add_slider(0, 100, 'Q_obs', 6, default=9)
painel_pid.add_slider(1, 100, 'Dmin', 7, default=50, unit='%')
painel_pid.add_slider(1, 1000, 'theta', 8, default=50, unit='%')
painel_pid.add_slider(1, 1000, 'raio', 9, default=50, unit='%')
encaixar(painel_pid.frame, anchor='w')
tag_pid = wg.tag(0, 0, aba_controle)
tag_pid.lable.configure(wraplength=370)
encaixar(tag_pid.frame, anchor='w')

# Aba ETIQUETAS (so usada no modo de deteccao ETIQUETAS)
aba_etiquetas = nova_aba('Etiquetas')
painel_etq = wg.panel('segmentação', aba_etiquetas)
painel_etq.add_slider(0, 255, 'S min', 1, default=86)
painel_etq.add_slider(0, 255, 'V min', 2, default=86)
painel_etq.add_slider(1, 100, 'area min', 3, default=20)
painel_etq.add_slider(0, 100, 'delta', 4, default=15)
encaixar(painel_etq.frame, anchor='w')
painel = SimpleNamespace(sliders={**painel_etq.sliders, **painel_campo.sliders})

colors_default = {'orange': 3, 'yellow': 14, 'green': 38, 'blue': 72, 'darkblue': 99, 'pink': 134, 'red': 180}
painel_cores = wg.panel('cores', aba_etiquetas)
for i, color in enumerate(colors_default):
    painel_cores.add_slider(0, 180, color, 1 + i, default=colors_default[color])
encaixar(painel_cores.frame, anchor='w', pady=(6, 0))

# Aba DADOS
aba_dados = nova_aba('Dados')
ball = wg.ball_tag(aba_dados, 0, 0, 50)
encaixar(ball.frame, anchor='w')
grade = ttk.Frame(aba_dados)
grade.pack(anchor='w', pady=4)
bot = {}
for coluna, time_cor in enumerate(('yellow', 'darkblue')):
    bot[time_cor] = []
    for i in range(3):
        cartao = wg.bot_tag(grade, 0, 0, 50, time_cor)
        cartao.frame.place_forget()
        cartao.frame.grid(column=coluna, row=i, padx=1, pady=1)
        bot[time_cor].append(cartao)

save = wg.save_image(0, 0, aba_dados)
encaixar(save.frame, anchor='w', pady=4)


def rec_step_call_default():
    if rec_step.can_write(True):
        rec_step.save_line([1, 2, 3, 'A'])


rec_step = wg.record(0, 0, aba_dados, rec_step_call_default)
encaixar(rec_step.frame, anchor='w')

# RODAPE: serial (ESP32 transmissor na USB) ================================
ttk.Label(rodape, text='ESP32 transmissor:').pack(side='left', padx=(0, 6))
serial = wg.serial_consol(0, 0, rodape)
encaixar(serial.frame, side='left')


def parar():
    piloto_pedido['modo'] = 'parar'
    mode.update('STOP')
    serial.tx.stop()


def fechar():
    salvar_config()
    serial.tx.println(PARADA)       # tambem devolve o PID do giroscopio aos valores de fabrica
    serial.tx.stop()
    win.destroy()


win.bind_all('<Escape>', lambda e: parar())
win.protocol('WM_DELETE_WINDOW', fechar)


# AJUSTES SALVOS ENTRE EXECUCOES ===========================================
def sliders_salvos():
    todos = {**painel.sliders, **painel_cores.sliders, **painel_pid.sliders, 'contraste': contraste,
             **painel_camera.sliders,
             **{nome: s for p in paineis_etq.values() for nome, s in p.sliders.items()},
             **{nome: s for p in [*paineis_rodas.values(), teste_rodas] for nome, s in p.sliders.items()}}
    # vel e w nunca voltam sozinhos: o robo nao pode se mexer ao abrir o programa
    return {nome: s for nome, s in todos.items() if nome not in ('vel', 'w')}


def ler_config():
    return {nome: s.get() for nome, s in sliders_salvos().items()}


def carregar_config():
    try:
        with open(CONFIG, encoding='utf-8') as f:
            dados = json.load(f)
        for nome, s in sliders_salvos().items():
            if nome in dados:
                s.update(int(dados[nome]))
    except (OSError, ValueError, TypeError):
        pass


def salvar_config():
    global config_salva
    atual = ler_config()
    if atual != config_salva:
        try:
            with open(CONFIG, 'w', encoding='utf-8') as f:
                json.dump(atual, f, indent=2)
            config_salva = atual
        except OSError as erro:
            print('[GUI] nao salvou os ajustes:', erro)


carregar_config()
config_salva = ler_config()


def loop():
    salvar_config()
    color_hue_min = [painel_cores.sliders[c].get() for c in painel_cores.sliders]
    color_hue_max = []
    color_hue_mean = []
    red_index = len(painel_cores.sliders) - 1
    for i, color in enumerate(painel_cores.sliders):
        if i == red_index:
            color_hue_max.append(color_hue_min[0])
            color_hue_mean.append(((180 + color_hue_min[i] + color_hue_max[i]) // 2) % 180)
        else:
            color_hue_max.append(color_hue_min[i + 1])
            color_hue_mean.append((color_hue_min[i] + color_hue_max[i]) // 2)
        painel_cores.sliders[color].color(wg.hue2ttkColor(color_hue_mean[-1]))

    VS_COLORS = {
        'MEAN': {color: color_hue_mean[i] for i, color in enumerate(painel_cores.sliders)},
        'MIN': {color: color_hue_min[i] for i, color in enumerate(painel_cores.sliders)},
        'MAX': {color: color_hue_max[i] for i, color in enumerate(painel_cores.sliders)}
    }

    VS_IN = {ajuste: painel.sliders[ajuste].get() for ajuste in painel.sliders}

    VS_OUT = {
        'monitor_camera': monitor_camera,
        'monitor_color': monitor_colors,
        'monitor_mask': monitor_mask,
        'BOTS': bot,
        'tag0': tag0,
        'tagHZ': tagHZ
    }

    return (VS_COLORS, VS_IN, VS_OUT)


VERDE, AMARELO, VERMELHO = '#00FF66', '#FFD000', '#FF5555'
_quadros = [0, time.time()]


def atualizar_estado(data):
    bola = data['ball']
    if bola['ok']:
        p = bola['pos'] / 10
        estado['bola'].configure(text=f"BOLA  x={p.real:5.1f}  y={p.imag:5.1f} cm", foreground=VERDE)
    else:
        estado['bola'].configure(text='BOLA  não encontrada', foreground=VERMELHO)

    nossos = data['team_yellow']
    if not nossos:
        estado['robo'].configure(text='ROBÔ  não encontrado', foreground=VERMELHO)
    else:
        r = next(iter(nossos.values()))
        p = r['pos'] / 10
        if r.get('orientation_ok', True):
            graus = r['orientation'] * 180 / 3.14159265
            estado['robo'].configure(text=f"ROBÔ  x={p.real:5.1f}  y={p.imag:5.1f} cm {graus:4.0f}°", foreground=VERDE)
        else:
            estado['robo'].configure(text='ROBÔ  marque a frente (aba Visão)', foreground=AMARELO)

    _quadros[0] += 1
    passado = time.time() - _quadros[1]
    if passado >= 1:
        estado['fps'].configure(text=f'FPS   {_quadros[0] / passado:.0f}', foreground='#bbbbbb')
        _quadros[0], _quadros[1] = 0, time.time()


# MINIMAPA: campo visto de cima, no estilo dos jogos de futebol (por cima da imagem, embaixo no meio)
campo_mm = [1175.0, 880.0]          # atualizado pelo main.py a cada quadro (tamanho real da imagem)
_mini = {'data': None}
mostra_minimapa = BooleanVar(value=True)
ttk.Checkbutton(barra, text='Minimapa', variable=mostra_minimapa).pack(side='left', padx=8)
_COR_NOSSO = {1: (40, 40, 230), 2: (200, 90, 255)}     # BGR: robo 1 vermelho, robo 2 rosa


def desenha_minimapa(data):
    _mini['data'] = data


def _minimapa(W):
    """Imagem BGR do minimapa com W px de largura (e a mascara do que e campo)."""
    data = _mini['data']
    cw, ch = max(campo_mm[0], 1), max(campo_mm[1], 1)
    S = 2                                           # desenha em dobro e reduz: linhas suaves
    w, h = W * S, int(W * ch / cw) * S
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = (52, 120, 58)
    for i in range(0, w, w // 8):                   # faixas do gramado
        if (i // (w // 8)) % 2:
            img[:, i:i + w // 8] = (46, 108, 52)
    B = (235, 235, 235)
    t = max(1, S)
    cv2.rectangle(img, (t, t), (w - 1 - t, h - 1 - t), B, t, cv2.LINE_AA)
    cv2.line(img, (w // 2, 0), (w // 2, h), B, t, cv2.LINE_AA)
    cv2.circle(img, (w // 2, h // 2), int(0.17 * h), B, t, cv2.LINE_AA)
    cv2.circle(img, (w // 2, h // 2), 2 * S, B, -1, cv2.LINE_AA)
    aw, ah = int(0.11 * w), int(0.46 * h)           # grande area dos dois lados
    gw, gh = int(0.045 * w), int(0.24 * h)          # pequena area
    for x0, sx in ((0, 1), (w - 1, -1)):
        cv2.rectangle(img, (x0, (h - ah) // 2), (x0 + sx * aw, (h + ah) // 2), B, t, cv2.LINE_AA)
        cv2.rectangle(img, (x0, (h - gh) // 2), (x0 + sx * gw, (h + gh) // 2), B, t, cv2.LINE_AA)
    if data:
        k = w / cw
        r = max(4 * S, int(38 * k))                 # robo de ~7,5 cm
        for time_ in ('team_blue', 'team_yellow'):
            for ident, rb in data.get(time_, {}).items():
                p = rb['pos'] * k
                c = (int(p.real), int(p.imag))
                cor = (60, 30, 20) if time_ == 'team_blue' else _COR_NOSSO.get(ident, (0, 200, 255))
                cv2.circle(img, c, r, cor, -1, cv2.LINE_AA)
                cv2.circle(img, c, r, (255, 255, 255), S, cv2.LINE_AA)
                v = rb.get('vector') or 0
                if rb.get('orientation_ok', True) and v:
                    v = complex(v)
                    cv2.line(img, c, (int(c[0] + v.real * r * 1.7), int(c[1] + v.imag * r * 1.7)),
                             (255, 255, 255), S, cv2.LINE_AA)
                if time_ == 'team_yellow':
                    cv2.putText(img, str(ident), (c[0] - 4 * S, c[1] - r - 3 * S), cv2.FONT_HERSHEY_SIMPLEX,
                                0.4 * S, (255, 255, 255), S, cv2.LINE_AA)
        bola = data.get('ball', {})
        if bola.get('ok'):
            p = bola['pos'] * k
            c = (int(p.real), int(p.imag))
            rb = max(3 * S, int(21 * k))
            cv2.circle(img, c, rb, (0, 215, 255), -1, cv2.LINE_AA)
            cv2.circle(img, c, rb, (20, 20, 20), S // 2 + 1, cv2.LINE_AA)
    return cv2.resize(img, (W, h // S), interpolation=cv2.INTER_AREA)


def atualiza_minimapa(rotulo):
    """Desenha o minimapa embaixo da imagem da camera (sem cobrir nada)."""
    if not mostra_minimapa.get():
        if getattr(rotulo, 'image', None) is not None:
            rotulo.configure(image='')
            rotulo.image = None
        return
    cw, ch = max(campo_mm[0], 1), max(campo_mm[1], 1)
    W = int(min(360, (MINI_H - 12) * cw / ch))
    mini = cv2.cvtColor(_minimapa(W), cv2.COLOR_BGR2RGB)
    mini = cv2.copyMakeBorder(mini, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=(255, 255, 255))
    foto = ImageTk.PhotoImage(Image.fromarray(mini))
    rotulo.configure(image=foto)
    rotulo.image = foto


def update_tags(data):
    atualizar_estado(data)
    try:
        desenha_minimapa(data)
    except Exception as e:                      # o minimapa nunca pode travar a visao
        print('[MINIMAPA]', e)
    if abas.tab(abas.select(), 'text').strip() != 'Dados':      # os cartoes so sao desenhados com a aba Dados aberta
        return
    ball.update_pack(data['ball'])
    vazio = {'id': 0, 'pos': 0, 'orientation': 0, 'dimension': 0, 'vector': 0, 'colors': ['orange', 'orange']}
    for team, team_key in (('darkblue', 'team_blue'), ('yellow', 'team_yellow')):
        keys = list(data[team_key].keys())
        for i in range(3):
            bot[team][i].update_pack(data[team_key][keys[i]] if len(keys) > i else vazio)
