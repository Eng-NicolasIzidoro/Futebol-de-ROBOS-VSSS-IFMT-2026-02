from tkinter import *
from tkinter import ttk
from tkinter.font import Font
from tkinter import filedialog as fd

try:
    from ttkthemes import ThemedTk
    HAS_TTKTHEMES = True
except ImportError:
    HAS_TTKTHEMES = False

import os
import time
from threading import Thread

import cv2
import numpy as np
from PIL import Image, ImageTk, ImageOps

FILE = os.path.abspath(__file__)
local_path = os.path.dirname(FILE) + os.sep


def constrain(x, MIN, MAX):
    if x <= MIN:
        return MIN
    if x >= MAX:
        return MAX
    return x


def hue2ttkColor(hue):
    color = cv2.cvtColor(np.array([[[hue, 255, 255]]], np.uint8), cv2.COLOR_HSV2RGB)
    return f"#{color[0][0][0]:02X}{color[0][0][1]:02X}{color[0][0][2]:02X}"


def tk_icon(w, h, path):
    img = Image.open(path)
    img = img.convert("RGBA").resize((w, h), Image.Resampling.LANCZOS)
    return ImageTk.PhotoImage(img)


class window:
    def __init__(self, title, width=1200, height=690, ico=None, theme='black', background='#222222') -> None:
        if HAS_TTKTHEMES:
            self.win = ThemedTk()
        else:
            self.win = Tk()
        self.win.geometry(f"{width}x{height}")
        self.win.title(title)
        self.win.configure(background=background)
        self.win.minsize(width=width, height=height)

        if ico is not None and os.path.exists(ico):
            try:
                self.win.iconbitmap(ico)
            except Exception:
                pass

        style = ttk.Style(self.win)
        if HAS_TTKTHEMES and "black" in self.win.get_themes():
            style.theme_use("black")
            themes_options2 = self.win.get_themes()
        else:
            themes_options2 = style.theme_names()

        def changer(t):
            style.theme_use(t)

        my_menu = Menu(self.win)
        self.win.config(menu=my_menu)
        theme_menu = Menu(my_menu)
        my_menu.add_cascade(label="themes", menu=theme_menu)

        for t in themes_options2:
            theme_menu.add_command(label=t, command=lambda t=t: changer(t))


class slider:
    def __init__(self, MIN, MAX, name, main_frame, row=0, length=200, default=None, unit='', border=3, lable_width=13) -> None:
        self.unit = unit
        self.MIN = MIN
        self.MAX = MAX
        self.name = name
        self.length = length
        self.frame = ttk.Frame(main_frame, border=border)
        self.str_var = StringVar()
        self.str_var.set(MIN if default is None else default)

        self.scale = ttk.Scale(
            self.frame, from_=MIN, to=MAX, orient=HORIZONTAL,
            length=self.length, variable=self.str_var,
            command=lambda s: self.update(int(float(s)))
        )
        self.btn_L = ttk.Button(self.frame, text="<", width=0, command=lambda: self.update(int(float(self.str_var.get())) - 1))
        self.btn_R = ttk.Button(self.frame, text=">", width=0, command=lambda: self.update(int(float(self.str_var.get())) + 1))
        self.label = ttk.Label(self.frame, text=f" {name}: {int(self.scale.get())}", foreground="white", background="#333333", width=lable_width)
        self.frame.grid(column=0, row=row, padx=0)
        self.btn_L.grid(column=0, row=0, padx=0)
        self.btn_R.grid(column=1, row=0, padx=0)
        self.scale.grid(column=2, row=0, padx=6)
        self.label.grid(column=3, row=0, padx=3)

    def update(self, val):
        self.str_var.set(constrain(val, self.MIN, self.MAX))
        self.label.configure(text=f" {self.name}: {int(self.scale.get())}{self.unit}")

    def get(self):
        return int(self.scale.get())

    def color(self, txt_color):
        self.label.configure(foreground=txt_color)

    def set(self, x):
        self.str_var.set(constrain(x, self.MIN, self.MAX))


