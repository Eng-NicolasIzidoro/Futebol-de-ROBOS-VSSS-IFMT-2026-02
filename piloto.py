"""Piloto automatico "da um toque e olha": leva o robo ate a bola usando so a camera.

Nao usa o giroscopio. Cada movimento e um pulso curto, seguido de uma pausa em que a
camera mede o que aconteceu; a forca e a duracao do pulso seguinte se ajustam sozinhas.

Convencao da imagem: metros, x para a direita, y para baixo, angulo positivo = horario.
passo() devolve (vl, vr): PWM dos motores A e B.

Modos:
  'testar' - descobre para que lado o robo gira e anda com cada comando
  'ir'     - vai ate a bola (so depois de um teste aprovado)
  'empurrar' - chega alinhado e empurra a bola ate ela sair uns 7 cm do lugar
  'gol'      - contorna a bola, fica atras dela e empurra ate o gol (self.gol / self.campo)
"""
import math
import time

CHEGOU = 0.095          # distancia centro do robo -> centro da bola (m)
PERDEU_ROBO = 2.0       # s sem ver o robo antes de desistir
PERDEU_BOLA = 2.0       # s usando a ultima posicao da bola
TEMPO_MAX = 40.0        # s
PAUSA = 0.70            # s parado entre pulsos (atraso da camera e embalo)
PULSOS_TESTE = 20
EMPURRAO = 0.07         # a bola precisa sair isso do lugar inicial (m)
LINHA_GOL = 0.07        # distancia da linha do gol ate a borda da imagem (m)
MEIA_TRAVE = 0.12       # meia largura do gol (m)
# Duracao dos toques (s). O firmware sobe o PWM em rampa (~150 ms ate o maximo): toques
# muito curtos nao chegam a mover o robo. Aumentar se o teste falhar com "nao girou".
PULSO_GIRO_TESTE = 0.15
PULSO_FRENTE_TESTE = 0.15
GIRO_MIN = 0.05
GIRO_MAX = 0.12          # toque de giro mais longo (evita rodopiar)
FRENTE_MIN = 0.10
TOQUE_MIN = 0.07        # s: o radio precisa de ~70 ms entre o move e o stop
TEMPO_RE = 0.4          # s de re quando o robo some (encostado na borda)
FUGAS_MAX = 3
ATRASO_GIRO = 0.25      # s entre a camera ver e o robo parar de girar (previsao do giro)
GIRO_PARADO = 100       # graus: so gira parado no lugar com erro maior que isso
SAI_GIRO = 60           # graus: abaixo disso sai andando e termina o giro em curva
CURVA_TOTAL = 60        # graus de erro para a curva mais fechada
ALINHADO = 8            # graus: erro aceito para comecar a andar
GANHO_GIRO = 3.0        # graus/s de giro desejado por grau de erro
GANHO_W = 3.0           # quanto a forca muda por (graus/s de diferenca) x segundo
GIRO_W_MIN = 40         # graus/s: giro mais lento (perto do alvo)
GIRO_W_MAX = 200        # graus/s: giro mais rapido (longe do alvo)
GANHO_RUMO = 2.5        # PWM de correcao por grau de erro andando
BORDA = 0.045           # no modo gol, para se o centro do robo chegar a isso da borda (m)


