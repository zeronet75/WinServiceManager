"""Gestión de servicios de Windows con la API Win32 (sin pywin32)."""
from __future__ import annotations

import re

from . import winapi
from .critical import critical_reason
from .display import display_reason
from .models import ServiceInfo
from .network import network_reason

STATE_LABELS = {
    winapi.SERVICE_STOPPED: "Detenido",
    winapi.SERVICE_START_PENDING: "Iniciando",
    winapi.SERVICE_STOP_PENDING: "Deteniendo",
    winapi.SERVICE_RUNNING: "En ejecución",
    winapi.SERVICE_CONTINUE_PENDING: "Continuando",
    winapi.SERVICE_PAUSE_PENDING: "Pausando",
    winapi.SERVICE_PAUSED: "Pausado",
}
STATE_CODES = {label: code for code, label in STATE_LABELS.items()}

START_LABELS = {
    winapi.SERVICE_BOOT_START: "Arranque",
    winapi.SERVICE_SYSTEM_START: "Sistema",
    winapi.SERVICE_AUTO_START: "Automático",
    winapi.SERVICE_DEMAND_START: "Manual",
    winapi.SERVICE_DISABLED: "Deshabilitado",
}
START_CODES = {label: code for code, label in START_LABELS.items()}

# Opciones que la interfaz permite cambiar. Los tipos Arranque/Sistema se
# muestran pero no se editan: son propios de controladores y servicios kernel.
UI_START_OPTIONS = ["Automático", "Manual", "Deshabilitado"]


def state_label(code: int) -> str:
    return STATE_LABELS.get(code, f"Desconocido ({code})")


def start_label(code: int) -> str:
    return START_LABELS.get(code, f"Desconocido ({code})")


def start_code(label: str) -> int:
    return START_CODES.get(label, -1)


_PER_USER_SERVICE_RE = re.compile(r"_[0-9a-f]{5}$", re.IGNORECASE)


def is_per_user_service(name: str) -> bool:
    """True para servicios por usuario con sufijo de sesión volátil."""
    return bool(_PER_USER_SERVICE_RE.search(name.strip()))


class ServiceManager:
    """Operaciones de lectura y escritura sobre el gestor de servicios."""

    def __init__(self) -> None:
        # Motivos de protección calculados en la última enumeración completa.
        # Incluye dependencias de servicios críticos.
        self._protected_reasons: dict[str, str] = {}

    def list_services(self) -> list[ServiceInfo]:
        """Enumera todos los servicios Win32 y lee su configuración.

        La lectura de configuración se hace servicio a servicio y se tolera un
        acceso denegado: el servicio se muestra igualmente con tipo
        ``Desconocido``.
        """
        scm = winapi.open_scm()
        try:
            services: list[ServiceInfo] = []
            dependencies_by_name: dict[str, list[str]] = {}
            for raw in winapi.enum_services(scm):
                start_type = "Desconocido"
                start_type_code = -1
                executable = ""
                try:
                    config = winapi.query_config(scm, raw.name)
                    start_type_code = config.start_type
                    start_type = start_label(config.start_type)
                    executable = config.binary_path
                    dependencies_by_name[raw.name.lower()] = config.dependencies
                except winapi.WinApiError:
                    # Servicios protegidos por el sistema o en proceso de borrado.
                    pass

                explicit_reason = critical_reason(raw.name)
                # No se usa la ruta del ejecutable aquí: muchos servicios
                # legítimos llevan ``-k NetworkService`` en la línea de
                # comandos y se marcarían como red sin serlo.
                network_note = network_reason(raw.name, raw.display_name or "")
                display_note = display_reason(raw.name, raw.display_name or "")
                protected = bool(explicit_reason or network_note or display_note)

                services.append(
                    ServiceInfo(
                        name=raw.name,
                        display_name=raw.display_name or raw.name,
                        state=state_label(raw.state),
                        state_code=raw.state,
                        start_type=start_type,
                        start_type_code=start_type_code,
                        executable=executable,
                        pid=raw.pid,
                        critical=protected,
                        critical_reason=explicit_reason or network_note or display_note,
                        network_protected=bool(network_note),
                        display_protected=bool(display_note),
                    )
                )

            # Proteger también las dependencias de los servicios críticos:
            # si RPC depende de X, deshabilitar X podría tumbar RPC en el
            # siguiente arranque. Se recorre la cadena de dependencias.
            self._protect_critical_dependencies(services, dependencies_by_name)
            self._protected_reasons = {
                service.name.lower(): service.critical_reason
                for service in services
                if service.critical
            }
            services.sort(key=lambda item: (item.display_name.lower(), item.name.lower()))
            return services
        finally:
            winapi.close_handle(scm)

    @staticmethod
    def _protect_critical_dependencies(
        services: list[ServiceInfo],
        dependencies_by_name: dict[str, list[str]],
    ) -> None:
        names = {service.name.lower() for service in services}
        protected = {service.name.lower() for service in services if service.critical}
        pending = list(protected)

        while pending:
            current = pending.pop()
            for dependency in dependencies_by_name.get(current, []):
                key = dependency.strip().lstrip("+").lower()
                if key and key in names and key not in protected:
                    protected.add(key)
                    pending.append(key)

        for service in services:
            if service.name.lower() in protected and not service.critical:
                service.critical = True
                service.critical_reason = "Dependencia de un servicio crítico."

    def refresh_states(self) -> dict[str, str]:
        """Devuelve solo nombre -> estado; es la lectura periódica barata."""
        scm = winapi.open_scm()
        try:
            return {
                raw.name: state_label(raw.state)
                for raw in winapi.enum_services(scm)
            }
        finally:
            winapi.close_handle(scm)

    def start(self, name: str) -> str:
        scm = winapi.open_scm()
        try:
            return winapi.start_service(scm, name)
        finally:
            winapi.close_handle(scm)

    def _protected_reason(self, scm, name: str) -> str:
        """Motivo por el que un servicio no debe detenerse ni deshabilitarse."""
        cached = self._protected_reasons.get(name.lower())
        if cached:
            return cached

        display_name = ""
        try:
            config = winapi.query_config(scm, name)
            display_name = config.display_name
        except winapi.WinApiError:
            # Sin configuración legible, quedan las listas por nombre.
            pass

        # No se usa la ruta del ejecutable: muchos servicios legítimos llevan
        # «-k NetworkService» y se marcarían como red sin serlo (p. ej. DoSvc).
        return (
            critical_reason(name)
            or network_reason(name, display_name)
            or display_reason(name, display_name)
        )

    def stop(self, name: str, timeout: float = 25.0) -> str:
        scm = winapi.open_scm()
        try:
            reason = self._protected_reason(scm, name)
            if reason:
                raise PermissionError(
                    f"Servicio protegido: {name}. No se puede detener. {reason}"
                )
            return winapi.stop_service(scm, name, timeout=timeout)
        finally:
            winapi.close_handle(scm)

    def set_start_type(self, name: str, label: str) -> str:
        code = start_code(label)
        if code < 0:
            raise ValueError(f"Tipo de inicio no válido: {label!r}")
        scm = winapi.open_scm()
        try:
            if code == winapi.SERVICE_DISABLED:
                reason = self._protected_reason(scm, name)
                if reason:
                    raise PermissionError(
                        f"Servicio protegido: {name}. No se puede deshabilitar. {reason}"
                    )
            winapi.change_start_type(scm, name, code)
            return f"tipo de inicio cambiado a {label}"
        finally:
            winapi.close_handle(scm)