class panel:
    def __init__(self, name, main_frame, x=0, y=0) -> None:
        self.name = name
        self.frame = ttk.Frame(main_frame, border=4)
        self.str_var = StringVar()
        self.frame.place(x=x, y=y)
        ttk.Label(self.frame, text=name, foreground="white", justify=LEFT).grid(row=0)
        self.sliders = {}
        self.buttons = {}

    def add_slider(self, MIN, MAX, name, row=0, length=200, default=None, unit=''):
        self.sliders[name] = slider(MIN, MAX, name, self.frame, row=row, length=length, default=default, unit=unit,
                                    lable_width=max(13, len(name) + 6 + len(unit)))


class tag:
    def __init__(self, x, y, root) -> None:
        self.x = x
        self.y = y
        self.f1 = Font(size=12, weight="normal", slant="roman", underline=0, overstrike=0)
        self.frame = ttk.Frame(root, padding=5)
        self.frame.place(x=x, y=y)
        self.lable = ttk.Label(self.frame, text='')
        self.lable.grid(column=0, row=0)

    def set(self, txt):
        self.lable.configure(text=txt)


class monitor:
    def __init__(self, x, y, w, h, title, root) -> None:
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.title = title
        self.f1 = Font(size=12, weight="normal", slant="roman", underline=0, overstrike=0)
        self.frame_tela = ttk.Frame(root, padding=5)
        self.frame_tela.place(x=x, y=y)
        self.tela_title = ttk.Label(self.frame_tela, text=title, foreground="white", justify=CENTER, font=self.f1)
        self.tela_lable = ttk.Label(self.frame_tela, text=title)
        self.tela_title.grid(column=0, row=0)
        self.tela_lable.grid(column=0, row=1)

    def update(self, img):
        img = cv2.resize(img, (self.w, self.h))
        image = Image.fromarray(img)
        pic = ImageTk.PhotoImage(image)
        self.tela_lable.configure(image=pic)
        self.tela_lable.image = pic

    def update_hsv(self, hsv):
        self.update(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB))

    def update_BGR(self, bgr):
        self.update(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))

    def update_mask(self, img):
        blank = np.zeros((*img.shape, 3), np.uint8)
        blank[:, :] = [255, 255, 255]
        img = cv2.bitwise_and(blank, blank, mask=img)
        self.update(img)


class video_thread:
    def __init__(self, src=0, api=cv2.CAP_ANY):
        self.Flag_running = False
        self.cap = cv2.VideoCapture(src, api)
        self.exposicao_aplicada = None
        if api == cv2.CAP_DSHOW:
            # Logitech C920e: 640x480 MJPG a 30 fps. Com exposicao automatica ela cai para 15 fps
            # em luz fraca; a exposicao fixa e o ganho vem da aba Visao (ajusta_exposicao).
            self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self.cap.set(cv2.CAP_PROP_FPS, 30)
        else:
            self.cap.set(cv2.CAP_PROP_FPS, 120)
        (self.grabbed, self.frame) = self.cap.read()
        self.Flag_on = bool(self.grabbed)
        self.n = 0

    def start(self):
        self.Flag_on = True
        Thread(target=self.update, args=(), daemon=True).start()

    def update(self):
        self.Flag_running = True
        self.Flag_on = True
        while self.Flag_on:
            (self.ret, frame) = self.cap.read()
            if self.ret:
                self.frame = frame
                self.n += 1
                self.total = getattr(self, 'total', 0) + 1
        self.Flag_running = False

    def read(self):
        self.n = 0
        return self.frame

    def ajusta_exposicao(self, exposicao, ganho):
        """exposicao: None = automatica, ou -10..-3 (2^x s; -6 = 1/64 s). ganho: 0..255."""
        if (exposicao, ganho) == self.exposicao_aplicada:
            return
        self.exposicao_aplicada = (exposicao, ganho)
        if exposicao is None:
            self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)
        else:
            self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
            self.cap.set(cv2.CAP_PROP_EXPOSURE, exposicao)
            self.cap.set(cv2.CAP_PROP_GAIN, ganho)

    def stop(self):
        self.Flag_on = False

    def available(self):
        return self.n


