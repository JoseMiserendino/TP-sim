#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
==============================================================================
 TP5 - SIMULACIÓN - "PALACIO FERREYRA"
 UTN FRBA - Ingeniería en Sistemas de Información - Simulación - 4K1 - 2026
==============================================================================

Simulación de eventos discretos (método del vector de estado / próximo
evento) del sistema descripto en el enunciado.

SUPUESTOS ASUMIDOS (no especificados explícitamente en el enunciado):
  1) El enunciado dice "Todas con distribuciones Normales" refiriéndose a las
     3 puertas de ingreso. Para el resto de los tiempos "+/- valor" (atención
     en ventanilla 10+/-5, tiempos de sala de pintura/fotografía +/-60) no se
     aclara el tipo de distribución. Se asumen UNIFORMES por defecto, ya que
     la notación "+/-" sin la palabra "Normal" es la convención más usual
     para Uniforme en esta cátedra. Es 100% configurable con los parámetros
     --dist-ventanilla y --dist-salas (uniforme | normal).
  2) La elección de ventanilla 1 o 2 ("al azar") se sortea 50%/50%.
  3) El stand de cerveza se ubica físicamente entre pintura y fotografía:
     primero se hace la cola/atención del stand (informar + servir, 50-90 seg
     uniforme = tiempo de SERVIDOR), y luego, ya servido, el visitante demora
     el "tiempo de degustación" (resultado de Runge-Kutta) ANTES de entrar a
     fotografía. Ese tiempo de degustación NO ocupa al servidor del stand.
  4) Cada día se simulan únicamente las horas 9 a 22 (parametrizable). El
     reloj de simulación NO modela el "salto nocturno" (no tiene sentido
     simularlo), simplemente se yuxtaponen bloques de 13 hs por día.
  5) Para cada variable aleatoria se usa el método de la TRANSFORMADA INVERSA
     a partir de un único número pseudoaleatorio U(0,1) (random.random()),
     que es el que se muestra en la columna RND del vector de estado.

