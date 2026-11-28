"""Rutas internas de WinServiceManager.

El proyecto es autocontenido: todo se resuelve desde la carpeta que contiene
``app.py``. No importa nada de otros proyectos.
"""
from __future__ import annotations

import sys
from pathlib import Path

# En modo PyInstaller, __file__ apunta a la carpeta temporal _MEIPASS. El
# respaldo debe quedar junto al EXE, no dentro de la extracción temporal.
if getattr(sys, "frozen", False):
    PROJECT_DIR = Path(sys.executable).resolve().parent
else:
    PROJECT_DIR = Path(__file__).resolve().parent.parent

# El respaldo que pide el enunciado vive en la raíz del proyecto.
BACKUP_PATH = PROJECT_DIR / "backupservices.json"

# Estado propio de la aplicación (no es el respaldo de servicios).
STARTUP_OVERRIDES_PATH = PROJECT_DIR / "startup_overrides.json"
STATE_DIR = PROJECT_DIR / "backup_state"
STARTUP_BACKUP_DIR = STATE_DIR / "startup"
STARTUP_SNAPSHOT_DIR = STATE_DIR / "startup_snapshot"