class Camera:
    def __init__(self, x, y, title, root) -> None:
        self.x = x
        self.y = y
        self.title = title
        self.changing = True
        self.Flag_flip = False

        self.frame = ttk.Frame(root, border=2)
        self.adds_ip = StringVar()
        self.camera_source = ttk.OptionMenu(self.frame, self.adds_ip, '0', *[0, 1, 2, 'IP', 'image'], command=self.start)
        self.camera_ip = ttk.Entry(self.frame, width=30, font=Font(size=10))
        self.camera_ip.insert(0, 'http://192.168.1.11:8080/video')

        self.frame.place(x=x, y=y)
        ttk.Label(self.frame, text=self.title, font=Font(size=12)).grid(column=0, row=0, padx=3)
        self.camera_source.grid(column=1, row=0, padx=3)
        ttk.Label(self.frame, text="IP", font=Font(size=12)).grid(column=2, row=0, padx=3)
        self.camera_ip.grid(column=3, row=0, padx=3)

        def flip():
            self.Flag_flip = not self.Flag_flip
            if self.mode == 'image':
                self.img = cv2.flip(self.img, 1)

        ttk.Button(self.frame, text='Flip', width=0, command=flip).grid(column=4, row=0, padx=3)

        self.playing = False

        def play_pause():
            self.playing = not self.playing

        self.btn_play = ttk.Button(self.frame, text='Stop', width=0, command=play_pause)
        self.btn_play.grid(column=5, row=0)

        self.img = np.zeros((360, 640, 3), np.uint8)
        self.start(0)

    def close(self):
        if hasattr(self, 'cap'):
            self.cap.stop()

    def start(self, mode=0):
        self.changing = True
        self.ok = False
        self.mode = mode
        self.src = 0
        self.playing = True
        self.close()

        if self.mode == 'image':
            filetypes = (('image files', '*.png *.jpg *.bmp'), ('All files', '*.*'))
            self.src = fd.askopenfilename(title='Open a file', initialdir=local_path, filetypes=filetypes)
            if len(self.src) > 0:
                # imdecode: cv2.imread falha em pastas com acento ("Area de Trabalho")
                foto = cv2.imdecode(np.fromfile(self.src, np.uint8), cv2.IMREAD_COLOR)
                if foto is not None:
                    self.img = foto
                    self.ok = True
        else:
            if self.mode == 'IP':
                self.src = self.camera_ip.get()
                api = cv2.CAP_FFMPEG
            else:
                self.src = self.mode
                api = cv2.CAP_DSHOW

            self.cap = video_thread(self.src, api)
            if self.cap.Flag_on:
                self.cap.start()
                self.ok = True

        self.changing = False

    def read(self):
        if self.mode != 'image':
            if not self.changing and self.playing and hasattr(self, 'cap') and self.cap.Flag_on:
                self.img = self.cap.read()
                if self.Flag_flip:
                    self.img = cv2.flip(self.img, 1)
        return self.img