def normaliza(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def media(v):
    return sum(v) / len(v) if v else 0.0


def limita(x, lo, hi):
    return max(lo, min(hi, x))


def trave(lado, campo, linha=LINHA_GOL):
    """Gol num lado da imagem: ((x, y) de um poste, do outro, ponto de mira alem da linha)."""
    w, h = campo
    if lado in ("cima", "baixo"):
        y, mira = (linha, 0.0) if lado == "cima" else (h - linha, h)
        return (w / 2 - MEIA_TRAVE, y), (w / 2 + MEIA_TRAVE, y), (w / 2, mira)
    x, mira = (linha, 0.0) if lado == "esquerda" else (w - linha, w)
    return (x, h / 2 - MEIA_TRAVE), (x, h / 2 + MEIA_TRAVE), (mira, h / 2)


def entrou(bola, lado, campo, folga=0.0, linha=LINHA_GOL):
    """A bola passou da linha do gol, entre os postes? folga aproxima a linha do meio."""
    a, b, _ = trave(lado, campo, linha)
    x, y = bola
    if lado == "cima":
        return y <= a[1] + folga and a[0] <= x <= b[0]
    if lado == "baixo":
        return y >= a[1] - folga and a[0] <= x <= b[0]
    if lado == "esquerda":
        return x <= a[0] + folga and a[1] <= y <= b[1]
    return x >= a[0] - folga and a[1] <= y <= b[1]


def distancia_trecho(p, a, b):
    """Distancia do ponto p ao trecho a-b (numeros complexos)."""
    ab = b - a
    k = limita(((p - a) * ab.conjugate()).real / (abs(ab) ** 2 or 1), 0, 1)
    return abs(p - (a + k * ab))


# Devolve o PID do giroscopio aos valores de fabrica do firmware (o comando direto os altera)
USA_MOVE = True
INTERVALO_RADIO = 0.07  # s minimos entre dois comandos pelo radio
PARADA = "pid.auto 0 stop pid_w.kp 100 pid_w.ki 1500 pid_w.kd 0.8 pid_w.I 0 pid_w.I_MAX 1"


def comando_direto(vl, vr):
    """PWM direto em cada motor, sem o giroscopio e com a parada automatica de 500 ms do pid.auto.

    Zera o PID e usa o termo integral como a diferenca entre as rodas; (lin, dif) sao
    escolhidos para que a mistura do firmware devolva exatamente (vl, vr).
    """
    vl, vr = int(limita(vl, -1023, 1023)), int(limita(vr, -1023, 1023))
    media = int((vl + vr) / 2)
    if abs(media) < 200:
        lin = media
    else:
        lin = max(vl, vr) if media > 0 else min(vl, vr)
    # Firmware robo_esp32_devkit: "move vl vr" liga cada roda direto (sem giroscopio) e o robo
    # para sozinho 0,3 s depois do ultimo comando. O truque antigo com o PID fica so para o S3.
    if USA_MOVE:
        return f"move {vl} {vr}"
    return (f"pid_w.kp 0 pid_w.kd 0 pid_w.ki 1 pid_w.I_MAX 2100 pid_w.I {vl - vr} "
            f"pid.auto 1 pid.auto_speed {lin} pid.auto_angle 0")


LIMITE_VIRA = 25        # graus: atras da bola, gira parado ate ficar assim de frente para o gol
MEMORIA = "piloto_memoria.json"     # o que cada robo aprendeu, guardado entre corridas e entre dias
APRENDIDO = ("testado", "p_giro", "p_frente", "sinal_giro", "sinal_frente", "inv_b", "taxa", "ganho_curva", "tempo_re")


class Piloto:
    def __init__(self):
        self.vel = 600          # forca maxima (PWM)
        self.testado = False
        self.ativo = False
        self.modo = ""
        self.status = "parado"
        self.gol, self.campo, self.linha = "cima", (0.72, 0.54), LINHA_GOL
        self.zera_aprendizado()

    def zera_aprendizado(self):
        self.p_giro, self.p_frente = 400, 400
        self.sinal_giro = self.sinal_frente = 1     # descobertos no teste
        self.taxa = 700.0                           # graus por segundo de pulso de giro
        self.ajuste = 0.0                           # compensa uma roda mais fraca (PWM)
        self.inv_b = 1                              # -1 se um motor esta ligado ao contrario
        self.ganho_curva = 0.9                      # forca da curva andando (ajustada sozinha)
        self.tempo_re = 0.35                        # quanto de re para destravar (ajustado sozinho)
        self.taxa_lado = {1: self.taxa, -1: self.taxa}
        self.tempos = []                            # quanto tempo levou para chegar nas ultimas corridas

    # MEMORIA ---------------------------------------------------------------
    def _arquivo(self):
        import os
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), MEMORIA)

    def carrega(self, robo_id):
        """Troca para o que o robo robo_id ja aprendeu (ou comeca do zero)."""
        import json
        self.robo_id = robo_id
        self.testado = False
        self.zera_aprendizado()
        try:
            dados = json.load(open(self._arquivo(), encoding="utf-8")).get(str(robo_id))
        except (OSError, ValueError):
            dados = None
        if dados:
            for k in APRENDIDO:
                if k in dados:
                    setattr(self, k, dados[k])
            self.taxa_lado = {1: dados.get("taxa+", self.taxa), -1: dados.get("taxa-", self.taxa)}
            self.tempos = dados.get("tempos", [])[-20:]

    def guarda(self):
        import json
        rid = getattr(self, "robo_id", None)
        if rid is None:
            return
        try:
            tudo = json.load(open(self._arquivo(), encoding="utf-8"))
        except (OSError, ValueError):
            tudo = {}
        d = {k: getattr(self, k) for k in APRENDIDO}
        d.update({"taxa+": round(self.taxa_lado[1], 1), "taxa-": round(self.taxa_lado[-1], 1),
                  "tempos": [round(t, 2) for t in self.tempos[-20:]]})
        tudo[str(rid)] = d
        try:
            with open(self._arquivo(), "w", encoding="utf-8") as f:
                json.dump(tudo, f, indent=1)
        except OSError:
            pass

    def _aprende_corrida(self, chegou, agora):
        """Depois de cada corrida: ajusta a curva pelo ziguezague e guarda o tempo."""
        if self.trocas_lado >= 3:                   # ziguezagueou: curva forte demais
            self.ganho_curva = limita(self.ganho_curva * 0.85, 0.35, 1.6)
        elif self.erro_teimoso > 1.0 and self.trocas_lado == 0:   # demorou a corrigir o rumo: curva fraca
            self.ganho_curva = limita(self.ganho_curva * 1.12, 0.35, 1.6)
        if chegou:
            self.tempos = (self.tempos + [agora - self.t_corrida])[-20:]
        self.guarda()

    def inicia(self, modo, agora):
        if modo != "testar" and not self.testado:
            self.status = "faça o teste de movimento primeiro"
            return False
        if modo == "testar":
            self.testado = False
            self.zera_aprendizado()
        self.modo, self.ativo = modo, True
        self.t0 = self.visto_robo = self.visto_bola = agora
        self.bola = None
        self.pulso = None               # (tipo, vl, vr, fim, duracao, pose antes)
        self.pronto = agora + (0.1 if modo == "ir" else PAUSA)
        self.etapa = "giro"
        self.pulsos = 0
        self.fuga_ate, self.fugas, self.achado_desde = None, 0, agora
        self.colado = False
        self.gol_marcado, self.gols = False, 0
        self.re_ate, self.preso_ref, self.ultimo_cmd, self.presos = 0.0, (0j, agora, 0.0), (0, 0), 0
        self.ultima_re = -10.0
        self.virando_desde = 0.0
        self.fase, self.th_ant, self.w_est, self.u_giro = "alinhar", None, 0.0, 0.0
        self.passou, self.toque_fim, self.w_pico, self.erro_ant = 0, None, 0.0, None
        self.giro_acum, self.ao_contrario = 0.0, 0
        if modo == "testar":
            self.taxa_lado = {1: self.taxa, -1: self.taxa}
        self.t_corrida, self.trocas_lado, self.erro_teimoso, self.lado_curva = agora, 0, 0.0, 0
        self.log = []
        self.giro_min = getattr(self, "giro_min", None) or self.p_giro
        self.bola_inicial = None
        self.sem_mexer = 0
        self.empurrando = False
        self.status = {"testar": "testando...", "ir": "indo até a bola...",
                       "empurrar": "indo empurrar a bola...", "gol": "indo fazer o gol...",
                       "seguir": "atacando: atrás da bola e empurra para o gol (Esc sai)"}[modo]
        return True

    def para(self, motivo):
        if self.ativo:
            self.ativo = False
            if self.modo in ("ir", "seguir"):
                self._aprende_corrida(motivo.startswith("CHEGOU"), time.perf_counter())
                if motivo.startswith("CHEGOU") and self.tempos:
                    motivo += f" em {self.tempos[-1]:.1f} s (média {media(self.tempos[-5:]):.1f} s)"
            elif self.modo == "testar":
                self.guarda()
            self.status = motivo
            if getattr(self, "log", None):
                try:
                    import os
                    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "piloto_log.csv"), "w") as f:
                        f.write("t;x;y;ang;fase;w;vl;vr;taxa+;taxa-;sinal\n" + "\n".join(self.log) + f"\n# {motivo}\n")
                except OSError:
                    pass

    def passo(self, agora, robo, bola):
        """robo: (x, y, angulo) ou None | bola: (x, y) ou None."""
        if not self.ativo:
            return 0, 0
        if self.modo != "seguir" and agora - self.t0 > (60.0 if self.modo == "gol" else TEMPO_MAX):
            self.para("parado: passou do tempo limite")
            return 0, 0
        if bola is not None:
            self.bola, self.visto_bola = bola, agora
        if robo is None:
            # sumiu (ex.: encostou de frente na borda e a camera nao ve a etiqueta): da re e procura de novo
            if self.modo != "testar" and agora - self.visto_robo > 0.25:
                if self.fuga_ate is not None and agora > self.fuga_ate + 0.5:
                    self.fuga_ate = None                    # a re anterior nao resolveu: tenta outra
                if self.fuga_ate is None and self.fugas < FUGAS_MAX:
                    self.fuga_ate, self.fugas = agora + TEMPO_RE, self.fugas + 1
                if self.fuga_ate is not None and agora < self.fuga_ate:
                    self.status = f"perdi o robô de vista: dando ré ({self.fugas}/{FUGAS_MAX})"
                    re = -self.p_frente * self.sinal_frente
                    return int(re), int(re * self.inv_b)
            if self.modo == "seguir" and self.fugas >= FUGAS_MAX:
                self.status = "seguir: não vejo o robô, esperando ele aparecer"
            elif agora - self.visto_robo > PERDEU_ROBO + (TEMPO_RE + 0.5) * self.fugas:
                self.para("parado: perdi o robô de vista")
            return 0, 0
        if self.fuga_ate is not None:                       # achou de novo depois da re
            self.fuga_ate, self.th_ant = None, None
        if agora - self.visto_robo < 0.1 and agora - getattr(self, "achado_desde", agora) > 1.5:
            self.fugas = 0                                  # visto ha um tempo: zera as tentativas
        if agora - self.visto_robo > 0.2:
            self.achado_desde = agora
        self.visto_robo = agora
        if self.modo == "gol":
            x, y, _ = robo
            if not (BORDA < x < self.campo[0] - BORDA and BORDA < y < self.campo[1] - BORDA):
                self.para("parado: o robô chegou na borda")
                return 0, 0
            if bola is not None and entrou(bola, self.gol, self.campo, 0.0, self.linha):
                self.para("GOL!")
                return 0, 0

        if self.pulso and agora < self.pulso[3]:
            return self.pulso[1], self.pulso[2]
        if agora < self.pronto:
            return 0, 0

        if self.modo == "testar":
            return self._testar(agora, robo)
        if self.sinal_frente == -1:
            # o "para frente" do motor leva o robo para o lado de tras da etiqueta: mira com a traseira
            robo = (robo[0], robo[1], normaliza(robo[2] + math.pi))
        if self.modo in ("ir", "seguir"):
            cmd = self._destrava(agora, robo)
            if cmd is not None:
                return cmd
            return self._ir_continuo(agora, robo)
        return self._ir(agora, robo)

    def _pulsa(self, agora, tipo, vl, vr, dur, robo):
        vr *= self.inv_b
        self.pulso = (tipo, vl, vr, agora + dur, dur, robo)
        self.pronto = agora + dur + PAUSA
        return vl, vr

    def _equilibra(self, virou):
        """Um pulso para frente que girou indica uma roda mais fraca que a outra."""
        self.ajuste = limita(self.ajuste - self.sinal_giro * 1.5 * limita(virou, -40, 40), -150, 150)

    def _frente(self, agora, dur, robo, sentido=1):
        p = self.p_frente * self.sinal_frente * sentido
        return self._pulsa(agora, "frente" if sentido > 0 else "re",
                           int(p + self.ajuste), int(p - self.ajuste), dur, robo)

    def _medida(self, robo):
        """O que o ultimo pulso fez: (tipo, graus girados, metros, desvio da frente em graus)."""
        tipo, _, _, _, _, (x0, y0, th0) = self.pulso
        x, y, th = robo
        virou = normaliza(th - th0)
        andou = math.hypot(x - x0, y - y0)
        desvio = normaliza(math.atan2(y - y0, x - x0) - (th0 + virou / 2))
        return tipo, math.degrees(virou), andou, math.degrees(desvio)

    def _testar(self, agora, robo):
        if self.pulso:
            tipo, virou, andou, desvio = self._medida(robo)
            if tipo == "giro":
                if andou > 0.02 and abs(virou) < 20 and self.inv_b == 1:
                    self.inv_b = -1         # mandou girar e andou reto: um motor invertido
                elif abs(virou) < 10:
                    self.p_giro += 30
                else:
                    self.sinal_giro = 1 if virou > 0 else -1
                    self.taxa = limita(abs(virou) / self.pulso[4], 100, 900)
                    self.etapa = "frente"
            elif andou < 0.015 and abs(virou) > 30 and self.inv_b == 1:
                self.inv_b, self.etapa, self.ajuste = -1, "giro", 0.0    # mandou andar e so girou
            elif andou < 0.015:
                self.p_frente += 30
            elif abs(virou) > 20:
                self._equilibra(virou)
            elif abs(desvio) < 70 or abs(desvio) > 110:
                self.sinal_frente = 1 if abs(desvio) < 70 else -1
                self.testado = True
                self.para("teste APROVADO: pode ir até a bola")
                return 0, 0
        if self.p_giro > self.vel:
            self.para("FALHOU: não girou (bateria fraca ou roda solta?)")
            return 0, 0
        if self.p_frente > self.vel:
            self.para("FALHOU: não andou (bateria fraca ou roda solta?)")
            return 0, 0
        self.pulsos += 1
        if self.pulsos > PULSOS_TESTE:
            self.para("FALHOU: movimento sem padrão (confira as rodas)")
            return 0, 0
        self.status = f"testando {self.etapa} (força {self.p_giro if self.etapa == 'giro' else self.p_frente})"
        if self.etapa == "giro":
            return self._pulsa(agora, "giro", self.p_giro, -self.p_giro, PULSO_GIRO_TESTE, robo)
        return self._frente(agora, PULSO_FRENTE_TESTE, robo)

    def _ir(self, agora, robo):
        if self.bola is None or agora - self.visto_bola > PERDEU_BOLA:
            if agora - self.visto_bola > PERDEU_BOLA:
                saiu_no_gol = self.modo == "gol" and self.bola and entrou(self.bola, self.gol, self.campo, 0.05, self.linha)
                self.para("GOL!" if saiu_no_gol else "parado: não vejo a bola")
            return 0, 0
        if self.pulso:                                  # ajusta a forca pelo resultado
            tipo, virou, andou, _ = self._medida(robo)
            if andou > 0.30:                            # um toque curto nao leva o robo tao longe
                self.para("parado: o robô foi movido")
                return 0, 0
            self.sem_mexer = self.sem_mexer + 1 if andou < 0.008 and abs(virou) < 6 else 0
            if self.sem_mexer >= 8:
                self.para("parado: o robô está travado")
                return 0, 0
            if tipo == "giro":
                if abs(virou) < 6:
                    self.p_giro = min(self.vel, self.p_giro + 30)
                else:
                    self.taxa = limita(0.5 * self.taxa + 0.5 * abs(virou) / self.pulso[4], 100, 900)
                    if abs(virou) > 45:                 # robo arisco: toque mais leve
                        self.p_giro = max(180, self.p_giro - (40 if abs(virou) < 90 else 70))
            elif tipo == "frente":
                self._equilibra(virou)
                if andou < 0.01:
                    self.p_frente = min(self.vel, self.p_frente + 30)
                elif andou > 0.08:
                    self.p_frente = max(360, self.p_frente - 40)

        if self.sem_mexer >= 3:                          # preso: sacode para tras e para frente
            return self._frente(agora, 0.13, robo, sentido=-1 if self.sem_mexer % 2 else 1)
        if self.modo == "gol":
            return self._gol(agora, robo)
        x, y, th = robo
        dx, dy = self.bola[0] - x, self.bola[1] - y
        dist = math.hypot(dx, dy)
        erro = math.degrees(normaliza(math.atan2(dy, dx) - th))
        tolerancia = 30
        if self.modo == "ir":
            if dist <= CHEGOU:
                self.para("CHEGOU na bola!")
                return 0, 0
        else:
            if self.bola_inicial is None:
                self.bola_inicial = self.bola
            if math.dist(self.bola, self.bola_inicial) >= EMPURRAO:
                self.para("EMPURROU a bola!")
                return 0, 0
            if dist < 0.11 and abs(erro) > 45:           # bola no canto: da re para abrir espaco
                return self._frente(agora, 0.08, robo, sentido=-1)
        if abs(erro) > tolerancia:
            p = self.p_giro * self.sinal_giro * (1 if erro > 0 else -1)
            return self._pulsa(agora, "giro", p, -p, limita(abs(erro) / self.taxa, GIRO_MIN, GIRO_MAX), robo)
        dur = limita((dist - CHEGOU) / 0.8, FRENTE_MIN, 0.20)
        if self.modo == "empurrar" and dist < 0.12:
            dur = 0.12                                   # atravessa a posicao da bola
        return self._frente(agora, dur, robo)

    def _ir_continuo(self, agora, robo):
        cmd = self._ir_continuo2(agora, robo)
        self.ultimo_cmd = cmd
        try:
            if len(self.log) > 6000:
                del self.log[:3000]
            self.log.append(f"{agora:.3f};{robo[0]:.3f};{robo[1]:.3f};{math.degrees(robo[2]):.1f};{self.fase};"
                            f"{self.w_est:.0f};{cmd[0]};{cmd[1]};{self.taxa_lado[1]:.0f};{self.taxa_lado[-1]:.0f};{self.sinal_giro}")
        except Exception:
            pass
        return cmd

    def _ir_continuo2(self, agora, robo):
        """Ir ate a bola sem toques: gira medindo o angulo a cada quadro e freia antes de passar.

        alinhar: gira no proprio eixo com forca proporcional ao erro; usa a velocidade de giro medida
                 para prever onde o robo vai parar (atraso da camera + embalo) e solta antes.
        andar:   vai para frente corrigindo o rumo; se o erro passar de 30 graus, volta a alinhar.
        """
        if self.bola is None or agora - self.visto_bola > PERDEU_BOLA:
            if self.modo == "seguir":
                self.status = "seguir: não vejo a bola, esperando ela aparecer"
            elif agora - self.visto_bola > PERDEU_BOLA:
                self.para("parado: não vejo a bola")
            return 0, 0
        x, y, th = robo
        if self.th_ant is not None and agora - self.th_ant[1] > 0.005:
            w = math.degrees(normaliza(th - self.th_ant[0])) / (agora - self.th_ant[1])
            self.w_est = 0.3 * self.w_est + 0.7 * limita(w, -1500, 1500)
        if self.th_ant is not None:
            self.giro_acum += math.degrees(normaliza(th - self.th_ant[0]))
        self.th_ant = (th, agora)
        alvo = self.bola
        if self.modo == "seguir":
            alvo = self._alvo_ataque(agora, x, y, th)
        dx, dy = alvo[0] - x, alvo[1] - y
        dist = math.hypot(dx, dy)
        erro = math.degrees(normaliza(math.atan2(dy, dx) - th))
        previsto = erro - self.w_est * ATRASO_GIRO       # onde o erro vai estar quando o robo parar
        if self.modo == "seguir":
            pass                                        # nunca para: atrás da bola -> empurra -> de novo
        elif dist <= CHEGOU:
            self.para("CHEGOU na bola!")
            return 0, 0

        if self.fase == "andar" and abs(erro) > GIRO_PARADO:
            self.fase = "alinhar"
        if self.fase == "alinhar":
            # GIRO CALCULADO: mede o erro com o robo parado, gira um toque com duracao = erro / velocidade
            # de giro aprendida, espera parar e confere. Cada toque ensina a velocidade real de giro.
            if self.toque_fim:
                fim_toque, cmd, acum0, dur, lado = self.toque_fim
                if agora < fim_toque:
                    return cmd
                if abs(self.w_est) > 45 or agora - fim_toque < 0.07:      # espera o embalo acabar
                    return 0, 0
                girou = (self.giro_acum - acum0) * lado                    # + = girou para o lado pedido
                self.ao_contrario = self.ao_contrario + 1 if girou < -5 else 0
                if self.ao_contrario >= 2:
                    self.sinal_giro *= -1                                  # girou 2x ao contrario: inverte
                    self.ao_contrario = 0
                elif girou < 3:
                    self.p_giro = min(self.vel, self.p_giro + 30)          # nao saiu do lugar: mais forca
                else:                                                      # cada lado tem sua velocidade
                    self.taxa_lado[lado] = limita(0.4 * self.taxa_lado[lado] + 0.6 * girou / dur, 100, 1500)
                self.toque_fim = None
            perto = dist <= 0.15 and self.modo != "seguir"     # atacando: a curva termina de alinhar
            limite = ALINHADO if perto else SAI_GIRO
            if self.modo == "seguir" and self.status.startswith("atrás da bola, virando"):
                limite = LIMITE_VIRA                            # vai empurrar: precisa estar de frente
            if abs(erro) < limite:   # o resto do giro e feito em curva
                self.fase = "andar"
                return 0, 0
            lado = 1 if erro > 0 else -1
            dur = limita(0.9 * abs(erro) / self.taxa_lado[lado], TOQUE_MIN, 0.30)
            p = lado * self.p_giro * self.sinal_giro
            cmd = (int(p), int(-p * self.inv_b))
            self.toque_fim = (agora + dur, cmd, self.giro_acum, dur, lado)
            self.status = f"alinhando com a bola (falta {erro:.0f}°)"
            return cmd

        if self.modo == "seguir" and self.empurrando:
            f = self.vel * self.sinal_frente            # empurrando: forca toda
        else:
            f = limita(self.p_frente + 1500 * (dist - CHEGOU), self.p_frente, self.vel) * self.sinal_frente
        # curva: quanto maior o erro, mais uma roda freia (com 60 graus a roda de dentro quase para)
        frac = limita(abs(previsto) / CURVA_TOTAL, 0, 1)
        t = (1 if previsto > 0 else -1) * frac * self.ganho_curva * abs(f) * self.sinal_giro
        t = limita(t, -1.6 * abs(f), 1.6 * abs(f))
        # aprendizado: conta o ziguezague (erro trocando de lado) e o tempo com erro grande sem corrigir
        if abs(erro) > 15:
            lado_agora = 1 if erro > 0 else -1
            if self.lado_curva and lado_agora != self.lado_curva:
                self.trocas_lado += 1
            self.lado_curva = lado_agora
            if abs(erro) > 25:
                self.erro_teimoso += 1 / 30
        if self.modo != "seguir":
            self.status = f"indo até a bola ({dist * 100:.0f} cm, erro {erro:.0f}°)"
        return int(f + t), int((f - t) * self.inv_b)

    def _destrava(self, agora, robo):
        """Robo travado ou com a frente na parede: da re (e aprende quanto de re precisa).

        - PRESO: mandando andar ou girar e a camera ve que ele nao sai do lugar por 0,7 s.
        - PAREDE: a frente esta a menos de 4 cm da parede e o caminho NAO e para frente
          (para girar ou ir para outro lado ele precisa de espaco): da re antes.
        Se depois da re ele trava de novo logo em seguida, a proxima re e mais longa (fica guardado)."""
        x, y, th = robo
        if agora < self.re_ate:
            return self._re()
        pos = complex(x, y)
        vl, vr = self.ultimo_cmd
        mandou = max(abs(vl), abs(vr)) > 300
        girou = abs(math.degrees(normaliza(th - self.preso_ref[2])))
        if not mandou or abs(pos - self.preso_ref[0]) > 0.02 or girou > 12:
            self.preso_ref = (pos, agora, th)
        elif agora - self.preso_ref[1] > 0.7:
            return self._comeca_re(agora, pos, th, "travado: dando ré")
        # frente na parede?
        w, h = self.campo
        frente = pos + complex(math.cos(th), math.sin(th)) * 0.075     # ~ bico do robo
        na_parede = not (0.035 < frente.real < w - 0.035 and 0.035 < frente.imag < h - 0.035)
        if na_parede and self.bola is not None and agora - self.ultima_re > 1.5:
            alvo = complex(*self.bola)
            erro = abs(math.degrees(normaliza(math.atan2(alvo.imag - y, alvo.real - x) - th)))
            if erro > 90:                                   # precisa virar: sai da parede antes
                return self._comeca_re(agora, pos, th, "de frente para a parede: dando ré")
        return None

    def _comeca_re(self, agora, pos, th, motivo):
        if agora - self.ultima_re < 2.0:                    # travou de novo logo depois: re mais longa
            self.tempo_re = limita(self.tempo_re + 0.1, 0.25, 0.8)
        elif agora - self.ultima_re > 6.0:
            self.tempo_re = limita(self.tempo_re - 0.02, 0.25, 0.8)
        self.re_ate = agora + self.tempo_re
        self.ultima_re = agora
        self.preso_ref = (pos, self.re_ate, th)
        self.fase, self.toque_fim, self.empurrando, self.th_ant = "alinhar", None, False, None
        self.presos += 1
        self.status = f"{motivo} ({self.tempo_re:.2f} s)"
        return self._re()

    def _re(self):
        re = -self.p_frente * self.sinal_frente
        self.ultimo_cmd = (0, 0)
        return int(re), int(re * self.inv_b)

    def _dentro(self, p, margem=0.06):
        """Ponto (complexo) puxado para dentro do campo: o robo nao consegue ir alem da parede."""
        w, h = self.campo
        return complex(limita(p.real, margem, w - margem), limita(p.imag, margem, h - margem))

    def _alvo_ataque(self, agora, x, y, th):
        """SEGUIR/ATACAR: para onde ir agora. Fica atras da bola (do lado oposto ao gol) e empurra para o gol.

        Se o robo esta do lado errado da bola, contorna por um ponto ao lado dela para nao empurra-la
        para o proprio lado. Nunca para: depois do empurrao recomeca."""
        bola = complex(*self.bola)
        mira = complex(*trave(self.gol, self.campo, self.linha)[2])
        u = (mira - bola) / (abs(mira - bola) or 1)          # direcao bola -> gol
        perp = complex(-u.imag, u.real)
        rel = complex(x, y) - bola
        atras = (rel * u.conjugate()).real                  # < 0: robo atras da bola (lado certo)
        lado = (rel * perp.conjugate()).real                # distancia lateral da linha bola-gol
        if entrou(self.bola, self.gol, self.campo, 0.0, self.linha):
            if not self.gol_marcado:
                self.gol_marcado = True
                self.gols += 1
                self._aprende_corrida(True, agora)
            self.status = f"GOL! ({self.gols}) esperando a bola voltar"
            return (x, y)
        self.gol_marcado = False
        if self.empurrando:
            if atras > 0.02 or abs(lado) > 0.09:            # perdeu a bola de frente: reposiciona
                self.empurrando = False
            else:
                self.status = f"EMPURRANDO para o gol! (gols: {self.gols})"
                p = bola + u * 0.30
                return (p.real, p.imag)
        ponto_atras = self._dentro(bola - u * 0.11)
        if atras > -0.06 and abs(lado) < 0.14:
            # do lado errado ou colado do lado: contorna pelo lado em que ja esta
            # ponto de contorno fica FORA desta regiao (senao ele chega e volta, chega e volta)
            s = 1 if lado >= 0 else -1
            recuo = 0.0 if atras > 0.03 else 0.13   # na frente da bola: primeiro vai para o lado dela
            p = bola - u * recuo + perp * s * 0.17
            q = self._dentro(p)
            if abs(q - p) > 0.03:                   # o lado escolhido bate na parede: contorna pelo outro
                q = self._dentro(bola - u * recuo - perp * s * 0.17)
            p = q
            self.status = "contornando a bola"
        elif abs(complex(x, y) - ponto_atras) < 0.06 or (atras < -0.03 and abs(lado) < 0.045):
            p = bola + u * 0.30
            desvio = math.degrees(normaliza(math.atan2(p.imag - y, p.real - x) - th))
            if not self.virando_desde:
                self.virando_desde = agora
            # de frente para o gol: empurra. Se ficar 1,5 s sem acertar o giro (toque grande demais), empurra
            # assim mesmo e deixa a curva terminar de alinhar
            if abs(desvio) < 30 or agora - self.virando_desde > 1.5:
                self.virando_desde = 0.0
                self.empurrando = True
                self.t_corrida = agora
                self.status = "EMPURRANDO para o gol!"
            else:                                   # atras da bola mas torto: vira parado antes
                if self.fase == "andar" and abs(desvio) > LIMITE_VIRA:
                    self.fase = "alinhar"
                self.status = f"atrás da bola, virando para o gol ({desvio:.0f}°)"
        else:
            p = ponto_atras
            self.virando_desde = 0.0
            self.status = f"indo para trás da bola (gols: {self.gols})"
        return (p.real, p.imag)

    def _gol(self, agora, robo):
        x, y, th = robo
        r, bola = complex(x, y), complex(*self.bola)
        mira = complex(*trave(self.gol, self.campo, self.linha)[2])
        u = (mira - bola) / (abs(mira - bola) or 1)         # direcao em que a bola precisa ir
        ate = bola - r
        dist = abs(ate)
        torto = abs(math.degrees(normaliza(math.atan2(ate.imag, ate.real) - math.atan2(u.imag, u.real))))

        def dentro(p):
            return complex(limita(p.real, 0.08, self.campo[0] - 0.08), limita(p.imag, 0.08, self.campo[1] - 0.08))

        if self.empurrando and (torto > 38 or dist > 0.18):
            self.empurrando = False
        elif not self.empurrando and torto < 20 and dist < 0.18:
            self.empurrando = True
        if not self.empurrando:
            alvo = dentro(bola - u * 0.13)                   # ponto atras da bola
            if distancia_trecho(bola, r, alvo) < 0.095:      # a bola esta no caminho: contorna
                n = u * 1j
                if ((r - bola) * n.conjugate()).real < 0:
                    n = -n
                alvo = dentro(bola + n * 0.14 - u * 0.04)
                if abs(alvo - bola) < 0.10:                  # sem espaco desse lado: vai pelo outro
                    alvo = dentro(bola - n * 0.14 - u * 0.04)
            if abs(alvo - r) < 0.045:
                self.empurrando = True
        if self.empurrando:
            alvo, tolerancia = bola, 25
        else:
            tolerancia = 35
        erro = math.degrees(normaliza(math.atan2((alvo - r).imag, (alvo - r).real) - th))
        self.status = "empurrando para o gol" if self.empurrando else "posicionando atrás da bola"
        if abs(erro) > tolerancia:
            p = self.p_giro * self.sinal_giro * (1 if erro > 0 else -1)
            return self._pulsa(agora, "giro", p, -p, limita(abs(erro) / self.taxa, GIRO_MIN, GIRO_MAX), robo)
        dur = (0.07 if dist < 0.12 else 0.11) if self.empurrando else limita(abs(alvo - r) / 0.8, 0.05, 0.14)
        return self._frente(agora, dur, robo)


