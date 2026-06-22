#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
==============================================================================
 TP5 - SIMULACIÓN "PALACIO FERREYRA"  –  Aplicación de escritorio
 UTN FRBA · Ingeniería en Sistemas de Información · Simulación · 4K1 · 2026
==============================================================================

Requiere Python 3.8+ con las bibliotecas estándar (tkinter, ttk) y pandas.

    pip install pandas
    python3 app.py
"""

import random
import threading
import tkinter as tk
from tkinter import font as tkfont
from tkinter import messagebox, ttk

import pandas as pd

from simulacion import Simulador, calcular_metricas

# ─── paleta de colores ───────────────────────────────────────────────────────
BG      = "#1e1e2e"   # fondo principal (oscuro)
BG2     = "#2a2a3d"   # fondo de paneles secundarios
BG3     = "#313145"   # fondo de celdas / treeview
ACCENT  = "#7c5cbf"   # violeta UTN
ACCENT2 = "#a07de0"   # violeta claro (hover / texto resaltado)
FG      = "#e8e8f0"   # texto principal
FG2     = "#a0a0c0"   # texto secundario
RED     = "#e06c75"
GREEN   = "#98c379"
YELLOW  = "#e5c07b"
CYAN    = "#56b6c2"
HDR_BG  = "#3d3d5c"   # cabecera de tablas
ROW_ALT = "#25253a"   # fila alternada de treeview
BTN_BG  = ACCENT
BTN_FG  = "#ffffff"
ENTRY_BG = "#252535"
ENTRY_FG = FG
SEL_BG  = "#5a4a8a"


# ─── utilidades GUI ───────────────────────────────────────────────────────────

def scrolled_frame(parent, **kw):
    """Devuelve (outer_frame, inner_canvas, inner_frame). inner_frame es dónde agregar widgets."""
    outer = ttk.Frame(parent, **kw)
    canvas = tk.Canvas(outer, bg=BG2, bd=0, highlightthickness=0)
    vsb = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=vsb.set)
    vsb.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    inner = ttk.Frame(canvas)
    win_id = canvas.create_window((0, 0), window=inner, anchor="nw")

    def on_configure(e):
        canvas.configure(scrollregion=canvas.bbox("all"))

    def on_canvas_resize(e):
        canvas.itemconfig(win_id, width=e.width)

    inner.bind("<Configure>", on_configure)
    canvas.bind("<Configure>", on_canvas_resize)

    def _on_mousewheel(event):
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    canvas.bind_all("<MouseWheel>", _on_mousewheel)
    return outer, canvas, inner


def tabla_treeview(parent, columnas, alto=18):
    """Crea un Treeview con scrollbars horizontal y vertical para mostrar DataFrames."""
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True, padx=6, pady=6)

    vsb = ttk.Scrollbar(frame, orient="vertical")
    hsb = ttk.Scrollbar(frame, orient="horizontal")
    tv = ttk.Treeview(frame, columns=columnas, show="headings",
                      yscrollcommand=vsb.set, xscrollcommand=hsb.set,
                      height=alto)
    vsb.configure(command=tv.yview)
    hsb.configure(command=tv.xview)

    for col in columnas:
        ancho = max(80, min(200, len(str(col)) * 9 + 20))
        tv.heading(col, text=col, anchor="w")
        tv.column(col, width=ancho, minwidth=60, anchor="w")

    tv.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    hsb.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)

    tv.tag_configure("odd",  background=BG3,    foreground=FG)
    tv.tag_configure("even", background=ROW_ALT, foreground=FG)
    tv.tag_configure("hdr",  background=HDR_BG, foreground=ACCENT2)
    return tv


def cargar_df(tv, df: pd.DataFrame):
    """Limpia el Treeview y carga un DataFrame."""
    tv.delete(*tv.get_children())
    for i, row in enumerate(df.itertuples(index=False)):
        tag = "odd" if i % 2 == 0 else "even"
        tv.insert("", "end", values=list(row), tags=(tag,))


def lbl_sec(parent, texto):
    """Etiqueta de sección con estilo."""
    tk.Label(parent, text=texto, bg=BG2, fg=ACCENT2,
             font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=8, pady=(10, 2))


def param_row(parent, texto, var, ancho=9):
    """Fila etiqueta + Entry para un parámetro."""
    f = tk.Frame(parent, bg=BG2)
    f.pack(fill="x", padx=8, pady=2)
    tk.Label(f, text=texto, bg=BG2, fg=FG, font=("Segoe UI", 8),
             width=26, anchor="w").pack(side="left")
    e = tk.Entry(f, textvariable=var, bg=ENTRY_BG, fg=ENTRY_FG,
                 insertbackground=FG, font=("Segoe UI", 8),
                 relief="flat", width=ancho, bd=1,
                 highlightthickness=1, highlightcolor=ACCENT,
                 highlightbackground=BG3)
    e.pack(side="left")
    return e


def combo_row(parent, texto, var, opciones):
    """Fila etiqueta + Combobox."""
    f = tk.Frame(parent, bg=BG2)
    f.pack(fill="x", padx=8, pady=2)
    tk.Label(f, text=texto, bg=BG2, fg=FG, font=("Segoe UI", 8),
             width=26, anchor="w").pack(side="left")
    cb = ttk.Combobox(f, textvariable=var, values=opciones, width=10,
                      state="readonly", font=("Segoe UI", 8))
    cb.pack(side="left")
    return cb


# ─── aplicación principal ─────────────────────────────────────────────────────

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TP5 · Simulación · Palacio Ferreyra · UTN FRBA · 4K1 2026")
        self.geometry("1450x860")
        self.configure(bg=BG)
        self.resizable(True, True)

        self._aplicar_estilos()
        self._crear_vars()
        self._construir_ui()

    # ── estilos ttk ─────────────────────────────────────────────────────────
    def _aplicar_estilos(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure("TFrame",       background=BG)
        st.configure("Panel.TFrame", background=BG2)
        st.configure("TLabel",       background=BG,  foreground=FG,
                     font=("Segoe UI", 9))
        st.configure("TNotebook",    background=BG,  borderwidth=0)
        st.configure("TNotebook.Tab", background=BG2, foreground=FG2,
                     padding=[14, 6], font=("Segoe UI", 9))
        st.map("TNotebook.Tab",
               background=[("selected", ACCENT)],
               foreground=[("selected", "#ffffff")])
        st.configure("Treeview",      background=BG3, foreground=FG,
                     fieldbackground=BG3, rowheight=22,
                     font=("Consolas", 8))
        st.configure("Treeview.Heading", background=HDR_BG, foreground=ACCENT2,
                     font=("Segoe UI", 8, "bold"), relief="flat")
        st.map("Treeview", background=[("selected", SEL_BG)],
               foreground=[("selected", "#ffffff")])
        st.configure("Vertical.TScrollbar",   background=BG3, troughcolor=BG2,
                     borderwidth=0, arrowsize=12)
        st.configure("Horizontal.TScrollbar", background=BG3, troughcolor=BG2,
                     borderwidth=0, arrowsize=12)
        st.configure("TCombobox", fieldbackground=ENTRY_BG, background=ENTRY_BG,
                     foreground=FG, selectbackground=SEL_BG)
        st.map("TCombobox", fieldbackground=[("readonly", ENTRY_BG)],
               foreground=[("readonly", FG)])

    # ── variables de control (parámetros) ────────────────────────────────────
    def _crear_vars(self):
        iv = tk.IntVar
        dv = tk.DoubleVar
        sv = tk.StringVar

        # general
        self.v_dias       = iv(value=1)
        self.v_hora_ini   = dv(value=9)
        self.v_hora_fin   = dv(value=22)
        self.v_max_iter   = iv(value=100000)
        self.v_semilla    = iv(value=42)
        self.v_x_override = sv(value="")  # vacío = usar días
        # visualización
        self.v_iter_j     = iv(value=0)
        self.v_iter_i     = iv(value=50)
        self.v_fila_obj   = sv(value="")  # vacío = j+i-1
        self.v_rk_muestras = iv(value=3)
        # puerta A
        self.v_a_media    = dv(value=90)
        self.v_a_desv     = dv(value=30)
        # puerta B
        self.v_b_media    = dv(value=120)
        self.v_b_desv     = dv(value=40)
        self.v_b_offset   = dv(value=2)
        # puerta C
        self.v_c_media    = dv(value=60)
        self.v_c_desv     = dv(value=20)
        self.v_c_offset   = dv(value=5)
        # ventanillas
        self.v_p_vent     = dv(value=0.6)
        self.v_srv_vent   = iv(value=2)
        self.v_vent_media = dv(value=10)
        self.v_vent_rango = dv(value=5)
        self.v_dist_vent  = sv(value="uniforme")
        # salas
        self.v_dist_salas = sv(value="uniforme")
        self.v_p_foto     = dv(value=0.4)
        # cerveza
        self.v_srv_cerv   = iv(value=2)
        self.v_cerv_min   = dv(value=50)
        self.v_cerv_max   = dv(value=90)
        self.v_p_cerv     = dv(value=0.5)
        self.v_edad_media = dv(value=30)
        self.v_rk_h       = dv(value=0.05)
        self.v_rk_seg_t   = dv(value=20)
        self.v_rk_max     = iv(value=5000)

    # ── UI principal ─────────────────────────────────────────────────────────
    def _construir_ui(self):
        # layout: izquierda = panel params, derecha = notebook
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        # ── panel izquierdo ────────────────────────────────────────────────
        panel_izq = tk.Frame(self, bg=BG2, width=310)
        panel_izq.pack(side="left", fill="y")
        panel_izq.pack_propagate(False)

        # logo / título
        tk.Label(panel_izq, text="🏛  PALACIO FERREYRA",
                 bg=BG2, fg=ACCENT2, font=("Segoe UI", 11, "bold")).pack(pady=(14, 2))
        tk.Label(panel_izq, text="UTN FRBA · Simulación · 4K1 · 2026",
                 bg=BG2, fg=FG2, font=("Segoe UI", 8)).pack(pady=(0, 6))
        ttk.Separator(panel_izq, orient="horizontal").pack(fill="x", padx=8, pady=4)

        # scroll de parámetros
        sf_outer, _, sf = scrolled_frame(panel_izq)
        sf_outer.pack(fill="both", expand=True)
        sf.configure(style="Panel.TFrame")

        lbl_sec(sf, "⚙  GENERAL")
        param_row(sf, "Días a simular", self.v_dias)
        param_row(sf, "Hora inicio", self.v_hora_ini)
        param_row(sf, "Hora fin", self.v_hora_fin)
        param_row(sf, "Instante X (seg, vacío=auto)", self.v_x_override)
        param_row(sf, "Máx. iteraciones", self.v_max_iter)
        param_row(sf, "Semilla RNG", self.v_semilla)

        lbl_sec(sf, "🔍  VISUALIZACIÓN")
        param_row(sf, "Iteración j (inicio)", self.v_iter_j)
        param_row(sf, "Cantidad i (a mostrar)", self.v_iter_i)
        param_row(sf, "Fila objetos (vacío=j+i-1)", self.v_fila_obj)
        param_row(sf, "Tablas RK a mostrar", self.v_rk_muestras)

        lbl_sec(sf, "🚪  PUERTA A  –  Normal(μ,σ)")
        param_row(sf, "Media (seg)", self.v_a_media)
        param_row(sf, "Desvío (seg)", self.v_a_desv)

        lbl_sec(sf, "🚪  PUERTA B  –  Normal(μ,σ)")
        param_row(sf, "Media (seg)", self.v_b_media)
        param_row(sf, "Desvío (seg)", self.v_b_desv)
        param_row(sf, "Offset apertura (hs)", self.v_b_offset)

        lbl_sec(sf, "🚪  PUERTA C  –  Normal(μ,σ)")
        param_row(sf, "Media (seg)", self.v_c_media)
        param_row(sf, "Desvío (seg)", self.v_c_desv)
        param_row(sf, "Offset apertura (hs)", self.v_c_offset)

        lbl_sec(sf, "🪟  VENTANILLAS")
        param_row(sf, "% elige ventanilla", self.v_p_vent)
        param_row(sf, "Servidores por ventanilla", self.v_srv_vent)
        param_row(sf, "Tiempo atención media (seg)", self.v_vent_media)
        param_row(sf, "Tiempo atención rango (seg)", self.v_vent_rango)
        combo_row(sf, "Distribución", self.v_dist_vent, ["uniforme", "normal"])

        lbl_sec(sf, "🖼  SALAS")
        param_row(sf, "% va a fotografía", self.v_p_foto)
        combo_row(sf, "Distribución tiempos", self.v_dist_salas, ["uniforme", "normal"])

        lbl_sec(sf, "🍺  STAND CERVEZA  (Birra Dura)")
        param_row(sf, "Servidores", self.v_srv_cerv)
        param_row(sf, "Tiempo min atención (seg)", self.v_cerv_min)
        param_row(sf, "Tiempo max atención (seg)", self.v_cerv_max)
        param_row(sf, "% decide degustar", self.v_p_cerv)
        param_row(sf, "Edad media (Exponencial)", self.v_edad_media)

        lbl_sec(sf, "📐  RUNGE-KUTTA 4")
        param_row(sf, "h (paso)", self.v_rk_h)
        param_row(sf, "Seg por unidad de t", self.v_rk_seg_t)
        param_row(sf, "Máx. pasos RK", self.v_rk_max)

        # ── botón Simular ──────────────────────────────────────────────────
        ttk.Separator(panel_izq, orient="horizontal").pack(fill="x", padx=8, pady=6)
        self.btn_sim = tk.Button(panel_izq, text="▶  SIMULAR",
                                 bg=BTN_BG, fg=BTN_FG,
                                 font=("Segoe UI", 10, "bold"),
                                 relief="flat", cursor="hand2", bd=0,
                                 activebackground=ACCENT2, activeforeground="#fff",
                                 command=self._lanzar_simulacion)
        self.btn_sim.pack(fill="x", padx=12, pady=(0, 6), ipady=10)

        self.lbl_estado = tk.Label(panel_izq, text="Listo.", bg=BG2, fg=FG2,
                                   font=("Segoe UI", 8))
        self.lbl_estado.pack(pady=(0, 12))

        # ── panel derecho: notebook con pestañas ───────────────────────────
        nb_frame = tk.Frame(self, bg=BG)
        nb_frame.pack(side="left", fill="both", expand=True, padx=(4, 6), pady=6)

        self.nb = ttk.Notebook(nb_frame)
        self.nb.pack(fill="both", expand=True)

        self._crear_tab_vector()
        self._crear_tab_objetos()
        self._crear_tab_ultima()
        self._crear_tab_rk()
        self._crear_tab_ocup()
        self._crear_tab_metricas()

    # ── pestañas ──────────────────────────────────────────────────────────────

    def _crear_tab_vector(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text="📋  Vector de estado")

        # barra superior con info
        barra = tk.Frame(tab, bg=HDR_BG)
        barra.pack(fill="x")
        self.lbl_vec_info = tk.Label(barra, text="",
                                     bg=HDR_BG, fg=ACCENT2,
                                     font=("Segoe UI", 8), anchor="w")
        self.lbl_vec_info.pack(side="left", padx=10, pady=4)

        cols_ve = ["N","Dia","Reloj","Reloj_seg","Evento","Entidad",
                   "Variable_aleatoria","RND","Valor_generado",
                   "ColaVent1","OcupVent1","ColaVent2","OcupVent2",
                   "EnPintura","ColaCerveza","OcupCerveza",
                   "EnDegustacion","EnFotografia",
                   "TotalIngresados","TotalEgresados","EnSistema"]
        self.tv_vector = tabla_treeview(tab, cols_ve, alto=28)

    def _crear_tab_objetos(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text="👥  Objetos activos")

        barra = tk.Frame(tab, bg=HDR_BG)
        barra.pack(fill="x")
        self.lbl_obj_info = tk.Label(barra, text="",
                                     bg=HDR_BG, fg=ACCENT2,
                                     font=("Segoe UI", 8), anchor="w")
        self.lbl_obj_info.pack(side="left", padx=10, pady=4)

        cols_obj = ["ID","Puerta","Dia","T_llegada_seg","Estado_actual",
                    "Ventanilla","VaFotografia","VaCerveza","Edad","T_degustacion_seg"]
        self.tv_objetos = tabla_treeview(tab, cols_obj, alto=25)

    def _crear_tab_ultima(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text="🏁  Última fila (X)")

        barra = tk.Frame(tab, bg=HDR_BG)
        barra.pack(fill="x")
        tk.Label(barra, text="Estado del sistema en el instante X (sin objetos temporales)",
                 bg=HDR_BG, fg=ACCENT2, font=("Segoe UI", 8)).pack(side="left", padx=10, pady=4)

        # Mostrar como pares clave-valor en un Treeview de 2 columnas
        frame = ttk.Frame(tab)
        frame.pack(fill="both", expand=True, padx=6, pady=6)
        vsb = ttk.Scrollbar(frame, orient="vertical")
        self.tv_ultima = ttk.Treeview(frame, columns=("Atributo","Valor"),
                                      show="headings", yscrollcommand=vsb.set,
                                      height=20)
        vsb.configure(command=self.tv_ultima.yview)
        self.tv_ultima.heading("Atributo", text="Atributo", anchor="w")
        self.tv_ultima.heading("Valor",    text="Valor",    anchor="w")
        self.tv_ultima.column("Atributo", width=300, anchor="w")
        self.tv_ultima.column("Valor",    width=400, anchor="w")
        self.tv_ultima.tag_configure("odd",  background=BG3,    foreground=FG)
        self.tv_ultima.tag_configure("even", background=ROW_ALT, foreground=FG)
        self.tv_ultima.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

    def _crear_tab_rk(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text="📐  Tablas Runge-Kutta")

        barra = tk.Frame(tab, bg=HDR_BG)
        barra.pack(fill="x")
        self.lbl_rk_info = tk.Label(barra, text="",
                                    bg=HDR_BG, fg=ACCENT2,
                                    font=("Segoe UI", 8), anchor="w")
        self.lbl_rk_info.pack(side="left", padx=10, pady=4)

        # Selector de tabla (Combobox)
        sel_frame = tk.Frame(tab, bg=BG2)
        sel_frame.pack(fill="x", padx=8, pady=4)
        tk.Label(sel_frame, text="Mostrar tabla de visitante:",
                 bg=BG2, fg=FG, font=("Segoe UI", 8)).pack(side="left")
        self.rk_items = []  # lista de dicts {visitante, edad, tiempo_seg, tabla}
        self.v_rk_sel = tk.StringVar()
        self.cb_rk = ttk.Combobox(sel_frame, textvariable=self.v_rk_sel,
                                   state="readonly", width=40,
                                   font=("Segoe UI", 8))
        self.cb_rk.pack(side="left", padx=8)
        self.cb_rk.bind("<<ComboboxSelected>>", self._cambiar_rk)

        # Treeview para la tabla RK
        cols_rk = ["paso","t","C","k1","k2","k3","k4","dC/dt"]
        self.tv_rk = tabla_treeview(tab, cols_rk, alto=24)

    def _crear_tab_ocup(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text="📊  Ocupación c/15 min")

        barra = tk.Frame(tab, bg=HDR_BG)
        barra.pack(fill="x")
        tk.Label(barra, text="Cantidad de personas en salas de Pintura y Fotografía cada 15 minutos",
                 bg=HDR_BG, fg=ACCENT2, font=("Segoe UI", 8)).pack(side="left", padx=10, pady=4)

        cols_oc = ["Dia","Reloj","Reloj_seg","EnPintura","EnFotografia"]
        self.tv_ocup = tabla_treeview(tab, cols_oc, alto=28)

    def _crear_tab_metricas(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text="📈  Métricas")

        barra = tk.Frame(tab, bg=HDR_BG)
        barra.pack(fill="x")
        tk.Label(barra, text="Métricas calculadas sobre la corrida completa de simulación",
                 bg=HDR_BG, fg=ACCENT2, font=("Segoe UI", 8)).pack(side="left", padx=10, pady=4)

        frame = ttk.Frame(tab)
        frame.pack(fill="both", expand=True, padx=10, pady=10)

        # Treeview de métricas: categoria / nombre / valor
        vsb = ttk.Scrollbar(frame, orient="vertical")
        self.tv_met = ttk.Treeview(frame, columns=("Cat","Métrica","Valor","Unidad"),
                                   show="headings", yscrollcommand=vsb.set, height=26)
        vsb.configure(command=self.tv_met.yview)
        for col, ancho in [("Cat",180),("Métrica",420),("Valor",160),("Unidad",120)]:
            self.tv_met.heading(col, text=col, anchor="w")
            self.tv_met.column(col, width=ancho, anchor="w")
        self.tv_met.tag_configure("odd",  background=BG3,    foreground=FG)
        self.tv_met.tag_configure("even", background=ROW_ALT, foreground=FG)
        self.tv_met.tag_configure("cat",  background=ACCENT,  foreground="#ffffff",
                                  font=("Segoe UI", 9, "bold"))
        self.tv_met.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)

    # ── lanzar simulación en hilo separado ───────────────────────────────────

    def _lanzar_simulacion(self):
        self.btn_sim.configure(state="disabled", text="⏳  Simulando...")
        self.lbl_estado.configure(text="Corriendo simulación...", fg=YELLOW)
        threading.Thread(target=self._correr_sim, daemon=True).start()

    def _correr_sim(self):
        try:
            cfg = self._leer_cfg()
            random.seed(cfg['semilla'])
            sim = Simulador(cfg)
            self.after(0, lambda: self.lbl_estado.configure(text="Generando eventos...", fg=YELLOW))
            sim.correr()
            self.after(0, lambda: self.lbl_estado.configure(text="Calculando métricas...", fg=YELLOW))
            metricas = calcular_metricas(sim)
            self.after(0, lambda: self._poblar_resultados(sim, metricas, cfg))
        except Exception as exc:
            import traceback
            tb = traceback.format_exc()
            self.after(0, lambda: self._mostrar_error(str(exc), tb))

    def _leer_cfg(self):
        def fv(var):
            try:
                return float(var.get())
            except Exception:
                return 0.0

        def iv(var):
            try:
                return int(var.get())
            except Exception:
                return 0

        sv_x = self.v_x_override.get().strip()
        x_over = float(sv_x) if sv_x else None

        return {
            'dias': iv(self.v_dias),
            'hora_inicio': fv(self.v_hora_ini),
            'hora_fin': fv(self.v_hora_fin),
            'x_override': x_over,
            'max_iter': iv(self.v_max_iter),
            'semilla': iv(self.v_semilla),
            'a_media': fv(self.v_a_media), 'a_desv': fv(self.v_a_desv),
            'b_media': fv(self.v_b_media), 'b_desv': fv(self.v_b_desv), 'b_offset_h': fv(self.v_b_offset),
            'c_media': fv(self.v_c_media), 'c_desv': fv(self.v_c_desv), 'c_offset_h': fv(self.v_c_offset),
            'p_ventanilla': fv(self.v_p_vent),
            'servers_por_ventanilla': iv(self.v_srv_vent),
            'vent_media': fv(self.v_vent_media), 'vent_rango': fv(self.v_vent_rango),
            'dist_ventanilla': self.v_dist_vent.get(),
            'tabla_salas': {
                (9, 12):  {'pintura': (300, 60), 'fotografia': (190, 60)},
                (12, 14): {'pintura': (220, 60), 'fotografia': (200, 60)},
                (14, 18): {'pintura': (310, 60), 'fotografia': (250, 60)},
                (18, 22): {'pintura': (350, 60), 'fotografia': (180, 60)},
            },
            'dist_salas': self.v_dist_salas.get(),
            'p_fotografia': fv(self.v_p_foto),
            'servers_cerveza': iv(self.v_srv_cerv),
            'cerveza_min': fv(self.v_cerv_min), 'cerveza_max': fv(self.v_cerv_max),
            'p_cerveza': fv(self.v_p_cerv),
            'edad_media': fv(self.v_edad_media),
            'rk_h': fv(self.v_rk_h), 'rk_seg_por_t': fv(self.v_rk_seg_t),
            'rk_max_pasos': iv(self.v_rk_max),
        }

    # ── poblar resultados (en hilo principal) ─────────────────────────────────

    def _poblar_resultados(self, sim, metricas, cfg):
        df = pd.DataFrame(sim.vector_estado)
        j  = int(self.v_iter_j.get())
        i  = int(self.v_iter_i.get())

        # ── vector de estado ──────────────────────────────────────────────
        subset = df.iloc[j: j + i]
        cargar_df(self.tv_vector, subset)
        self.lbl_vec_info.configure(
            text=f"Mostrando {len(subset)} filas (j={j} … j+i={j+i-1}) de "
                 f"{len(df)} iteraciones totales  |  "
                 f"Visitantes ingresados: {sim.total_ingresados}  |  "
                 f"Simulado hasta: {sim.t_final_simulado/3600:.2f} hs")

        # ── objetos activos ───────────────────────────────────────────────
        sv = self.v_fila_obj.get().strip()
        fila_obj = int(sv) if sv else min(j + i - 1, len(df) - 1)
        fila_obj = max(0, min(fila_obj, len(df) - 1))
        df_obj = sim.objetos_activos(fila_obj)
        cargar_df(self.tv_objetos, df_obj)
        reloj_obj = df.iloc[fila_obj]['Reloj'] if fila_obj < len(df) else '-'
        self.lbl_obj_info.configure(
            text=f"Objetos presentes en el sistema justo después de la iteración N={fila_obj}  "
                 f"({reloj_obj})  |  {len(df_obj)} visitante(s) activo(s)")

        # ── última fila ───────────────────────────────────────────────────
        self.tv_ultima.delete(*self.tv_ultima.get_children())
        cols_res = ["N","Dia","Reloj","Reloj_seg","Evento",
                    "ColaVent1","OcupVent1","ColaVent2","OcupVent2",
                    "EnPintura","ColaCerveza","OcupCerveza",
                    "EnDegustacion","EnFotografia",
                    "TotalIngresados","TotalEgresados","EnSistema"]
        ultima = df.iloc[-1]
        for k, col in enumerate(cols_res):
            tag = "odd" if k % 2 == 0 else "even"
            self.tv_ultima.insert("", "end", values=(col, ultima[col]), tags=(tag,))

        # ── tablas Runge-Kutta ────────────────────────────────────────────
        n_rk = int(self.v_rk_muestras.get())
        self.rk_items = sim.rk_tablas[:n_rk]
        opciones = [
            f"P{it['visitante']}  –  Edad={it['edad']} años  –  "
            f"Degust.={it['tiempo_seg']:.1f}s"
            for it in self.rk_items
        ]
        self.cb_rk["values"] = opciones
        if opciones:
            self.cb_rk.current(0)
            self._cargar_rk(0)
        self.lbl_rk_info.configure(
            text=f"Se calcularon {len(sim.rk_tablas)} tablas de RK4 en total "
                 f"(una por cada visitante que degustó cerveza). "
                 f"Mostrando {min(n_rk, len(sim.rk_tablas))} en el selector.")

        # ── ocupación cada 15 min ─────────────────────────────────────────
        df_oc = pd.DataFrame(sim.ocupacion_15)
        cargar_df(self.tv_ocup, df_oc)

        # ── métricas ──────────────────────────────────────────────────────
        self.tv_met.delete(*self.tv_met.get_children())
        filas_met = [
            # (categoria, nombre, valor, unidad)
            ("Ventanillas", "Espera prom. cola Ventanilla 1",
             f"{metricas['espera_vent1_prom']:.2f}", "seg"),
            ("Ventanillas", "Espera máx. cola Ventanilla 1",
             f"{metricas['espera_vent1_max']:.2f}", "seg"),
            ("Ventanillas", "Espera prom. cola Ventanilla 2",
             f"{metricas['espera_vent2_prom']:.2f}", "seg"),
            ("Ventanillas", "Espera máx. cola Ventanilla 2",
             f"{metricas['espera_vent2_max']:.2f}", "seg"),
            ("Permanencia", "Tiempo prom. permanencia en exposición",
             f"{metricas['permanencia_prom']:.2f}", "seg"),
            ("Permanencia", "Tiempo prom. permanencia en exposición",
             f"{metricas['permanencia_prom']/60:.2f}", "min"),
            ("Permanencia", "Tiempo máx. permanencia en exposición",
             f"{metricas['permanencia_max']:.2f}", "seg"),
            ("Puertas",     "% visitantes por puerta A",
             f"{metricas['pct_puerta_a']*100:.1f}", "%"),
            ("Puertas",     "% visitantes por puerta B",
             f"{metricas['pct_puerta_b']*100:.1f}", "%"),
            ("Puertas",     "% visitantes por puerta C",
             f"{metricas['pct_puerta_c']*100:.1f}", "%"),
            ("Utilización", "Utilización servidores Ventanilla 1",
             f"{metricas['util_vent1']*100:.1f}", "%"),
            ("Utilización", "Utilización servidores Ventanilla 2",
             f"{metricas['util_vent2']*100:.1f}", "%"),
            ("Utilización", "Utilización servidores Stand Cerveza",
             f"{metricas['util_cerveza']*100:.1f}", "%"),
            ("Cerveza",     "% de asistentes a fotografía que degustan",
             f"{metricas['pct_degustan_cerveza']*100:.1f}", "%"),
            ("Cerveza",     "Tiempo prom. de degustación (RK4)",
             f"{metricas['tiempo_degust_prom']:.2f}", "seg"),
            ("Cerveza",     "Espera prom. en cola del stand",
             f"{metricas['espera_cerveza_prom']:.2f}", "seg"),
            ("Sistema",     "Pico máximo personas simultáneas en el museo",
             f"{metricas['pico_personas_sistema']}", "personas"),
            ("Sistema",     "Total visitantes ingresados",
             f"{metricas['total_ingresados']}", "personas"),
            ("Sistema",     "Total visitantes egresados",
             f"{metricas['total_egresados']}", "personas"),
        ]
        prev_cat = None
        for k, (cat, nombre, val, uni) in enumerate(filas_met):
            if cat != prev_cat:
                self.tv_met.insert("", "end", values=("── " + cat + " ──", "", "", ""), tags=("cat",))
                prev_cat = cat
            tag = "odd" if k % 2 == 0 else "even"
            self.tv_met.insert("", "end", values=(cat, nombre, val, uni), tags=(tag,))

        # ir a la pestaña de vector de estado
        self.nb.select(0)
        self.btn_sim.configure(state="normal", text="▶  SIMULAR")
        self.lbl_estado.configure(
            text=f"✓ Listo. {len(df)} iteraciones · {sim.total_ingresados} visitantes.", fg=GREEN)

    def _cargar_rk(self, idx):
        if 0 <= idx < len(self.rk_items):
            cargar_df(self.tv_rk, self.rk_items[idx]['tabla'])

    def _cambiar_rk(self, event=None):
        idx = self.cb_rk.current()
        self._cargar_rk(idx)

    def _mostrar_error(self, msg, tb):
        self.btn_sim.configure(state="normal", text="▶  SIMULAR")
        self.lbl_estado.configure(text="✗ Error en la simulación.", fg=RED)
        messagebox.showerror("Error en la simulación", f"{msg}\n\n{tb[:1200]}")


if __name__ == "__main__":
    app = App()
    app.mainloop()