class serial_consol:
    def __init__(self, x, y, root):
        import Serial.transmissor as tx
        self.tx = tx
        self.frame = ttk.Frame(root, border=2)
        self.frame_com = ttk.Frame(self.frame, border=2)
        self.frame_send = ttk.Frame(self.frame, border=2)

        self.port_list = ['x']
        self.porta = StringVar()
        self.PORTAS = ttk.OptionMenu(self.frame_com, self.porta, self.port_list[0], *self.port_list, command=self.connect)
        self.BTN_REFRESH = ttk.Button(self.frame_com, text="REFRESH", command=self.refresh)
        self.BTN_SEND = ttk.Button(self.frame_send, text="SEND", width=0, command=self.send)
        self.MSG = ttk.Entry(self.frame_send, width=45)
        self.MSG.insert(0, 'help')
        self.status = StringVar(value='Desconectado')
        self.STATUS = ttk.Label(self.frame_send, textvariable=self.status, width=35)

        self.refresh()

        self.frame.place(x=x, y=y)
        self.frame_com.grid(column=1, row=0)
        self.frame_send.grid(column=0, row=0)

        self.PORTAS.grid(row=0, column=0)
        self.BTN_REFRESH.grid(row=0, column=1)
        self.MSG.grid(row=0, column=2, padx=3)
        self.BTN_SEND.grid(row=0, column=3)
        self.STATUS.grid(row=0, column=4, padx=3)
        root.after(100, self.poll_rx)

    def send(self):
        msg = self.MSG.get().strip()
        if not msg:
            return
        if self.tx.host is None:
            self.status.set('Sem conexao serial')
            return
        if self.tx.println(msg) is False:
            self.status.set('Falha ao enviar; confira a porta')
        else:
            self.status.set(f'TX: {msg[:35]}')

    def connect(self, p):
        try:
            connected = self.tx.begin(p)
            self.status.set(f'Conectado: {p}' if connected else 'Desconectado')
        except (OSError, self.tx.serial.SerialException) as error:
            self.status.set(f'Erro serial: {error}')
        self.refresh()

    def refresh(self):
        self.port_list = self.tx.list_ports()
        if len(self.port_list) == 0:
            self.port_list = ['x']
        self.PORTAS.set_menu(None, *self.port_list)

    def poll_rx(self):
        host = self.tx.host
        if host is not None and host.is_open and host.in_waiting:
            try:
                message = host.read(host.in_waiting).decode('utf-8', errors='replace').strip()
                if message:
                    print('[RX]', message.replace('\r', ''), flush=True)     # fica no registro do console
                    # varias linhas num rotulo so o deixam altissimo e empurram a imagem: mostra a ultima
                    self.status.set(message.splitlines()[-1].strip()[-80:])
            except (OSError, self.tx.serial.SerialException) as error:
                self.status.set(f'Erro serial: {error}')
                self.tx.host = None
        self.frame.after(100, self.poll_rx)


class save_image:
    def __init__(self, x, y, root, path=local_path):
        self.path = path
        self.Flag_save_img = False

        def save_img():
            self.Flag_save_img = True

        self.frame = ttk.Frame(root)
        ttk.Button(self.frame, text='save images', command=save_img).grid(column=0, row=0)
        self.name = ttk.Entry(self.frame)
        self.frame.place(x=x, y=y)
        self.name.grid(column=1, row=0)

    def save(self, img, mask=None):
        img_dir = os.path.join(self.path, 'images')
        os.makedirs(img_dir, exist_ok=True)
        self.Flag_save_img = False
        # imencode + tofile: cv2.imwrite falha em pastas com acento
        cv2.imencode('.png', img)[1].tofile(os.path.join(img_dir, f'{self.name.get()}_cap.png'))
        if mask is not None:
            cv2.imencode('.png', mask)[1].tofile(os.path.join(img_dir, f'{self.name.get()}_mask.png'))

    def loop(self, img, mask=None):
        if self.Flag_save_img:
            self.save(img, mask)