class PilotoRadio:
    """Piloto + envio pelo transmissor. enviar(texto) -> False se nao conseguiu enviar."""

    REPETE = 0.1                    # s: reenvia o toque enquanto ele dura (o robo para sozinho em 0,3-0,5 s)

    def __init__(self, enviar):
        self.piloto = Piloto()
        self.enviar = enviar
        self.andando = False
        self.ultimo = 0.0
        self.enviado = (0, 0)
        self.parar_ate = 0.0

    @property
    def ativo(self):
        return self.piloto.ativo

    @property
    def status(self):
        return self.piloto.status

    def inicia(self, modo, agora, robo, bola, vel=520, gol="cima", campo=(0.72, 0.54), linha=LINHA_GOL, robo_id=None):
        p = self.piloto
        if robo_id is not None and getattr(p, "robo_id", None) != robo_id:
            p.carrega(robo_id)                  # cada robo tem o seu aprendizado
        if robo is None:
            p.status = "marque o robô e a frente dele (aba Visão)"
        elif modo != "testar" and bola is None:
            p.status = "não estou vendo a bola"
        else:
            p.vel, p.gol, p.campo, p.linha = int(vel), gol, campo, linha
            self.andando = False
            self.manda_parada()
            return p.inicia(modo, agora)
        return False

    def manda_parada(self):
        self.andando = False
        espera = INTERVALO_RADIO - (time.perf_counter() - self.ultimo)
        if espera > 0:
            time.sleep(espera)      # o radio perde um comando colado no anterior
        self.enviar(PARADA)
        self.ultimo = time.perf_counter()
        self.parar_ate = self.ultimo + 0.3      # passo() repete o stop por mais 0,3 s

    def para(self, motivo):
        if self.piloto.ativo:
            self.piloto.para(motivo)
        self.manda_parada()

    def passo(self, agora, robo, bola):
        """Chamar a cada quadro novo da camera. robo: (x, y, angulo) em m, ou None; bola: (x, y) em m, ou None."""
        if not self.piloto.ativo:
            if self.andando or self.parar_ate:
                self._parada(agora)
            return
        vl, vr = self.piloto.passo(agora, robo, bola)
        if not self.piloto.ativo or (vl, vr) == (0, 0):
            if self.andando or self.parar_ate or not self.piloto.ativo:
                self._parada(agora)
            return
        if self.andando and (vl, vr) == self.enviado and agora - self.ultimo < self.REPETE:
            return
        if agora - self.ultimo < INTERVALO_RADIO:          # o radio perde comandos muito seguidos
            return
        if self.enviar(comando_direto(vl, vr)) is False:
            self.piloto.para("parado: sem conexão com o transmissor")
            return
        self.ultimo, self.enviado, self.andando, self.parar_ate = agora, (vl, vr), True, 0.0

    def _parada(self, agora):
        """Manda 'stop' respeitando o intervalo do radio e repete por 0,3 s (o radio nao confirma)."""
        if self.andando:
            self.andando = False
            self.parar_ate = agora + 0.3
        if agora - self.ultimo < INTERVALO_RADIO:
            return                                          # manda no proximo quadro
        if agora > self.parar_ate:
            self.parar_ate = 0.0
            return
        self.enviar("stop")
        self.ultimo = agora
