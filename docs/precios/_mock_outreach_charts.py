"""Mockups visuales de gráficos Outreach (propuestas, datos de ejemplo)."""
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
from datetime import datetime, timedelta

OUT = Path(r"C:\Users\mjray\OneDrive\Escritorio\Proyecto-J\docs\precios\_outreach_chart_opts")
OUT.mkdir(parents=True, exist_ok=True)

INK = "#0f172a"
MUTED = "#64748b"
GRID = "#e2e8f0"
BRAND = "#dc2626"
BRAND2 = "#b91c1c"
SOFT = "#fecaca"
SOFT2 = "#fca5a5"
BLUE = "#2563eb"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.edgecolor": GRID,
    "axes.labelcolor": MUTED,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "text.color": INK,
    "axes.titleweight": "bold",
    "axes.titlesize": 12,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.7,
})


def card(fig, ax, title, subtitle):
    ax.set_title(title, loc="left", pad=10, color=INK)
    fig.text(0.04, 0.91, subtitle, fontsize=8.5, color=MUTED)


def save(fig, name):
    p = OUT / name
    fig.savefig(p, dpi=140, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(p)


# A grouped funnel by channel
fig, ax = plt.subplots(figsize=(7.2, 4.2))
x = np.arange(3)
w = 0.24
ax.bar(x - w, [210, 164, 88], w, label="Enviados", color=SOFT, zorder=3)
ax.bar(x, [18, 29, 11], w, label="Respuestas", color=BRAND2, zorder=3)
ax.bar(x + w, [4, 7, 2], w, label="Reuniones", color=BRAND, zorder=3)
ax.set_xticks(x)
ax.set_xticklabels(["Mail", "WhatsApp", "LinkedIn"])
ax.legend(frameon=False, fontsize=8)
ax.set_ylabel("cantidad")
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
fig.subplots_adjust(top=0.82, left=0.12, right=0.97, bottom=0.14)
fig.text(0.04, 0.94, "A  ·  Funnel por canal", fontsize=13, fontweight="bold", color=INK)
fig.text(0.04, 0.88, "Enviados, respuestas y reuniones juntos. Reemplaza el donut que solo cuenta volumen.", fontsize=8.5, color=MUTED)
save(fig, "a-funnel-canal.png")

# B campaign 3 metrics
fig, ax = plt.subplots(figsize=(7.2, 4.2))
x = np.arange(4)
w = 0.24
ax.bar(x - w, [186, 132, 97, 71], w, label="Mensajes", color="#cbd5e1", zorder=3)
ax.bar(x, [24, 9, 14, 6], w, label="Respuestas", color=BRAND2, zorder=3)
ax.bar(x + w, [8, 3, 5, 1], w, label="Interesados", color=BRAND, zorder=3)
ax.set_xticks(x)
ax.set_xticklabels(["SaaS LatAm", "Finanzas", "RRHH", "Admin"])
ax.legend(frameon=False, fontsize=8)
ax.set_ylabel("cantidad")
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
fig.subplots_adjust(top=0.82, left=0.12, right=0.97, bottom=0.14)
fig.text(0.04, 0.94, "B  ·  Campaña con 3 métricas", fontsize=13, fontweight="bold", color=INK)
fig.text(0.04, 0.88, "La barra actual solo dice mensajes. Acá ves mensajes, respuestas e interesados.", fontsize=8.5, color=MUTED)
save(fig, "b-campana-3-metricas.png")

# C 14 day rhythm
fig, ax = plt.subplots(figsize=(7.2, 4.2))
days = [datetime(2026, 10, 7) + timedelta(days=i) for i in range(14)]
msg = [22, 31, 28, 19, 8, 6, 34, 41, 37, 29, 18, 9, 7, 33]
rep = [2, 4, 3, 2, 1, 0, 5, 6, 5, 3, 2, 1, 1, 4]
ax.plot(days, msg, color=BRAND, lw=2.2, marker="o", ms=4.5, label="Mensajes")
ax.plot(days, rep, color=BLUE, lw=2.2, marker="o", ms=4.5, label="Respuestas")
ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
ax.legend(frameon=False, fontsize=8)
ax.set_ylabel("cantidad")
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
fig.subplots_adjust(top=0.82, left=0.12, right=0.97, bottom=0.16)
fig.text(0.04, 0.94, "C  ·  Ritmo de 14 días", fontsize=13, fontweight="bold", color=INK)
fig.text(0.04, 0.88, "Hoy Outreach no tiene tiempo. Se ve si el equipo acelera o cae.", fontsize=8.5, color=MUTED)
save(fig, "c-ritmo-14-dias.png")

# D heatmap
fig, ax = plt.subplots(figsize=(7.2, 4.2))
data = np.array([[210, 18, 6, 4], [164, 29, 11, 7], [88, 11, 4, 2]], dtype=float)
norm = data / data.max()
im = ax.imshow(norm, cmap="Reds", aspect="auto")
ax.set_xticks([0, 1, 2, 3])
ax.set_xticklabels(["Enviados", "Respuestas", "Interesados", "Reunión"])
ax.set_yticks([0, 1, 2])
ax.set_yticklabels(["Mail", "WhatsApp", "LinkedIn"])
ax.grid(False)
for i in range(3):
    for j in range(4):
        ax.text(j, i, f"{int(data[i, j])}", ha="center", va="center",
                color="white" if norm[i, j] > 0.45 else INK, fontsize=10, fontweight="medium")
fig.subplots_adjust(top=0.82, left=0.16, right=0.97, bottom=0.16)
fig.text(0.04, 0.94, "D  ·  Mapa canal × etapa", fontsize=13, fontweight="bold", color=INK)
fig.text(0.04, 0.88, "Dónde se traba el funnel. Más oscuro = más volumen.", fontsize=8.5, color=MUTED)
save(fig, "d-heatmap-funnel.png")

# E scatter
fig, ax = plt.subplots(figsize=(7.2, 4.2))
pts = [
    ("SaaS", 186, 12.9, 8),
    ("Finanzas", 132, 6.8, 3),
    ("RRHH", 97, 14.4, 5),
    ("Admin", 71, 8.5, 1),
    ("Demo", 44, 18.2, 4),
    ("Piloto", 28, 21.4, 3),
]
for name, x, y, z in pts:
    ax.scatter(x, y, s=90 + z * 55, c=BRAND, alpha=0.55, edgecolors=BRAND2, linewidths=0.8, zorder=3)
    ax.annotate(name, (x + 4, y), fontsize=8, color=INK)
ax.set_xlabel("mensajes enviados")
ax.set_ylabel("tasa respuesta (%)")
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
fig.subplots_adjust(top=0.82, left=0.12, right=0.97, bottom=0.16)
fig.text(0.04, 0.94, "E  ·  Scatter con tamaño", fontsize=13, fontweight="bold", color=INK)
fig.text(0.04, 0.88, "Tamaño = interesados. Se lee quién manda mucho y responde poco.", fontsize=8.5, color=MUTED)
save(fig, "e-scatter-tamano.png")

# F 100% stacked
fig, ax = plt.subplots(figsize=(7.2, 4.2))
silent = np.array([86, 75, 83])
reply = np.array([11, 18, 13])
interest = np.array([3, 7, 4])
y = np.arange(3)
h = 0.45
ax.barh(y, silent, h, label="Sin respuesta", color="#e2e8f0", zorder=3)
ax.barh(y, reply, h, left=silent, label="Respondieron", color=BRAND2, zorder=3)
ax.barh(y, interest, h, left=silent + reply, label="Interesados", color=BRAND, zorder=3)
ax.set_yticks(y)
ax.set_yticklabels(["Mail", "WhatsApp", "LinkedIn"])
ax.set_xlim(0, 100)
ax.set_xlabel("% de enviados")
ax.legend(frameon=False, fontsize=8, loc="lower right")
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
fig.subplots_adjust(top=0.82, left=0.16, right=0.97, bottom=0.16)
fig.text(0.04, 0.94, "F  ·  Mix de conversión", fontsize=13, fontweight="bold", color=INK)
fig.text(0.04, 0.88, "De cada 100 enviados: cuántos responden, se interesan o quedan mudos.", fontsize=8.5, color=MUTED)
save(fig, "f-mix-conversion.png")
