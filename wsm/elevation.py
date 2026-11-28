"""Elevación UAC para que la aplicación pueda manipular servicios.

El proceso original vuelve a lanzarse con el verbo ``runas``. Si el usuario
cancela el diálogo de UAC, se muestra un mensaje y se sale sin abrir la UI.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

from .paths import PROJECT_DIR

_shell32 = ctypes.WinDLL("shell32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)

_shell32.IsUserAnAdmin.argtypes = []
_shell32.IsUserAnAdmin.restype = wintypes.BOOL

_shell32.ShellExecuteW.argtypes = [
    wintypes.HWND,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    ctypes.c_int,
]
_shell32.ShellExecuteW.restype = wintypes.HINSTANCE

_user32.MessageBoxW.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT]
_user32.MessageBoxW.restype = ctypes.c_int


def is_admin() -> bool:
    """True si el proceso actual ya está elevado."""
    return bool(_shell32.IsUserAnAdmin())


def _show_error(message: str) -> None:
    _user32.MessageBoxW(None, message, "WinServiceManager", 0x10)


def ensure_admin() -> None:
    """Solicita UAC y relanza el proceso si hace falta.

    Esta función no vuelve en el proceso sin privilegios: o el proceso ya es
    administrador, o se lanza el hijo elevado y el padre termina.
    """
    if is_admin():
        return

    if getattr(sys, "frozen", False):
        # Ejecutable empaquetado con PyInstaller.
        parameters = ""
    else:
        script = Path(sys.argv[0]).resolve()
        parameters = f'"{script}"'

    result = _shell32.ShellExecuteW(
        None,
        "runas",
        sys.executable,
        parameters,
        str(PROJECT_DIR),
        1,  # SW_SHOWNORMAL
    )
    code = int(result or 0)
    if code <= 32:
        error_code = ctypes.get_last_error()
        if error_code == 1223:  # ERROR_CANCELLED
            _show_error(
                "Se canceló la solicitud de permisos de administrador.\n"
                "WinServiceManager necesita UAC para poder gestionar servicios."
            )
        else:
            _show_error(
                "No se pudo iniciar WinServiceManager como administrador.\n"
                f"Código de error: {error_code or code}."
            )
        sys.exit(1)

    # El proceso elevado ya está arrancando; el proceso actual debe terminar.
    sys.exit(0)
