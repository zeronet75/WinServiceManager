"""Copia de seguridad y restauración de servicios y programas de inicio."""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from . import winapi
from .models import ServiceInfo, StartupItem
from .paths import BACKUP_PATH, PROJECT_DIR, STARTUP_SNAPSHOT_DIR
from .services import START_LABELS, STATE_CODES, is_per_user_service, start_code
from .startup import StartupManager


class BackupError(RuntimeError):
    """Error controlado al crear, leer o restaurar backupservices.json."""


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._")
    return (cleaned or "item")[:80]


class BackupManager:
    """Gestiona ``backupservices.json`` y la restauración del estado original."""

    def __init__(self, path: Path = BACKUP_PATH) -> None:
        self.path = Path(path)

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> dict[str, Any]:
        if not self.path.is_file():
            raise BackupError(f"No existe el respaldo: {self.path}")
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise BackupError(f"No se pudo leer {self.path.name}: {exc}") from exc
        if not isinstance(data, dict):
            raise BackupError("El respaldo no es un objeto JSON válido.")
        if not isinstance(data.get("services"), list) or not isinstance(data.get("startup"), list):
            raise BackupError("El respaldo no contiene las listas 'services' y 'startup'.")
        return data

    def create(
        self,
        services: list[ServiceInfo],
        startup_items: list[StartupItem],
    ) -> dict[str, Any]:
        """Crea el respaldo de forma atómica.

        Solo se guardan los programas de inicio activos en este momento. Los
        que ya estaban deshabilitados no forman parte del estado original.
        """
        STARTUP_SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)

        startup_payload: list[dict[str, Any]] = []
        for item in startup_items:
            if not item.enabled:
                continue
            data = item.to_dict()
            if item.kind == "folder" and item.path:
                source = Path(item.path)
                if source.is_file():
                    snapshot = STARTUP_SNAPSHOT_DIR / (
                        f"{item.scope}_{_safe_name(item.name)}"
                    )
                    if snapshot.exists():
                        snapshot = snapshot.with_name(
                            f"{snapshot.stem}_{int(datetime.now().timestamp())}{snapshot.suffix}"
                        )
                    shutil.copy2(source, snapshot)
                    data["snapshot_path"] = str(snapshot.relative_to(PROJECT_DIR))
            startup_payload.append(data)

        payload: dict[str, Any] = {
            "schema_version": 1,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "computer": platform.node(),
            "services": [service.to_dict() for service in services],
            "startup": startup_payload,
        }

        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temp, self.path)
        return payload

    def restore(
        self,
        service_manager,
        startup_manager: StartupManager,
    ) -> list[str]:
        """Restaura el estado de los servicios y programas del respaldo.

        Los servicios críticos nunca se detienen ni se deshabilitan desde la
        restauración: si el respaldo los tenía parados (algo anómalo), se deja
        constancia y se omite la parada. Sí se permite arrancarlos o devolverles
        un tipo de inicio seguro.
        """
        data = self.load()
        logs: list[str] = []
        valid_states = set(STATE_CODES.values())
        per_user_skipped = 0
        pending_starts: list[str] = []

        current_services = {
            service.name.lower(): service
            for service in service_manager.list_services()
        }

        for raw in data.get("services", []):
            name = str(raw.get("name", "")).strip()
            if not name:
                continue
            if is_per_user_service(name):
                per_user_skipped += 1
                continue

            current = current_services.get(name.lower())
            if current is None:
                logs.append(f"AVISO: el servicio {name} ya no existe; se omite.")
                continue

            try:
                target_start = int(raw.get("start_type_code", -1))
            except (TypeError, ValueError):
                target_start = -1
            if target_start < 0:
                target_start = start_code(str(raw.get("start_type", "")))
            if target_start not in START_LABELS:
                logs.append(
                    f"AVISO: tipo de inicio inválido en el respaldo para {name}; "
                    "se omite ese servicio."
                )
                continue

            try:
                target_state = int(raw.get("state_code", -1))
            except (TypeError, ValueError):
                target_state = -1
            if target_state < 0:
                target_state = STATE_CODES.get(str(raw.get("state", "")), -1)
            if target_state not in valid_states:
                logs.append(
                    f"AVISO: estado inválido en el respaldo para {name}; "
                    "solo se restaura el tipo de inicio."
                )
                target_state = -1

            critical = bool(current.critical or raw.get("critical", False))

            # 1) Tipo de inicio.
            if target_start != current.start_type_code:
                if critical and target_start == winapi.SERVICE_DISABLED:
                    logs.append(
                        f"OMITIDO: {name} está protegido; no se deshabilita desde la restauración."
                    )
                else:
                    label = START_LABELS.get(target_start)
                    if label:
                        try:
                            service_manager.set_start_type(name, label)
                            logs.append(f"{name}: tipo de inicio restaurado a {label}.")
                        except Exception as exc:  # noqa: BLE001
                            logs.append(f"ERROR cambiando tipo de inicio de {name}: {exc}")

            # 2) Estado de ejecución.
            if target_state == winapi.SERVICE_RUNNING and current.state_code != winapi.SERVICE_RUNNING:
                if target_start == winapi.SERVICE_DISABLED:
                    logs.append(
                        f"AVISO: {name} estaba en ejecución pero deshabilitado en el respaldo; "
                        "no se puede arrancar hasta cambiar el tipo de inicio."
                    )
                else:
                    try:
                        detail = service_manager.start(name)
                        logs.append(f"{name}: {detail}.")
                    except winapi.WinApiError as exc:
                        if exc.code == winapi.ERROR_ACCESS_DENIED:
                            logs.append(
                                f"AVISO: {name} no permite inicio manual; "
                                "Windows lo iniciará por su trigger."
                            )
                        elif exc.code == winapi.ERROR_SERVICE_DEPENDENCY_FAIL:
                            pending_starts.append(name)
                            logs.append(
                                f"AVISO: {name} no arrancó por una dependencia; "
                                "se reintentará al final."
                            )
                        else:
                            logs.append(f"ERROR arrancando {name}: {exc}")
                    except Exception as exc:  # noqa: BLE001
                        logs.append(f"ERROR arrancando {name}: {exc}")

            elif (
                target_state in valid_states
                and target_state != winapi.SERVICE_RUNNING
                and current.state_code == winapi.SERVICE_RUNNING
            ):
                if critical:
                    logs.append(
                        f"OMITIDO: {name} está protegido y estaba en ejecución; no se detiene."
                    )
                else:
                    try:
                        detail = service_manager.stop(name)
                        logs.append(f"{name}: {detail}.")
                    except Exception as exc:  # noqa: BLE001
                        logs.append(f"ERROR deteniendo {name}: {exc}")

        # Reintento de arranques que fallaron solo por dependencias.
        # Al restaurar en orden de respaldo, una dependencia puede arrancar
        # después del servicio que la necesita (p. ej. SENS/EventSystem).
        for name in pending_starts:
            try:
                detail = service_manager.start(name)
                logs.append(f"{name}: {detail} (reintento).")
            except winapi.WinApiError as exc:
                if exc.code == winapi.ERROR_ACCESS_DENIED:
                    logs.append(
                        f"AVISO: {name} no permite inicio manual; "
                        "Windows lo iniciará por su trigger."
                    )
                else:
                    logs.append(f"ERROR arrancando {name} (reintento): {exc}")
            except Exception as exc:  # noqa: BLE001
                logs.append(f"ERROR arrancando {name} (reintento): {exc}")

        if per_user_skipped:
            logs.append(
                f"AVISO: {per_user_skipped} servicios por usuario se omiten porque "
                "su sufijo de sesión cambia entre arranques."
            )

        try:
            logs.extend(startup_manager.restore_from_backup(data.get("startup", [])))
        except Exception as exc:  # noqa: BLE001
            logs.append(f"ERROR restaurando programas de inicio: {exc}")

        return logs