class record:
    def __init__(self, x, y, root, call, path=local_path, dt=50):
        self.dt = dt
        w = 20
        self.icon_play = tk_icon(w, w, os.path.join(path, 'images', 'icons', 'play-big.png'))
        self.icon_stop = tk_icon(w, w, os.path.join(path, 'images', 'icons', 'stop-big.png'))

        self.path = path
        self.Flag_save = False
        self.call = call

        self.frame = ttk.Frame(root)
        self.frame1 = ttk.Frame(self.frame)
        self.frame2 = ttk.Frame(self.frame)
        self.btn = ttk.Button(self.frame1, width=0, padding=0, image=self.icon_play, command=self.change)
        self.name = ttk.Entry(self.frame1, width=10)
        self.time = ttk.Entry(self.frame1, width=7)
        self.time.insert(0, '500')

        self.voltage = slider(0, 100, 'step', self.frame2, length=50, default=50, border=2, unit='%', lable_width=11)

        self.bar = ttk.Progressbar(self.frame2, orient='horizontal', mode='determinate', length=150)
        self.bar.grid(column=1, row=0)

        self.frame.place(x=x, y=y)
        self.frame1.grid(column=0, row=0)
        self.btn.grid(column=0, row=0, padx=2)
        ttk.Label(self.frame1, text='name:', font=Font(size=9)).grid(column=1, row=0, padx=3)
        self.name.grid(column=2, row=0, padx=2)
        ttk.Label(self.frame1, text='time:', font=Font(size=9)).grid(column=3, row=0, padx=3)
        self.time.grid(column=4, row=0, padx=2)
        self.frame2.grid(column=0, row=1, padx=2)

        self.n = 0
        self.time_ini = time.time()

    def change(self):
        self.Flag_save = not self.Flag_save
        if self.Flag_save:
            self.n = 0
            self.time_ini = time.time()
            self.btn.config(image=self.icon_stop)
            self.file_name = f'{self.name.get() or "step_log"}.txt'
            self.f = open(self.file_name, "a", encoding="utf-8")
            self.f.write("n,time,data\n")
            self.total_time = max(int(self.time.get()), 5)
            self.ID = self.frame.after(self.dt, self.call)
        else:
            if hasattr(self, 'f') and not self.f.closed:
                self.frame.after_cancel(self.ID)
                self.f.close()
            self.btn.config(image=self.icon_play)

    def can_write(self, call=False):
        if not hasattr(self, 'f') or self.f.closed:
            return False
        if call:
            self.ID = self.frame.after(self.dt, self.call)
        return True

    def save_line(self, lst):
        if self.can_write():
            data = ','.join(map(str, lst))
            dt = int(1000 * (time.time() - self.time_ini))
            self.f.write(f'{self.n},{dt},{data}\n')
            self.bar['value'] = int(100 * (dt / self.total_time))
            self.n += 1
            if dt > self.total_time:
                self.change()

    def save_lable(self, lst):
        if self.can_write():
            data = ','.join(map(str, lst))
            self.f.write(f'N,time,{data}\n')


generic_color_hue = {
    'orange': 12,
    'yellow': 28,
    'green': 55,
    'blue': 85,
    'darkblue': 116,
    'pink': 151,
    'red': 178
}