Para cumplir la consigna de que "todos los parámetros deben ser modificables
por el usuario", TODOS los parámetros del enunciado están expuestos como
argumentos de línea de comandos (ver --help) y además como constantes
fácilmente editables en construir_cfg().
"""

import argparse
import heapq
import math
import random
from dataclasses import dataclass, field as dc_field
from statistics import NormalDist

import pandas as pd


# ==============================================================================
# 1) GENERADORES DE VARIABLES ALEATORIAS (transformada inversa, 1 RND -> 1 valor)
# ==============================================================================

def u01():
    """Número pseudoaleatorio U(0,1)."""
    return random.random()


def dist_uniforme(a, b):
    """Uniforme(a,b) por transformada inversa. Devuelve (rnd, valor)."""
    u = u01()
    return u, a + (b - a) * u


def dist_normal_pos(media, desvio, max_intentos=200):
    """Normal(media,desvio) truncada a valores > 0 (por rechazo).
    Devuelve (rnd, valor) -- el rnd es el que determinó el valor aceptado."""
    if desvio <= 0:
        return u01(), media
    v = None
    u = None
    for _ in range(max_intentos):
        u = u01()
        uu = min(max(u, 1e-12), 1 - 1e-12)
        v = NormalDist(media, desvio).inv_cdf(uu)
        if v > 0:
            return u, v
    return u, abs(v) if v else 0.01


def dist_exponencial(media):
    """Exponencial(media) por transformada inversa. Devuelve (rnd, valor)."""
    u = u01()
    uu = min(u, 1 - 1e-12)
    v = -media * math.log(1 - uu)
    return u, v


def sample_param(tipo, media, rango):
    """Despacha a Uniforme(media-rango,media+rango) o Normal(media, sigma=rango)
    según el parámetro `tipo` ('uniforme' | 'normal')."""
    if tipo == 'normal':
        return dist_normal_pos(media, rango)
    return dist_uniforme(media - rango, media + rango)


# ==============================================================================
# 2) ENTIDAD: VISITANTE
# ==============================================================================

@dataclass
class Visitante:
    id: int
    puerta: str
    dia: int
    t_llegada: float
    evento_llegada_idx: int

    historial: list = dc_field(default_factory=list)  # (idx_fila, atributo, valor)
    evento_salida_idx: int = None

    ventanilla_idx: int = None
    t_cola_vent_ini: float = None
    t_vent_ini: float = None
    t_vent_fin: float = None

    t_pintura_ini: float = None
    t_pintura_fin: float = None

    va_fotografia: bool = None
    va_cerveza: bool = None

    t_cola_cerveza_ini: float = None
    t_cerveza_ini: float = None
    t_cerveza_fin: float = None
    edad: int = None
    t_degustacion_seg: float = None

    t_fotografia_ini: float = None
    t_fotografia_fin: float = None

    t_salida: float = None

    def set(self, idx, atributo, valor):
        setattr(self, atributo, valor)
        self.historial.append((idx, atributo, valor))

    def estado_en(self, n):
        """Reconstruye los atributos del visitante tal como estaban
        justo después de procesada la fila `n` del vector de estado."""
        snap = {}
        for idx, attr, val in self.historial:
            if idx <= n:
                snap[attr] = val
            else:
                break
        return snap


# ==============================================================================
# 3) MOTOR DE SIMULACIÓN
# ==============================================================================

class Simulador:
    def __init__(self, cfg):
        self.cfg = cfg
        self.fel = []          # lista de eventos futuros (heap)
        self.seq = 0
        self.evento_idx = 0    # nº de fila / iteración del vector de estado
        self.visitantes = {}
        self.next_id = 1
        self.vector_estado = []
        self.ocupacion_15 = []
        self.rk_tablas = []    # cada item: dict(visitante, edad, tiempo_seg, tabla)
        self.busy_log = []     # (t, recurso, +1/-1) para calcular utilización

        # Recursos: ventanillas (2 puestos, 2 servidores cada uno)
        self.vent_busy = [0, 0]
        self.vent_queue = [[], []]

        # Recurso: stand de cerveza
        self.cerveza_busy = 0
        self.cerveza_queue = []

        # Ocupación de salas (sin cola, son "delay" puro)
        self.en_pintura = set()
        self.en_fotografia = set()
        self.en_degustacion = set()

        self.total_ingresados = 0
        self.total_egresados = 0
        self.ingresos_por_puerta = {'A': 0, 'B': 0, 'C': 0}

        self.dia_len = (cfg['hora_fin'] - cfg['hora_inicio']) * 3600.0
        self.X = cfg['x_override'] if cfg['x_override'] is not None else cfg['dias'] * self.dia_len

    # ---------------------------------------------------------------- utils
    def push(self, t, tipo, payload=None):
        self.seq += 1
        heapq.heappush(self.fel, (t, self.seq, tipo, payload))

    def hora_de(self, t, dia):
        local = t - dia * self.dia_len
        hora = self.cfg['hora_inicio'] + local / 3600.0
        return max(self.cfg['hora_inicio'], min(hora, self.cfg['hora_fin'] - 1e-9))

    def dia_mostrar_y_local(self, t, dia):
        local = max(0.0, t - dia * self.dia_len)
        dia_mostrar = dia
        if local == 0 and dia > 0:
            dia_mostrar = dia - 1
            local = self.dia_len
        return dia_mostrar, local

    def hhmmss_de(self, t, dia):
        dia_mostrar, local = self.dia_mostrar_y_local(t, dia)
        seg_totales = self.cfg['hora_inicio'] * 3600.0 + local
        hh = int(seg_totales // 3600)
        mm = int((seg_totales % 3600) // 60)
        ss = int(seg_totales % 60)
        return f"D{dia_mostrar + 1:02d} {hh:02d}:{mm:02d}:{ss:02d}"

    def dia_de(self, t):
        return int(t // self.dia_len)

    def franja(self, t, dia):
        hora = self.hora_de(t, dia)
        for (h1, h2), datos in self.cfg['tabla_salas'].items():
            if h1 <= hora < h2:
                return datos
        return list(self.cfg['tabla_salas'].values())[-1]

    # -------------------------------------------------------- vector estado
    def registrar_fila(self, t, dia, evento, entidad, variable=None, rnd=None, valor=None):
        dia_mostrar, _ = self.dia_mostrar_y_local(t, dia)
        fila = {
            'N': self.evento_idx,
            'Dia': dia_mostrar + 1,
            'Reloj': self.hhmmss_de(t, dia),
            'Reloj_seg': round(t, 2),
            'Evento': evento,
            'Entidad': entidad,
            'Variable_aleatoria': variable,
            'RND': round(rnd, 4) if isinstance(rnd, (int, float)) and not isinstance(rnd, bool) else None,
            'Valor_generado': (round(valor, 2) if isinstance(valor, (int, float)) and not isinstance(valor, bool)
                                else valor),
            'ColaVent1': len(self.vent_queue[0]),
            'OcupVent1': self.vent_busy[0],
            'ColaVent2': len(self.vent_queue[1]),
            'OcupVent2': self.vent_busy[1],
            'EnPintura': len(self.en_pintura),
            'ColaCerveza': len(self.cerveza_queue),
            'OcupCerveza': self.cerveza_busy,
            'EnDegustacion': len(self.en_degustacion),
            'EnFotografia': len(self.en_fotografia),
            'TotalIngresados': self.total_ingresados,
            'TotalEgresados': self.total_egresados,
            'EnSistema': self.total_ingresados - self.total_egresados,
        }
        self.vector_estado.append(fila)
        self.evento_idx += 1

    # ------------------------------------------------------------ llegadas
    def programar_llegada(self, puerta, t_actual):
        cfg = self.cfg
        if puerta == 'A':
            media, desv, offset_h = cfg['a_media'], cfg['a_desv'], 0
        elif puerta == 'B':
            media, desv, offset_h = cfg['b_media'], cfg['b_desv'], cfg['b_offset_h']
        else:
            media, desv, offset_h = cfg['c_media'], cfg['c_desv'], cfg['c_offset_h']

        rnd, delta = dist_normal_pos(media, desv)
        t_prop = t_actual + delta
        dia_actual = self.dia_de(t_actual)
        fin_dia_actual = (dia_actual + 1) * self.dia_len

        if t_prop <= fin_dia_actual:
            t_next, dia_next = t_prop, dia_actual
        else:
            dia_next = dia_actual + 1
            t_next = dia_next * self.dia_len + offset_h * 3600.0

        if dia_next >= cfg['dias'] or t_next > self.X:
            return rnd, None

        self.push(t_next, f'LLEGADA_{puerta}', None)
        return rnd, delta

    def manejar_llegada(self, t, puerta):
        dia = self.dia_de(t)
        v = Visitante(id=self.next_id, puerta=puerta, dia=dia, t_llegada=t,
                      evento_llegada_idx=self.evento_idx)
        self.next_id += 1
        self.visitantes[v.id] = v
        self.total_ingresados += 1
        self.ingresos_por_puerta[puerta] += 1

        rnd_int, delta = self.programar_llegada(puerta, t)
        valor_txt = round(delta, 2) if delta is not None else 'fin de simulación'
        self.registrar_fila(t, dia, f'Llegada puerta {puerta}', f'P{v.id}',
                             f'Intervalo entre llegadas puerta {puerta}', rnd_int, valor_txt)

        u = u01()
        va_vent = u < self.cfg['p_ventanilla']
        v.set(self.evento_idx, 'estado_actual', 'En hall')
        self.registrar_fila(t, dia, 'Decisión: ¿va a ventanilla?', f'P{v.id}',
                             'Bernoulli p_ventanilla', u, va_vent)

        if va_vent:
            u2 = u01()
            idx_v = 0 if u2 < 0.5 else 1
            v.set(self.evento_idx, 'ventanilla_idx', idx_v)
            self.registrar_fila(t, dia, 'Elección de ventanilla', f'P{v.id}',
                                 'Elección ventanilla (50/50)', u2, idx_v + 1)
            v.set(self.evento_idx, 't_cola_vent_ini', t)
            v.set(self.evento_idx, 'estado_actual', f'En cola ventanilla {idx_v + 1}')
            self.vent_queue[idx_v].append(v.id)
            self.procesar_cola_ventanilla(idx_v, t, dia)
        else:
            self.iniciar_pintura(v, t, dia)

    # ---------------------------------------------------------- ventanilla
    def procesar_cola_ventanilla(self, idx_v, t, dia):
        while (self.vent_busy[idx_v] < self.cfg['servers_por_ventanilla']
               and self.vent_queue[idx_v]):
            vid = self.vent_queue[idx_v].pop(0)
            v = self.visitantes[vid]
            self.vent_busy[idx_v] += 1
            self.busy_log.append((t, f'Ventanilla{idx_v + 1}', +1))
            v.set(self.evento_idx, 't_vent_ini', t)
            v.set(self.evento_idx, 'estado_actual', f'Atendido en ventanilla {idx_v + 1}')
            rnd, dur = sample_param(self.cfg['dist_ventanilla'], self.cfg['vent_media'], self.cfg['vent_rango'])
            t_fin = t + dur
            self.push(t_fin, 'FIN_VENTANILLA', {'vid': vid, 'idx_v': idx_v})
            self.registrar_fila(t, dia, f'Inicio atención ventanilla {idx_v + 1}', f'P{v.id}',
                                 'Tiempo de atención ventanilla', rnd, dur)

    def manejar_fin_ventanilla(self, t, payload):
        vid, idx_v = payload['vid'], payload['idx_v']
        v = self.visitantes[vid]
        dia = v.dia
        self.vent_busy[idx_v] -= 1
        self.busy_log.append((t, f'Ventanilla{idx_v + 1}', -1))
        v.set(self.evento_idx, 't_vent_fin', t)
        self.registrar_fila(t, dia, f'Fin atención ventanilla {idx_v + 1}', f'P{v.id}')
        self.procesar_cola_ventanilla(idx_v, t, dia)
        self.iniciar_pintura(v, t, dia)

    # ------------------------------------------------------------ pintura
    def iniciar_pintura(self, v, t, dia):
        v.set(self.evento_idx, 't_pintura_ini', t)
        v.set(self.evento_idx, 'estado_actual', 'En sala de pintura')
        self.en_pintura.add(v.id)
        media, rango = self.franja(t, dia)['pintura']
        rnd, dur = sample_param(self.cfg['dist_salas'], media, rango)
        t_fin = t + dur
        self.push(t_fin, 'FIN_PINTURA', {'vid': v.id})
        self.registrar_fila(t, dia, 'Inicio sala de pintura', f'P{v.id}',
                             'Tiempo en sala de pintura', rnd, dur)

    def manejar_fin_pintura(self, t, payload):
        v = self.visitantes[payload['vid']]
        dia = v.dia
        v.set(self.evento_idx, 't_pintura_fin', t)
        self.en_pintura.discard(v.id)
        self.registrar_fila(t, dia, 'Fin sala de pintura', f'P{v.id}')

        u = u01()
        va_foto = u < self.cfg['p_fotografia']
        v.set(self.evento_idx, 'va_fotografia', va_foto)
        self.registrar_fila(t, dia, 'Decisión: ¿va a fotografía?', f'P{v.id}',
                             'Bernoulli p_fotografia', u, va_foto)

        if va_foto:
            u2 = u01()
            va_cerv = u2 < self.cfg['p_cerveza']
            v.set(self.evento_idx, 'va_cerveza', va_cerv)
            self.registrar_fila(t, dia, 'Decisión: ¿degusta cerveza?', f'P{v.id}',
                                 'Bernoulli p_cerveza', u2, va_cerv)
            if va_cerv:
                v.set(self.evento_idx, 't_cola_cerveza_ini', t)
                v.set(self.evento_idx, 'estado_actual', 'En cola stand cerveza')
                self.cerveza_queue.append(v.id)
                self.procesar_cola_cerveza(t, dia)
            else:
                self.iniciar_fotografia(v, t, dia)
        else:
            self.salida(v, t, dia)

    # ------------------------------------------------------------ cerveza
    def procesar_cola_cerveza(self, t, dia_evt):
        while self.cerveza_busy < self.cfg['servers_cerveza'] and self.cerveza_queue:
            vid = self.cerveza_queue.pop(0)
            v = self.visitantes[vid]
            self.cerveza_busy += 1
            self.busy_log.append((t, 'Cerveza', +1))
            v.set(self.evento_idx, 't_cerveza_ini', t)
            v.set(self.evento_idx, 'estado_actual', 'Atendido en stand cerveza')
            rnd, dur = dist_uniforme(self.cfg['cerveza_min'], self.cfg['cerveza_max'])
            t_fin = t + dur
            self.push(t_fin, 'FIN_CERVEZA_SERVICIO', {'vid': vid})
            self.registrar_fila(t, v.dia, 'Inicio atención stand cerveza', f'P{v.id}',
                                 'Tiempo de atención stand cerveza', rnd, dur)

    def manejar_fin_cerveza_servicio(self, t, payload):
        v = self.visitantes[payload['vid']]
        dia = v.dia
        self.cerveza_busy -= 1
        self.busy_log.append((t, 'Cerveza', -1))
        v.set(self.evento_idx, 't_cerveza_fin', t)
        self.registrar_fila(t, dia, 'Fin atención stand cerveza', f'P{v.id}')
        self.procesar_cola_cerveza(t, dia)

        rnd_edad, edad_cont = dist_exponencial(self.cfg['edad_media'])
        edad = int(edad_cont)  # truncar
        v.set(self.evento_idx, 'edad', edad)
        self.registrar_fila(t, dia, 'Sorteo edad del visitante', f'P{v.id}',
                             'Edad (Exponencial truncada)', rnd_edad, edad)

        tiempo_seg, tabla_rk = rk4_degustacion(edad, self.cfg['rk_h'], self.cfg['rk_seg_por_t'],
                                                self.cfg['rk_max_pasos'])
        v.set(self.evento_idx, 't_degustacion_seg', tiempo_seg)
        v.set(self.evento_idx, 'estado_actual', 'Degustando cerveza')
        self.rk_tablas.append({'visitante': v.id, 'edad': edad, 'tiempo_seg': tiempo_seg, 'tabla': tabla_rk})
        self.en_degustacion.add(v.id)
        self.push(t + tiempo_seg, 'FIN_DEGUSTACION', {'vid': v.id})
        self.registrar_fila(t, dia, 'Inicio degustación (Runge-Kutta)', f'P{v.id}',
                             'Tiempo de degustación (RK4)', None, tiempo_seg)

    def manejar_fin_degustacion(self, t, payload):
        v = self.visitantes[payload['vid']]
        dia = v.dia
        self.en_degustacion.discard(v.id)
        self.registrar_fila(t, dia, 'Fin degustación cerveza', f'P{v.id}')
        self.iniciar_fotografia(v, t, dia)

    # --------------------------------------------------------- fotografia
    def iniciar_fotografia(self, v, t, dia):
        v.set(self.evento_idx, 't_fotografia_ini', t)
        v.set(self.evento_idx, 'estado_actual', 'En sala de fotografía')
        self.en_fotografia.add(v.id)
        media, rango = self.franja(t, dia)['fotografia']
        rnd, dur = sample_param(self.cfg['dist_salas'], media, rango)
        t_fin = t + dur
        self.push(t_fin, 'FIN_FOTOGRAFIA', {'vid': v.id})
        self.registrar_fila(t, dia, 'Inicio sala de fotografía', f'P{v.id}',
                             'Tiempo en sala de fotografía', rnd, dur)

    def manejar_fin_fotografia(self, t, payload):
        v = self.visitantes[payload['vid']]
        dia = v.dia
        v.set(self.evento_idx, 't_fotografia_fin', t)
        self.en_fotografia.discard(v.id)
        self.registrar_fila(t, dia, 'Fin sala de fotografía', f'P{v.id}')
        self.salida(v, t, dia)

    # -------------------------------------------------------------- salida
    def salida(self, v, t, dia):
        v.evento_salida_idx = self.evento_idx
        v.set(self.evento_idx, 't_salida', t)
        v.set(self.evento_idx, 'estado_actual', 'Egresado')
        self.total_egresados += 1
        self.registrar_fila(t, dia, 'Salida del sistema', f'P{v.id}')

    # ----------------------------------------------------------- main loop
    def correr(self):
        cfg = self.cfg
        for puerta, t0 in [('A', 0.0), ('B', cfg['b_offset_h'] * 3600.0), ('C', cfg['c_offset_h'] * 3600.0)]:
            rnd, delta = self.programar_llegada(puerta, t0)
            if delta is not None:
                self.registrar_fila(t0, 0, f'Inicialización puerta {puerta}', 'Sistema',
                                     f'Intervalo primera llegada puerta {puerta}', rnd, delta)
        self.push(0.0, 'CHEQUEO_OCUPACION', None)

        while self.fel and self.evento_idx < cfg['max_iter']:
            t, _, tipo, payload = heapq.heappop(self.fel)
            if t > self.X:
                break

            if tipo.startswith('LLEGADA_'):
                self.manejar_llegada(t, tipo.split('_')[1])
            elif tipo == 'FIN_VENTANILLA':
                self.manejar_fin_ventanilla(t, payload)
            elif tipo == 'FIN_PINTURA':
                self.manejar_fin_pintura(t, payload)
            elif tipo == 'FIN_CERVEZA_SERVICIO':
                self.manejar_fin_cerveza_servicio(t, payload)
            elif tipo == 'FIN_DEGUSTACION':
                self.manejar_fin_degustacion(t, payload)
            elif tipo == 'FIN_FOTOGRAFIA':
                self.manejar_fin_fotografia(t, payload)
            elif tipo == 'CHEQUEO_OCUPACION':
                dia = self.dia_de(t)
                dia_mostrar, _ = self.dia_mostrar_y_local(t, dia)
                self.ocupacion_15.append({
                    'Dia': dia_mostrar + 1,
                    'Reloj': self.hhmmss_de(t, dia),
                    'Reloj_seg': t,
                    'EnPintura': len(self.en_pintura),
                    'EnFotografia': len(self.en_fotografia),
                })
                t_next = t + 900
                if t_next <= self.X:
                    self.push(t_next, 'CHEQUEO_OCUPACION', None)

        self.t_final_simulado = min(self.X, self.vector_estado[-1]['Reloj_seg']) if self.vector_estado else 0.0

    # ------------------------------------------------------------- objetos
    def objetos_activos(self, n):
        filas = []
        for v in self.visitantes.values():
            if v.evento_llegada_idx > n:
                continue
            if v.evento_salida_idx is not None and v.evento_salida_idx <= n:
                continue
            snap = v.estado_en(n)
            filas.append({
                'ID': v.id, 'Puerta': v.puerta, 'Dia': v.dia + 1,
                'T_llegada_seg': round(v.t_llegada, 1),
                'Estado_actual': snap.get('estado_actual', '-'),
                'Ventanilla': (snap.get('ventanilla_idx') + 1) if snap.get('ventanilla_idx') is not None else '-',
                'VaFotografia': snap.get('va_fotografia', '-'),
                'VaCerveza': snap.get('va_cerveza', '-'),
                'Edad': snap.get('edad', '-'),
                'T_degustacion_seg': snap.get('t_degustacion_seg', '-'),
            })
        return pd.DataFrame(filas)


# ==============================================================================
# 4) RUNGE-KUTTA 4º ORDEN PARA EL TIEMPO DE DEGUSTACIÓN
#    dC/dt = (t^2 - C) * h^2     C(0) = edad
#    se integra hasta que dC/dt > 0 ; t_final * seg_por_t = tiempo de degustación
# ==============================================================================

def rk4_degustacion(edad, h, seg_por_t, max_pasos):
    def f(t, C):
        return (t ** 2 - C) * (h ** 2)

    t, C = 0.0, float(edad)
    deriv0 = f(t, C)
    filas = [{'paso': 0, 't': t, 'C': round(C, 6), 'k1': None, 'k2': None, 'k3': None, 'k4': None,
              'dC/dt': round(deriv0, 6)}]

    paso = 0
    while filas[-1]['dC/dt'] <= 0 and paso < max_pasos:
        k1 = f(t, C)
        k2 = f(t + h / 2, C + h / 2 * k1)
        k3 = f(t + h / 2, C + h / 2 * k2)
        k4 = f(t + h, C + h * k3)
        C = C + (h / 6) * (k1 + 2 * k2 + 2 * k3 + k4)
        t = t + h
        paso += 1
        deriv = f(t, C)
        filas.append({'paso': paso, 't': round(t, 4), 'C': round(C, 6),
                       'k1': round(k1, 6), 'k2': round(k2, 6), 'k3': round(k3, 6), 'k4': round(k4, 6),
                       'dC/dt': round(deriv, 6)})

    t_final = filas[-1]['t']
    tiempo_seg = t_final * seg_por_t
    return tiempo_seg, pd.DataFrame(filas)


# ==============================================================================
# 5) CÁLCULO DE MÉTRICAS
# ==============================================================================

def calcular_utilizacion(busy_log, recurso, n_servers, t_total):
    eventos = sorted((t, d) for (t, r, d) in busy_log if r == recurso)
    ocupados, t_prev, area = 0, 0.0, 0.0
    for t, d in eventos:
        area += ocupados * (t - t_prev)
        ocupados += d
        t_prev = t
    area += ocupados * (t_total - t_prev)
    return area / (n_servers * t_total) if t_total > 0 else 0.0


def calcular_metricas(sim):
    vis = list(sim.visitantes.values())
    t_total = sim.t_final_simulado

    # --- Tiempo en cola de las ventanillas
    esperas = {1: [], 2: []}
    for v in vis:
        if v.ventanilla_idx is not None and v.t_cola_vent_ini is not None and v.t_vent_ini is not None:
            esperas[v.ventanilla_idx + 1].append(v.t_vent_ini - v.t_cola_vent_ini)

    # --- Tiempo de permanencia en la exposición
    permanencias = [v.t_salida - v.t_llegada for v in vis if v.t_salida is not None]

    # --- % de visitantes por puerta
    total_in = sim.total_ingresados or 1
    pct_puertas = {p: sim.ingresos_por_puerta[p] / total_in for p in ('A', 'B', 'C')}

    # --- Utilización de servidores
    util_v1 = calcular_utilizacion(sim.busy_log, 'Ventanilla1', sim.cfg['servers_por_ventanilla'], t_total)
    util_v2 = calcular_utilizacion(sim.busy_log, 'Ventanilla2', sim.cfg['servers_por_ventanilla'], t_total)
    util_cerv = calcular_utilizacion(sim.busy_log, 'Cerveza', sim.cfg['servers_cerveza'], t_total)

    # --- % que degusta cerveza (sobre los que van a fotografía)
    van_foto = [v for v in vis if v.va_fotografia]
    degustan = [v for v in van_foto if v.va_cerveza]
    pct_cerveza = len(degustan) / len(van_foto) if van_foto else 0.0

    # --- Tiempo promedio de degustación
    tiempos_degust = [v.t_degustacion_seg for v in vis if v.t_degustacion_seg is not None]

    # --- Espera en cola del stand de cerveza
    esperas_cerveza = [v.t_cerveza_ini - v.t_cola_cerveza_ini for v in vis
                        if v.t_cola_cerveza_ini is not None and v.t_cerveza_ini is not None]

    # --- Pico máximo de personas simultáneas en el sistema
    pico_sistema = max((f['EnSistema'] for f in sim.vector_estado), default=0)

    def prom(lst):
        return sum(lst) / len(lst) if lst else 0.0

    return {
        'espera_vent1_prom': prom(esperas[1]),
        'espera_vent2_prom': prom(esperas[2]),
        'espera_vent1_max': max(esperas[1], default=0),
        'espera_vent2_max': max(esperas[2], default=0),
        'permanencia_prom': prom(permanencias),
        'permanencia_max': max(permanencias, default=0),
        'pct_puerta_a': pct_puertas['A'], 'pct_puerta_b': pct_puertas['B'], 'pct_puerta_c': pct_puertas['C'],
        'util_vent1': util_v1, 'util_vent2': util_v2, 'util_cerveza': util_cerv,
        'pct_degustan_cerveza': pct_cerveza,
        'tiempo_degust_prom': prom(tiempos_degust),
        'espera_cerveza_prom': prom(esperas_cerveza),
        'pico_personas_sistema': pico_sistema,
        'total_ingresados': sim.total_ingresados,
        'total_egresados': sim.total_egresados,
    }
