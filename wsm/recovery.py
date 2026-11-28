"""Recuperación selectiva de servicios protegidos.

Solo toca servicios críticos, de red/Internet o de pantalla/GPU. No modifica
servicios no esenciales ni programas de inicio, y nunca detiene un servicio:
solo lo reactiva o lo arranca si el respaldo dice que estaba activo.
"""
from __future__ import annotations

from typing import Any

from . import winapi
from .health import MUST_RUN_SERVICES, SELF_STOPPING_SERVICES
from .services import ServiceManager, start_label


def reactivate_protected_services(
    service_manager: ServiceManager,
    backup_data: dict[str, Any] | None = None,
) -> list[str]:
    backend = {
        str(raw.get("name", "")).strip().lower(): raw
        for raw in (backup_data or {}).get("services", [])
        if str(raw.get("name", "")).strip()
    }
    services = service_manager.list_services()
    logs: list[str] = []
    started = 0
    reenabled = 0
    errors = 0

    for service in services:
        if not service.critical:
            continue

        base = backend.get(service.name.lower())
        try:
            target_start = int(base.get("start_type_code", -1)) if base else -1
            target_state = int(base.get("state_code", -1)) if base else -1
        except (TypeError, ValueError):
            target_start = -1
            target_state = -1
        must_run = service.name.lower() in MUST_RUN_SERVICES

        # 1) Salir de Deshabilitado solo si el respaldo dice Automático/Manual
        #    (o si es un servicio mínimo sin entrada en el respaldo).
        if service.start_type_code == winapi.SERVICE_DISABLED:
            new_start = -1
            if target_start in (winapi.SERVICE_AUTO_START, winapi.SERVICE_DEMAND_START):
                new_start = target_start
            elif base is None and must_run:
                new_start = winapi.SERVICE_AUTO_START

            if new_start >= 0:
                label = start_label(new_start)
                try:
                    service_manager.set_start_type(service.name, label)
                    logs.append(f"{service.name}: reactivado a {label}.")
                    reenabled += 1
                    service.start_type_code = new_start
                except Exception as exc:  # noqa: BLE001
                    errors += 1
                    logs.append(f"ERROR reactivando {service.name}: {exc}")
                    continue
            else:
                # Estaba deshabilitado en el respaldo: se respeta.
                continue

        # 2) Arrancar solo si el respaldo dice que estaba en ejecución (o si es
        #    un servicio mínimo sin entrada en el respaldo). Nunca se detiene.
        #    Los servicios que se detienen solos (p. ej. sppsvc) no se fuerzan:
        #    Windows los arranca con su trigger cuando hacen falta.
        should_start = (
            service.name.lower() not in SELF_STOPPING_SERVICES
            and (
                must_run
                or (
                    target_start
                    in (
                        winapi.SERVICE_BOOT_START,
                        winapi.SERVICE_SYSTEM_START,
                        winapi.SERVICE_AUTO_START,
                    )
                    and target_state
                    in (
                        winapi.SERVICE_RUNNING,
                        winapi.SERVICE_START_PENDING,
                        winapi.SERVICE_CONTINUE_PENDING,
                    )
                )
            )
        )

        if should_start and service.state_code not in (
            winapi.SERVICE_RUNNING,
            winapi.SERVICE_START_PENDING,
            winapi.SERVICE_CONTINUE_PENDING,
        ):
            try:
                detail = service_manager.start(service.name)
                logs.append(f"{service.name}: arrancado ({detail}).")
                started += 1
            except winapi.WinApiError as exc:
                if exc.code == winapi.ERROR_ACCESS_DENIED:
                    logs.append(
                        f"AVISO: {service.name} no permite inicio manual; "
                        "Windows lo iniciará por su trigger."
                    )
                else:
                    errors += 1
                    logs.append(f"ERROR arrancando {service.name}: {exc}")
            except Exception as exc:  # noqa: BLE001
                errors += 1
                logs.append(f"ERROR arrancando {service.name}: {exc}")

    logs.append(
        f"Reactivación de protegidos: {reenabled} reactivados, "
        f"{started} arrancados, {errors} errores."
    )
    return logs
