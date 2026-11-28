"""Comprobación previa al reinicio de servicios protegidos.

Compara el estado actual con backupservices.json y avisa si un servicio
protegido (crítico, red/Internet o pantalla/GPU) que estaba activo en el
respaldo ahora está parado o deshabilitado. También revisa una lista mínima de
servicios que deben estar en ejecución incluso si no hay respaldo.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import winapi
from .models import ServiceInfo
from .services import start_label

# Servicios que deben estar en ejecución para que el equipo sea usable.
# No se incluyen servicios legítimamente manuales/parados (WinRM, RemoteAccess,
# GraphicsPerfSvc, DisplayEnhancementService, etc.).
MUST_RUN_SERVICES: dict[str, str] = {
    # Pantalla/GPU
    "nvdisplay.containerlocalsystem": "pantalla NVIDIA",
    "nvcontainerlocalsystem": "pantalla NVIDIA",
    "dispbrokerdesktopsvc": "directivas de pantalla",
    # Red básica
    "dhcp": "DHCP",
    "dnscache": "DNS",
    "nsi": "interfaz de red",
    "netprofm": "lista de redes",
    "nlasvc": "ubicación de red",
    "lanmanworkstation": "cliente de red",
    "wcmsvc": "conexiones de Windows",
    "bfe": "filtrado de red",
    "mpssvc": "firewall",
    # Núcleo de Windows
    "rpcss": "RPC",
    "dcomlaunch": "DCOM",
    "plugplay": "Plug and Play",
    "power": "energía",
    "eventlog": "registro de eventos",
    "schedule": "programador de tareas",
    "profsvc": "perfiles de usuario",
    "usermanager": "administrador de usuarios",
    "systemeventsbroker": "eventos del sistema",
    "brokerinfrastructure": "tareas en segundo plano",
    "lsasrv": "seguridad local",
    "samss": "cuentas de seguridad",
    "keyiso": "claves CNG",
}

_RUNNING_STATES = {
    winapi.SERVICE_RUNNING,
    winapi.SERVICE_START_PENDING,
    winapi.SERVICE_CONTINUE_PENDING,
}

# Servicios protegidos que se detienen solos tras un periodo de inactividad
# (tienen triggers de inicio). Su estado "Detenido" es normal: Windows los
# arranca cuando los necesita. Si se deshabilitan, sí se avisa.
SELF_STOPPING_SERVICES: frozenset[str] = frozenset({"sppsvc", "gpsvc"})


@dataclass
class ProtectedIssue:
    name: str
    display_name: str
    state: str
    start_type: str
    detail: str
    critical_reason: str


def check_protected(
    services: list[ServiceInfo],
    backup_data: dict[str, Any] | None = None,
) -> list[ProtectedIssue]:
    """Devuelve los servicios protegidos que requieren atención."""
    backup: dict[str, dict[str, Any]] = {}
    if backup_data:
        for raw in backup_data.get("services", []):
            name = str(raw.get("name", "")).strip().lower()
            if name:
                backup[name] = raw

    issues: list[ProtectedIssue] = []
    seen: set[tuple[str, str]] = set()

    def add(service: ServiceInfo, detail: str) -> None:
        key = (service.name.lower(), detail)
        if key in seen:
            return
        seen.add(key)
        issues.append(
            ProtectedIssue(
                name=service.name,
                display_name=service.display_name,
                state=service.state,
                start_type=service.start_type,
                detail=detail,
                critical_reason=service.critical_reason,
            )
        )

    for service in services:
        if not service.critical:
            continue

        base = backup.get(service.name.lower())
        if base is not None:
            try:
                base_state = int(base.get("state_code", -1))
                base_start = int(base.get("start_type_code", -1))
            except (TypeError, ValueError):
                base_state = -1
                base_start = -1

            if (
                base_state in _RUNNING_STATES
                and service.state_code not in _RUNNING_STATES
                and service.name.lower() not in SELF_STOPPING_SERVICES
                and base_start
                in (
                    winapi.SERVICE_BOOT_START,
                    winapi.SERVICE_SYSTEM_START,
                    winapi.SERVICE_AUTO_START,
                )
            ):
                add(
                    service,
                    f"estaba en ejecución en el respaldo y ahora está {service.state}.",
                )

            if (
                base_start in (winapi.SERVICE_AUTO_START, winapi.SERVICE_DEMAND_START)
                and service.start_type_code == winapi.SERVICE_DISABLED
            ):
                add(
                    service,
                    f"estaba {start_label(base_start)} en el respaldo y ahora está "
                    "Deshabilitado.",
                )
        else:
            # Sin entrada en el respaldo: comprobación mínima.
            if service.start_type_code == winapi.SERVICE_DISABLED:
                add(service, "está protegido y deshabilitado, y no está en el respaldo.")
            if (
                service.name.lower() in MUST_RUN_SERVICES
                and service.state_code not in _RUNNING_STATES
            ):
                add(service, "es un servicio protegido que debería estar en ejecución.")

    return issues


def format_issue(issue: ProtectedIssue) -> str:
    return f"{issue.display_name} ({issue.name}): {issue.detail}"