class bot_tag:
    def __init__(self, root, x, y, w, team, colors_hue=generic_color_hue) -> None:
        self.x = x
        self.y = y
        self.w = w
        self.time = team
        self.colors_hue = colors_hue

        self.frame = ttk.Frame(root, border=3, padding=2, relief='solid')
        self.frame.place(x=x, y=y)

        self.tag = ttk.Label(self.frame, text=team)
        self.tag.grid(column=0, row=0)

        self.text = ttk.Frame(self.frame, padding=5)
        self.text.grid(column=1, row=0)
        self.f1 = Font(size=9)
        self.label_pos = ttk.Label(self.text, justify='left', font=self.f1)
        self.label_theta = ttk.Label(self.text, justify='left', font=self.f1)
        self.label_LW = ttk.Label(self.text, justify='left', font=self.f1)
        self.label_pos.grid(column=0, row=0)
        self.label_theta.grid(column=0, row=1)
        self.label_LW.grid(column=0, row=2)

        self.update(0, 0, 0, 0, 0, [team, team])

    def update(self, x, y, theta, w, h, tag_colors, bot_id=None, colors_hue=None):
        if colors_hue is not None:
            self.colors_hue = colors_hue
        team_hue = self.colors_hue[self.time]
        img = np.zeros((self.w, self.w, 3), np.uint8)
        img[0:self.w // 2, 0:] = [team_hue, 255, 255]
        img[self.w // 2:self.w, 0:self.w // 2] = [self.colors_hue[tag_colors[0]], 255, 255]
        img[self.w // 2:self.w, self.w // 2:self.w] = [self.colors_hue[tag_colors[1]], 255, 255]
        text_color = (0, 0, 0) if self.time == 'yellow' else (60, 255, 255)
        cv2.putText(img, f'ID:{bot_id}', (3, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, text_color, 1, cv2.LINE_AA)
        img = cv2.cvtColor(img, cv2.COLOR_HSV2RGB)
        pic = ImageTk.PhotoImage(Image.fromarray(img))
        self.tag.configure(image=pic)
        self.tag.image = pic
        self.label_pos.configure(text=f"(x,y): ({int(x)},{int(y)})")
        self.label_theta.configure(text=f"Theta: {int(theta)}°")
        self.label_LW.configure(text=f"(W,H): ({int(w)},{int(h)})")

    def update_pack(self, pack):
        self.update(
            pack['pos'].real,
            pack['pos'].imag,
            pack['orientation'] * (180 / np.pi),
            pack['dimension'].real,
            pack['dimension'].imag,
            pack['colors'],
            pack['id']
        )


class ball_tag:
    def __init__(self, root, x, y, w, colors_hue=generic_color_hue, image_path=os.path.join(local_path, 'images', 'vsss_ball.png')) -> None:
        self.x = x
        self.y = y
        self.w = w
        self.colors_hue = colors_hue
        self.image_path = image_path

        self.frame = ttk.Frame(root, border=3, padding=2, relief='solid')
        self.frame.place(x=x, y=y)

        self.tag = ttk.Label(self.frame)
        self.tag.grid(column=0, row=0)

        self.text = ttk.Frame(self.frame, padding=5)
        self.text.grid(column=1, row=0)
        self.f1 = Font(size=9)
        self.label_pos = ttk.Label(self.text, justify='left', font=self.f1)
        self.label_R = ttk.Label(self.text, justify='left', font=self.f1)
        self.label_pos.grid(column=0, row=0)
        self.label_R.grid(column=0, row=1)

        img = Image.open(self.image_path)
        # Corrigido de Image.ANTIALIAS para Image.Resampling.LANCZOS (Pillow 10+)
        img = img.resize((self.w, self.w), Image.Resampling.LANCZOS)
        pic = ImageTk.PhotoImage(img)
        self.tag.configure(image=pic)
        self.tag.image = pic

        self.update(0, 0, 0)

    def update(self, x, y, R):
        self.label_pos.configure(text=f"(x,y): ({int(x)},{int(y)})")
        self.label_R.configure(text=f"(R): ({int(R)})")

    def update_pack(self, pack):
        self.update(
            pack['pos'].real,
            pack['pos'].imag,
            pack['dimension'].real
        )


class mode_selection:
    def __init__(self, root, x, y, w, title, options, images, text_size=8, images_path=os.path.join(local_path, 'images', 'icons') + os.sep) -> None:
        self.x = x
        self.y = y
        self.w = w
        self.images_path = images_path
        self.images = images
        self.options = options

        self.frame = ttk.Frame(root, border=1, padding=3, relief='solid')
        self.frame.place(x=x, y=y)

        self.lable_select_txt = ttk.Label(self.frame, padding=0, text=title, justify='center', anchor='center', font=Font(weight='bold', size=text_size))
        self.lable_select_txt.grid(column=0, columnspan=len(options) + 1, row=2)

        self.opt_l_name = {}
        self.opt_l_img = {}
        self.select = ''

        for i, name in enumerate(options):
            self.opt_l_name[name] = ttk.Label(self.frame, text=name, border=1, padding=1, font=Font(weight='bold', size=text_size), justify='center', anchor='center')
            self.opt_l_img[name] = ttk.Button(self.frame, command=lambda s=name: self.update(s), padding=3)
            self.opt_l_name[name].grid(column=i + 1, row=0)
            self.opt_l_img[name].grid(column=i + 1, row=1)
        self.update(options[0])

    def update(self, opt):
        self.select = opt
        for i, name in enumerate(self.options):
            img = Image.open(os.path.join(self.images_path, self.images[i]))
            if name != opt:
                img = ImageOps.grayscale(img)
            # Corrigido de Image.ANTIALIAS para Image.Resampling.LANCZOS (Pillow 10+)
            img = img.convert("RGBA").resize((self.w, self.w), Image.Resampling.LANCZOS)
            self.opt_l_name[name].config(foreground='white' if name != opt else '#00FF00')
            pic = ImageTk.PhotoImage(img)
            self.opt_l_img[name].configure(image=pic)
            self.opt_l_img[name].image = pic

    def read(self):
        return self.select

