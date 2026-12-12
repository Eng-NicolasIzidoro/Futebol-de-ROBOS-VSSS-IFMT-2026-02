from time import time
from math import pi, sin, cos, floor, e
from cmath import polar, phase, rect
import numpy as np


def constrain(x, MIN=-1023, MAX=1023):
    if x >= MAX:
        return MAX
    if x <= MIN:
        return MIN
    return x


def constrain_angle(x, Min=-np.pi, Max=np.pi):
    return x - (Max - Min) * floor((x - Min) / (Max - Min))


def s_function(x, dx, min_val, max_val):
    return min_val + (max_val - min_val) * (1 / (1 + e**(5 - 10 * (x / dx))))


class new_pid:
    def __init__(self, kp=1.0, ki=0.0, kd=0.0, I_max=100) -> None:
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.t = 0
        self.P = 0
        self.I = 0
        self.D = 0
        self.t_last = time()
        self.I_max = I_max

    def update(self, erro):
        t = time()
        dt = max(t - self.t_last, 0.0001)
        self.t_last = t

        self.D = (self.P - erro) / dt
        self.I = min(self.I + erro * dt, self.I_max)
        self.P = erro

        return self.P * self.kp + self.I * self.ki + self.D * self.kd


# Cinemática de Robô com Tração Diferencial (DDR - Differential Drive Robot)
def DDR_wheels_speed(lin, angular, lin_th=400):
    if lin < lin_th:
        vl = lin - angular
        vr = lin + angular
    else:
        if angular >= 0:
            vl = lin - angular
            vr = lin
        else:
            vl = lin
            vr = lin + angular
    return (constrain(vl), constrain(vr))


class pid:
    def __init__(self, kp=1.0, ki=0.0, kd=0.0, max_out=1000) -> None:
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.t = 0
        self.P = 0
        self.I = 0
        self.D = 0
        self.theta_erro_last = 0
        self.max = max_out

    def update(self, speed, pos_act, theta_act, pos_set):
        self.t_last = time()
        dt = 1

        v_set = pos_set - pos_act
        theta_set = polar(v_set)[1]
        theta_erro = -(theta_set - theta_act)
        d = polar(v_set)[0]
        if d < 20:
            print(f"[ dist {d:.1f} ][ erro {theta_erro:.2f} ]")
            return (0, 0, d, theta_erro)

        if theta_erro > 0:
            theta_erro = theta_erro % pi
        elif theta_erro < 0:
            theta_erro = -(abs(theta_erro) % pi)

        self.P = theta_erro * self.kp
        self.I += theta_erro * self.ki * dt
        self.I = constrain(self.I, -self.max, self.max)
        self.D = (theta_erro - self.theta_erro_last) * self.kd * dt
        self.theta_erro_last = theta_erro

        dif = self.P + self.I + self.D
        vl = constrain(speed - dif, -self.max, self.max)
        vr = constrain(vl + 2 * dif, -self.max, self.max)

        return (vl, vr, d, theta_erro)


class pd:
    def __init__(self, kp=1.0, kd=0.0, max_out=1000) -> None:
        self.kp = kp
        self.kd = kd
        self.t = 0
        self.t_last = 0
        self.erro_last = 0
        self.max = max_out

    def update(self, set_y, y=0):
        t = time()
        dt = constrain(t - self.t_last, 0.001, 0.05)
        erro = set_y - y
        OUT = self.kp * (erro + self.kd * ((erro - self.erro_last) / dt))
        self.erro_last = erro
        OUT = constrain(OUT, -self.max, self.max)
        self.t_last = t
        return (OUT, erro)


# Campos Potenciais Artificiais: força que q1 exerce em q2
def get_force(q1, q2, r1, r2):
    r = r2 - r1
    dist = abs(r)
    if dist < 1e-6:
        return 0j
    return q1 * q2 * r / (dist**3)


def field1(z, Q=6, R=50, k=6):
    F1 = get_force(-k * Q, 1, 0, z)
    F1 += get_force(Q, 1, rect(R, np.pi / 3), z)
    F1 += get_force(Q, 1, rect(R, np.pi / 4), z)
    F1 += get_force(Q, 1, rect(R, 3 * np.pi / 4), z)
    F1 += get_force(Q, 1, rect(R, 0), z)
    F1 += get_force(Q, 1, rect(R, np.pi), z)
    v = F1
    if abs(v) > 0:
        v = v / abs(v)
    return v


def go2point(p, theta, ps, p2, kl, kth):
    r1 = ps - p
    erro_l = abs(r1)
    r2 = p2 - ps
    a1 = constrain_angle(polar(r1)[1])
    a2 = constrain_angle(polar(r2)[1])
    erro_g = a1
    if erro_l < abs(r2):
        erro_l = 0
        erro_g = a2
    elif erro_l < 2 * abs(r2):
        kl /= 2.0
        erro_g = (a1 * erro_l + 2 * a2 * abs(r2)) / 3.0

    erro_g = constrain_angle(erro_g - theta)

    linear_speed = round(kl * erro_l, 3)
    angular_speed = round(kth * erro_g, 3)
    return (linear_speed, angular_speed, erro_l, erro_g)


class dif_driver_control:
    def __init__(self, kpl, kdl, kpg, kdg, Max=1000, kpgl=0) -> None:
        self.pd_l = pd(kpl, kdl, Max)
        self.pd_g = pd(kpg, kdg, Max)
        self.Max = Max
        self.kpgl = kpgl
        self.n = 0
        self.erro_dist = 0
        self.erro_theta = 0

    def update(self, erro_l, erro_g, k=0):
        self.erro_dist = erro_l
        self.erro_theta = erro_g
        if k == 0:
            k = 1.0 + (self.kpgl * abs(erro_l) / max(self.pd_g.kp, 0.1))
        dv, _ = self.pd_g.update(constrain_angle(erro_g))
        v, _ = self.pd_l.update(erro_l)
        vl = int(constrain(v + dv * k, -self.Max, self.Max))
        vr = int(constrain(v - dv * k, -self.Max, self.Max))
        return (vl, vr)

    def track(self, set_point, real_point, real_theta, trig_dist=20):
        d = set_point - real_point
        dist, dist_theta = polar(d)
        vl, vr = self.update(dist, dist_theta - real_theta)
        return (vl, vr, (dist < trig_dist))

