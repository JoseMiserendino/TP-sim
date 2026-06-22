# TP5 – Simulación "Palacio Ferreyra"
## UTN FRBA · Ingeniería en Sistemas de Información · Simulación · 4K1 · 2026

---

## Instalación y ejecución

```bash
# 1. Instalar dependencia (sólo pandas)
pip install pandas

# 2. Ejecutar la aplicación de escritorio
python3 app.py
```

> **Requisito:** Python 3.8 o superior. `tkinter` ya viene incluido con Python en Windows y macOS.  
> En Linux: `sudo apt install python3-tk`

---

## Archivos

| Archivo | Descripción |
|---|---|
| `app.py` | Aplicación de escritorio (tkinter). **Este es el que se ejecuta.** |
| `simulacion.py` | Motor de simulación: entidad `Visitante`, `Simulador`, RK4, métricas |

---

## Pestañas de la aplicación

| Pestaña | Contenido |
|---|---|
| 📋 Vector de estado | `i` filas a partir de la iteración `j` (con RND y valor por VA) |
| 👥 Objetos activos | Estado de cada visitante presente en el sistema en la fila seleccionada |
| 🏁 Última fila (X) | Snapshot del sistema en el instante X (sin objetos temporales) |
| 📐 Tablas Runge-Kutta | Selector por visitante: tabla completa de cada integración RK4 |
| 📊 Ocupación c/15 min | Personas en salas de Pintura y Fotografía cada 15 minutos |
| 📈 Métricas | 8 métricas completas sobre la corrida de simulación |

---

## Parámetros configurables (panel izquierdo)

Todos los parámetros del enunciado son modificables en tiempo real desde la interfaz, sin tocar el código.

- **General:** días, horario, instante X, máx. iteraciones, semilla RNG
- **Visualización:** iteración j, cantidad i, fila para objetos activos, cantidad de tablas RK
- **Puertas A/B/C:** media y desvío (Normal truncada a > 0), horario de apertura de B y C
- **Ventanillas:** % elige ventanilla, servidores, tiempo de atención, distribución
- **Salas:** % va a fotografía, distribución de tiempos (uniforme/normal)
- **Stand Birra Dura:** servidores, tiempos de servicio, % degusta, edad media
- **Runge-Kutta:** h, segundos por unidad de t, máximo de pasos

---

## Supuestos del modelo

1. **Distribuciones de tiempos en ventanillas y salas:** El enunciado especifica "Normal" sólo para las 3 puertas. Para ventanillas y salas se usa **Uniforme** por defecto (configurable a Normal desde la UI).
2. **Elección de ventanilla:** "al azar" = 50%/50%.
3. **Flujo cerveza:** El servidor del stand (50–90 seg) atiende al visitante. Luego el visitante demora el tiempo de degustación (RK4) *sin* ocupar el servidor.
4. **RK4:** `dC/dt = (t² − C) × h²`, `C(0) = edad`, se integra hasta que `dC/dt > 0`. Tiempo en segundos = `t_final × 20`.
5. **Días:** Cada día es un bloque independiente de `hora_fin − hora_inicio` horas.
