"""Acción masiva: deshabilitar servicios no esenciales y programas de inicio.

Alcance deliberadamente conservador:

* Servicios: solo los que tienen inicio **Automático**, no están marcados como
  críticos y no son dependencia de un servicio crítico.
* Programas de inicio: todos los que estén activos.

Por defecto no se detienen los servicios que ya están en ejecución: solo se
cambia su tipo de inicio a Deshabilitado. La variante ``stop_running=True`` sí
intenta detenerlos. En ambos casos la acción es reversible con "Recargar
servicios predeterminados" y se apoya en el respaldo previo.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .backup import BackupManager, BackupError
from .models import ServiceInfo, StartupItem
from .paths import STATE_DIR
from .services import ServiceManager, is_per_user_service
from .startup import StartupManager
from . import winapi


@dataclass
class BulkPlan:
    services: list[ServiceInfo]
    startup: list[StartupItem]

    @property
    def total(self) -> int:
        return len(self.services) + len(self.startup)


class BulkDisabler:
    """Calcula y ejecuta la deshabilitación masiva."""

    def __init__(
        self,
        service_manager: ServiceManager,
        startup_manager: StartupManager,
        backup_manager: BackupManager,
    ) -> None:
        self.service_manager = service_manager
        self.startup_manager = startup_manager
        self.backup_manager = backup_manager

    def plan(
        self,
        services: list[ServiceInfo] | None = None,
        startup: list[StartupItem] | None = None,
    ) -> BulkPlan:
        services = services if services is not None else self.service_manager.list_services()
        startup = startup if startup is not None else self.startup_manager.list_items()

        targets = [
            service
            for service in services
            if not service.critical
            and service.start_type_code == winapi.SERVICE_AUTO_START
            and not is_per_user_service(service.name)
        ]
        startup_targets = [
            item for item in startup if item.enabled and not item.protected
        ]
        return BulkPlan(services=targets, startup=startup_targets)

    def run(
        self,
        services: list[ServiceInfo],
        startup: list[StartupItem],
        plan: BulkPlan | None = None,
        stop_running: bool = False,
    ) -> list[str]:
        plan = plan or self.plan(services, startup)
        logs: list[str] = []

        if plan.total == 0:
            return ["No hay servicios no esenciales automáticos ni programas de inicio activos."]

        protected_startup = [item for item in startup if item.enabled and item.protected]
        if protected_startup:
            logs.append(
                f"Programas protegidos (red/Internet o pantalla/GPU) que no se tocan: "
                f"{len(protected_startup)}."
            )
        protected_network_services = [s for s in services if s.network_protected]
        if protected_network_services:
            logs.append(
                f"Servicios de red/Internet protegidos (no se tocan): "
                f"{len(protected_network_services)}."
            )
        protected_display_services = [s for s in services if s.display_protected]
        if protected_display_services:
            logs.append(
                f"Servicios de pantalla/GPU protegidos (no se tocan): "
                f"{len(protected_display_services)}."
            )

        # 1) Garantizar que existe una copia del estado ORIGINAL. Si ya existe,
        #    no se sobrescribe: es la que usará "Recargar servicios predeterminados".
        if not self.backup_manager.exists():
            self.backup_manager.create(services, startup)
            logs.append(f"Copia de seguridad original creada: {self.backup_manager.path}")
        else:
            try:
                self.backup_manager.load()
            except BackupError as exc:
                raise BackupError(
                    "El backupservices.json existente no es válido; no se modificó nada. "
                    f"Detalle: {exc}"
                ) from exc
            logs.append("Se conserva la copia de seguridad existente como estado original.")

        # 2) Snapshot extra del estado justo antes de esta acción, por si el
        #    usuario quiere comparar o recuperar algo fuera de la restauración.
        try:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safety = BackupManager(STATE_DIR / f"pre_bulk_{stamp}.json")
            safety.create(services, startup)
            logs.append(f"Snapshot previo guardado: {safety.path.name}")
        except Exception as exc:  # noqa: BLE001 - no impide la acción principal
            logs.append(f"AVISO: no se pudo guardar el snapshot previo: {exc}")

        # 3) Servicios: cambiar solo el tipo de inicio y, si se pide, detener
        #    los que estén en ejecución.
        service_ok = 0
        service_errors = 0
        stop_ok = 0
        stop_errors = 0
        stop_skipped = 0
        stop_blocked = 0
        stoppable_states = {
            winapi.SERVICE_RUNNING,
            winapi.SERVICE_START_PENDING,
            winapi.SERVICE_CONTINUE_PENDING,
            winapi.SERVICE_PAUSED,
        }

        for service in plan.services:
            disabled = False
            try:
                self.service_manager.set_start_type(service.name, "Deshabilitado")
                service_ok += 1
                disabled = True
            except Exception as exc:  # noqa: BLE001
                service_errors += 1
                logs.append(f"ERROR servicio {service.name}: {exc}")

            if not stop_running:
                continue
            if not disabled:
                stop_blocked += 1
                logs.append(
                    f"OMITIDO: no se detiene {service.name} porque no se pudo deshabilitar."
                )
                continue
            if service.state_code not in stoppable_states:
                stop_skipped += 1
                continue
            try:
                self.service_manager.stop(service.name, timeout=8.0)
                stop_ok += 1
            except Exception as exc:  # noqa: BLE001
                stop_errors += 1
                logs.append(f"ERROR deteniendo {service.name}: {exc}")

        logs.append(
            f"Servicios deshabilitados: {service_ok}/{len(plan.services)} "
            f"(errores: {service_errors})."
        )
        if stop_running:
            logs.append(
                f"Servicios detenidos: {stop_ok}/{stop_ok + stop_errors} "
                f"(ya estaban parados o en transición: {stop_skipped}; "
                f"no detenidos por fallo de deshabilitación: {stop_blocked}; "
                f"errores: {stop_errors})."
            )

        # 4) Programas de inicio: mover/borrar y guardar override.
        startup_ok = 0
        startup_errors = 0
        for item in plan.startup:
            try:
                self.startup_manager.disable(item)
                startup_ok += 1
            except Exception as exc:  # noqa: BLE001
                startup_errors += 1
                logs.append(f"ERROR inicio {item.name}: {exc}")
        logs.append(
            f"Programas de inicio deshabilitados: {startup_ok}/{len(plan.startup)} "
            f"(errores: {startup_errors})."
        )

        if stop_running:
            logs.append(
                "Se intentó detener los servicios que estaban en ejecución. "
                "Algunos pueden tardar en parar o requerir reinicio; revisa los "
                "errores. Para volver atrás usa 'Recargar servicios predeterminados'."
            )
        else:
            logs.append(
                "Los servicios que ya estaban en ejecución siguen activos hasta que se "
                "detengan o reinicies Windows. Para volver atrás usa "
                "'Recargar servicios predeterminados'."
            )
        return logs
