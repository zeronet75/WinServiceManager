"""Programas de inicio de Windows: registro Run y carpetas Startup.

Se cubren las dos vistas de registro (64 y 32 bits) y las dos carpetas Startup
(usuario y todos los usuarios). Deshabilitar un elemento de registro borra el
valor de ``Run`` y guarda una copia en ``startup_overrides.json``. Deshabilitar
un archivo de Startup lo mueve a ``backup_state/startup``.

No se usa Task Manager ni la clave ``StartupApproved``: la app controla los
elementos que ella misma deshabilita y puede restaurarlos desde el respaldo.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import time
import winreg
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import StartupItem
from .display import display_reason
from .network import network_reason
from .paths import (
    PROJECT_DIR,
    STARTUP_BACKUP_DIR,
    STARTUP_OVERRIDES_PATH,
)


class StartupError(RuntimeError):
    """Error controlado al leer o modificar programas de inicio."""


_RUN_KEYS = [
    ("HKCU", winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"),
    ("HKLM", winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Run"),
]

_VIEWS = [
    ("64", getattr(winreg, "KEY_WOW64_64KEY", 0)),
    ("32", getattr(winreg, "KEY_WOW64_32KEY", 0)),
]


def _hive_constant(hive: str) -> int:
    return winreg.HKEY_CURRENT_USER if hive == "HKCU" else winreg.HKEY_LOCAL_MACHINE


def _encode_value(data: Any) -> Any:
    """Convierte bytes a un objeto JSON; el resto se conserva tal cual."""
    if isinstance(data, bytes):
        return {"__bytes__": base64.b64encode(data).decode("ascii")}
    return data


def _decode_value(data: Any) -> Any:
    if isinstance(data, dict) and "__bytes__" in data:
        return base64.b64decode(str(data["__bytes__"]))
    return data


def _display_value(data: Any) -> str:
    if isinstance(data, str):
        return data
    if isinstance(data, bytes):
        return f"<binario {len(data)} bytes>"
    return repr(data)


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._")
    return (cleaned or "item")[:80]


def _open_run_key(hive: str, key: str, view: int, access: int):
    flags = access | view if view else access
    return winreg.OpenKey(_hive_constant(hive), key, 0, flags)


def _create_run_key(hive: str, key: str, view: int):
    flags = winreg.KEY_SET_VALUE | (view if view else 0)
    return winreg.CreateKeyEx(_hive_constant(hive), key, 0, flags)


def list_registry_items(warnings: list[str] | None = None) -> list[StartupItem]:
    """Lee HKCU/HKLM Run en las vistas 64 y 32 bits."""
    items: list[StartupItem] = []
    warnings = warnings if warnings is not None else []
    for hive_name, _hive, key_path in _RUN_KEYS:
        for view_name, view in _VIEWS:
            try:
                key = _open_run_key(hive_name, key_path, view, winreg.KEY_READ)
            except FileNotFoundError:
                continue
            except PermissionError:
                warnings.append(f"Sin permiso para leer {hive_name}\\{key_path} ({view_name} bits).")
                continue

            try:
                index = 0
                while True:
                    try:
                        name, data, value_type = winreg.EnumValue(key, index)
                    except OSError:
                        break
                    index += 1
                    if not name:
                        continue

                    item_id = f"registry:{hive_name}:{view_name}:{key_path}:{name}"
                    item = StartupItem(
                        id=item_id,
                        kind="registry",
                        name=name,
                        command=_display_value(data),
                        location=f"{hive_name}\\{key_path} ({view_name} bits)",
                        enabled=True,
                        hive=hive_name,
                        key=key_path,
                        view=view,
                        value_type=int(value_type),
                        value_data=_encode_value(data),
                    )
                    reason = network_reason(
                        item.name, item.command, item.location
                    ) or display_reason(item.name, item.command, item.location)
                    if reason:
                        item.protected = True
                        item.protected_reason = reason
                    items.append(item)
            finally:
                key.Close()
    return items


def disable_registry(item: StartupItem) -> None:
    """Borra el valor de Run; el contenido queda en startup_overrides.json."""
    try:
        key = _open_run_key(item.hive, item.key, item.view, winreg.KEY_SET_VALUE)
    except FileNotFoundError:
        return
    try:
        try:
            winreg.DeleteValue(key, item.name)
        except FileNotFoundError:
            pass
    finally:
        key.Close()


def enable_registry(item: StartupItem) -> None:
    """Recrea el valor de Run con su tipo y datos originales."""
    key = _create_run_key(item.hive, item.key, item.view)
    try:
        data = _decode_value(item.value_data)
        winreg.SetValueEx(key, item.name, 0, int(item.value_type), data)
    finally:
        key.Close()


def startup_dirs() -> list[tuple[str, Path]]:
    """Devuelve (scope, ruta) de las carpetas Startup existentes."""
    result: list[tuple[str, Path]] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        result.append(
            ("user", Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup")
        )
    programdata = os.environ.get("PROGRAMDATA")
    if programdata:
        result.append(
            ("common", Path(programdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup")
        )
    return result


def list_folder_items(warnings: list[str] | None = None) -> list[StartupItem]:
    """Lee archivos de las carpetas Startup (usuario y común)."""
    items: list[StartupItem] = []
    warnings = warnings if warnings is not None else []
    for scope, folder in startup_dirs():
        if not folder.exists():
            continue
        try:
            paths = sorted(folder.iterdir(), key=lambda item: item.name.lower())
        except OSError as exc:
            warnings.append(f"No se pudo leer la carpeta Startup {folder}: {exc}")
            continue
        for path in paths:
            if not path.is_file() or path.name.lower() == "desktop.ini":
                continue
            item_id = f"folder:{scope}:{path}"
            item = StartupItem(
                id=item_id,
                kind="folder",
                name=path.name,
                command=str(path),
                location=str(folder),
                enabled=True,
                path=str(path),
                scope=scope,
            )
            reason = network_reason(item.name, item.command, item.location) or display_reason(
                item.name, item.command, item.location
            )
            if reason:
                item.protected = True
                item.protected_reason = reason
            items.append(item)
    return items


class StartupManager:
    """Une elementos activos y deshabilitados, y sabe restaurarlos."""

    def __init__(
        self,
        state_path: Path = STARTUP_OVERRIDES_PATH,
        backup_dir: Path = STARTUP_BACKUP_DIR,
    ) -> None:
        self.state_path = Path(state_path)
        self.backup_dir = Path(backup_dir)
        self.warnings: list[str] = []
        self._overrides = self._load_overrides()

    # --- Persistencia de overrides -------------------------------------

    def _load_overrides(self) -> dict[str, Any]:
        if not self.state_path.exists():
            return {"items": {}}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - se conserva el archivo corrupto
            corrupt = self.state_path.with_name(
                f"{self.state_path.stem}.corrupt-{int(time.time())}.json"
            )
            try:
                self.state_path.replace(corrupt)
            except OSError:
                pass
            self.warnings.append(
                f"startup_overrides.json no era válido ({exc}); se renombró a {corrupt.name}."
            )
            return {"items": {}}
        if not isinstance(data, dict):
            return {"items": {}}
        if not isinstance(data.get("items"), dict):
            self.warnings.append(
                "startup_overrides.json no tenía un objeto 'items' válido; se ignoró."
            )
            data["items"] = {}
        return data

    def _save_overrides(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.state_path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(self._overrides, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temp, self.state_path)

    # --- Lectura --------------------------------------------------------

    def list_items(self) -> list[StartupItem]:
        self.warnings = []
        live: list[StartupItem] = []

        try:
            live.extend(list_registry_items(self.warnings))
        except Exception as exc:  # noqa: BLE001 - se informa en la UI
            self.warnings.append(f"No se pudo leer el registro Run: {exc}")

        try:
            live.extend(list_folder_items(self.warnings))
        except Exception as exc:  # noqa: BLE001
            self.warnings.append(f"No se pudieron leer las carpetas Startup: {exc}")

        live_ids = {item.id for item in live}
        items = list(live)

        for override_id, data in self._overrides.get("items", {}).items():
            if override_id in live_ids:
                continue
            try:
                items.append(self._item_from_override(data))
            except Exception as exc:  # noqa: BLE001
                self.warnings.append(f"Override inválido {override_id}: {exc}")

        items.sort(key=lambda item: (item.name.lower(), item.location.lower()))
        return items

    @staticmethod
    def _item_from_override(data: dict[str, Any]) -> StartupItem:
        item = StartupItem.from_dict(data)
        item.enabled = False
        if not item.protected:
            reason = network_reason(item.name, item.command, item.location) or display_reason(
                item.name, item.command, item.location
            )
            if reason:
                item.protected = True
                item.protected_reason = reason
        return item

    # --- Acciones -------------------------------------------------------

    def disable(self, item: StartupItem) -> str:
        reason = item.protected_reason
        if not reason:
            reason = network_reason(
                item.name, item.command, item.location
            ) or display_reason(item.name, item.command, item.location)
        if reason:
            raise StartupError(
                f"{item.name} está protegido (red/Internet o pantalla/GPU): {reason}"
            )
        if not item.enabled:
            return "ya estaba deshabilitado"

        data = item.to_dict()
        data["enabled"] = False
        data["disabled_at"] = datetime.now().isoformat(timespec="seconds")

        destination: Path | None = None
        if item.kind == "registry":
            pass
        elif item.kind == "folder":
            source = Path(item.path)
            if not source.exists():
                raise StartupError(f"No existe el archivo de inicio: {source}")
            self.backup_dir.mkdir(parents=True, exist_ok=True)
            destination = self.backup_dir / (
                f"{item.scope}_{int(time.time())}_{_safe_name(item.name)}"
            )
            if destination.exists():
                destination = destination.with_name(
                    f"{destination.stem}_{int(time.time_ns() % 1_000_000)}"
                    f"{destination.suffix}"
                )
            data["disabled_path"] = str(destination)
        else:
            raise StartupError(f"Tipo de inicio desconocido: {item.kind}")

        # Guardar el estado reversible antes de tocar el registro o el archivo.
        self._overrides.setdefault("items", {})[item.id] = data
        try:
            self._save_overrides()
        except Exception:
            self._overrides.get("items", {}).pop(item.id, None)
            raise

        try:
            if item.kind == "registry":
                disable_registry(item)
            elif item.kind == "folder":
                if destination is None:
                    raise StartupError(
                        "No se pudo preparar la copia de seguridad del inicio."
                    )
                shutil.move(str(Path(item.path)), str(destination))
        except Exception:
            # Si falla la acción, no dejar un override que afirme que se deshabilitó.
            self._overrides.get("items", {}).pop(item.id, None)
            try:
                self._save_overrides()
            except Exception:
                pass
            raise

        return "deshabilitado"

    def enable(self, item: StartupItem) -> str:
        data = self._overrides.get("items", {}).get(item.id)
        if data is None:
            data = item.to_dict()

        if item.kind == "registry":
            enable_registry(StartupItem.from_dict(data))
        elif item.kind == "folder":
            original = Path(str(data.get("path") or item.path))
            source = Path(str(data.get("disabled_path") or item.disabled_path))
            if original.exists():
                pass
            elif source.exists():
                original.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), str(original))
            else:
                raise StartupError(
                    f"No se encuentra ni el archivo original ni la copia: {original}"
                )
        else:
            raise StartupError(f"Tipo de inicio desconocido: {item.kind}")

        self._overrides.get("items", {}).pop(item.id, None)
        self._save_overrides()
        return "activado"

    # --- Restauración desde backupservices.json -------------------------

    def restore_from_backup(self, backup_items: list[dict[str, Any]]) -> list[str]:
        logs: list[str] = []
        warnings: list[str] = []
        live_ids = {
            item.id
            for item in (list_registry_items(warnings) + list_folder_items(warnings))
        }
        logs.extend(warnings)

        for raw in backup_items:
            try:
                item = StartupItem.from_dict(raw)
            except Exception as exc:  # noqa: BLE001
                logs.append(f"AVISO: elemento de inicio inválido en el respaldo: {exc}")
                continue

            if item.id in live_ids:
                continue

            try:
                if item.id in self._overrides.get("items", {}):
                    self.enable(self._item_from_override(self._overrides["items"][item.id]))
                    logs.append(f"Inicio restaurado: {item.name}")
                elif item.kind == "registry":
                    enable_registry(item)
                    logs.append(f"Inicio recreado en el registro: {item.name}")
                elif item.kind == "folder":
                    original = Path(item.path)
                    if original.exists():
                        continue
                    snapshot = self._snapshot_path(item.snapshot_path)
                    if snapshot and snapshot.exists():
                        original.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(snapshot, original)
                        logs.append(f"Inicio restaurado desde copia: {item.name}")
                    else:
                        logs.append(
                            f"AVISO: no se pudo restaurar {item.name}; falta el archivo y su copia."
                        )
            except Exception as exc:  # noqa: BLE001
                logs.append(f"ERROR restaurando inicio {item.name}: {exc}")

        self._save_overrides()
        return logs

    @staticmethod
    def _snapshot_path(value: str) -> Path | None:
        if not value:
            return None
        path = Path(value)
        return path if path.is_absolute() else PROJECT_DIR / path
