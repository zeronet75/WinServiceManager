"""Protección de servicios y programas de pantalla, GPU y monitores.

El objetivo es que las acciones masivas no puedan dejar el equipo sin
configuración de pantalla ni cambiar el monitor principal tras reiniciar.
Cubre los servicios de NVIDIA/AMD/Intel, los servicios de pantalla de Windows y
las aplicaciones de inicio relacionadas con la GPU.
"""
from __future__ import annotations

# Nombres internos de servicio (case-insensitive).
DISPLAY_SERVICES: dict[str, str] = {
    # NVIDIA
    "nvdisplay.containerlocalsystem": "Contenedor de pantalla de NVIDIA.",
    "nvcontainerlocalsystem": "Contenedor local de NVIDIA (pantalla/GPU).",
    # Windows
    "dispbrokerdesktopsvc": "Directivas de pantalla y monitores de Windows.",
    "displayenhancementservice": "Mejora de visualización/pantalla.",
    "graphicsperfsvc": "Rendimiento gráfico de Windows.",
    "uxsms": "Administrador de ventanas de escritorio (DWM).",
    # AMD
    "amd external events utility": "Utilidad de eventos externos de AMD.",
    "amdfendr": "AMD Crash Defender.",
    # Intel
    "intelgraphicscommandcenterservice": "Centro de comandos gráficos de Intel.",
    "igfxcuiservice": "Interfaz de gráficos Intel.",
    "igfxsrvc": "Servicio de gráficos Intel.",
    "inteldisplayaudio": "Audio de pantalla Intel (HDMI/DisplayPort).",
}

# Palabras que se buscan en el nombre visible, comando o ruta. Se evita
# "monitor" a propósito para no confundir UPSmonitor o FrameServerMonitor.
DISPLAY_KEYWORDS: tuple[str, ...] = (
    "nvidia",
    "geforce",
    "quadro",
    "amd",
    "radeon",
    "intelgraphics",
    "graphics",
    "display",
    "pantalla",
    "pantallas",
    "visualización",
    "visualizacion",
    "gráficos",
    "graficos",
    "gpu",
    "dwm",
    "desktop window manager",
)


def display_reason(name: str, *texts: str) -> str:
    """Devuelve un motivo si el servicio/programa parece de pantalla o GPU."""
    key = name.strip().lower()
    if key in DISPLAY_SERVICES:
        return DISPLAY_SERVICES[key]

    haystack = " ".join([name, *texts]).lower()
    for keyword in DISPLAY_KEYWORDS:
        if keyword in haystack:
            return f"Relacionado con pantalla/GPU (coincide con «{keyword}»)."
    return ""
