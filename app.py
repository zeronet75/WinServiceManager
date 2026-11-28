#!/usr/bin/env python3
"""Punto de entrada de WinServiceManager.

Modos:
  * Normal: solicita UAC, abre la interfaz y crea/lee backupservices.json.
  * --self-test: comprobación de solo lectura (sin UAC, sin GUI).
  * --backup-only: crea backupservices.json sin abrir la interfaz.

Este proyecto es independiente: no importa nada de otros proyectos.
"""
from __future__ import annotations

import argparse
import atexit
import os
import sys
import traceback


def _configure_console_utf8() -> None:
    """Evita mojibake en consolas Windows con página OEM (cp850, cp437...)."""
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        old_out = kernel32.GetConsoleOutputCP()
        old_in = kernel32.GetConsoleCP()
        kernel32.SetConsoleOutputCP(65001)
        kernel32.SetConsoleCP(65001)

        def _restore() -> None:
            try:
                kernel32.SetConsoleOutputCP(old_out)
                kernel32.SetConsoleCP(old_in)
            except Exception:  # noqa: BLE001
                pass

        atexit.register(_restore)
    except Exception:  # noqa: BLE001
        pass
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream is not None:
                stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass


def _self_test() -> int:
    from wsm.backup import BackupManager
    from wsm.bulk import BulkDisabler
    from wsm.critical import CRITICAL_PREFIXES, CRITICAL_SERVICES
    from wsm.health import check_protected as check_protected_services
    from wsm.paths import BACKUP_PATH
    from wsm.services import ServiceManager
    from wsm.startup import StartupManager

    service_manager = ServiceManager()
    services = service_manager.list_services()
    startup_manager = StartupManager()
    startup = startup_manager.list_items()
    running = sum(1 for service in services if service.state_code == 4)
    critical = sum(1 for service in services if service.critical)

    print(f"Servicios enumerados: {len(services)}")
    print(f"  En ejecución:       {running}")
    print(f"  Críticos marcados:  {critical}")
    print(f"Programas de inicio:  {len(startup)}")
    print(f"  Activos:            {sum(1 for item in startup if item.enabled)}")
    print(f"  Deshabilitados:     {sum(1 for item in startup if not item.enabled)}")
    print(f"Servicios críticos configurados: {len(CRITICAL_SERVICES)} (+{len(CRITICAL_PREFIXES)} prefijos)")
    print(
        "Servicios de red/Internet protegidos: "
        f"{sum(1 for service in services if service.network_protected)}"
    )
    print(
        "Servicios de pantalla/GPU protegidos: "
        f"{sum(1 for service in services if service.display_protected)}"
    )
    print(
        "Programas de inicio protegidos (red/Internet o pantalla/GPU): "
        f"{sum(1 for item in startup if item.protected)}"
    )
    disabler = BulkDisabler(service_manager, startup_manager, BackupManager())
    plan = disabler.plan(services, startup)
    print(
        "Objetivo 'Deshabilitar servicios básicos': "
        f"{len(plan.services)} servicios y {len(plan.startup)} inicios."
    )
    running_targets = sum(
        1 for service in plan.services if service.state_code in (4, 2, 5, 7)
    )
    print(
        f"  De ellos, la variante agresiva detendría {running_targets} servicios "
        "que están en ejecución."
    )
    print(f"Backupservices.json: {BACKUP_PATH} (existe={BACKUP_PATH.exists()})")
    backup_data = None
    if BACKUP_PATH.exists():
        try:
            backup_data = BackupManager().load()
        except Exception as exc:  # noqa: BLE001
            print(f"AVISO: no se pudo leer el respaldo: {exc}")
    issues = check_protected_services(services, backup_data)
    print(f"Servicios protegidos con problemas: {len(issues)}")
    for issue in issues[:10]:
        print(f"  - {issue.display_name} ({issue.name}): {issue.detail}")
    for warning in startup_manager.warnings:
        print(f"AVISO: {warning}")
    return 0


def _backup_only(force: bool = False) -> int:
    from wsm.backup import BackupManager
    from wsm.paths import BACKUP_PATH
    from wsm.services import ServiceManager
    from wsm.startup import StartupManager

    if BACKUP_PATH.exists() and not force:
        print(f"Ya existe {BACKUP_PATH}. No se sobrescribe sin --force.")
        return 1

    service_manager = ServiceManager()
    startup_manager = StartupManager()
    services = service_manager.list_services()
    startup = startup_manager.list_items()
    data = BackupManager().create(services, startup)

    print(f"Copia creada en: {BACKUP_PATH}")
    print(f"Servicios: {len(services)}")
    print(f"Programas de inicio: {len(data.get('startup', []))}")
    for warning in startup_manager.warnings:
        print(f"AVISO: {warning}")
    return 0


def main() -> int:
    _configure_console_utf8()
    parser = argparse.ArgumentParser(
        description="Gestor de servicios y programas de inicio de Windows."
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Enumera servicios/inicios y sale; no requiere UAC ni abre la GUI.",
    )
    parser.add_argument(
        "--backup-only",
        action="store_true",
        help="Crea backupservices.json y sale; no abre la GUI.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Permite que --backup-only sobrescriba backupservices.json.",
    )
    parser.add_argument(
        "--no-elevate",
        action="store_true",
        help="No solicita UAC (solo para depuración; muchas acciones fallarán).",
    )
    args = parser.parse_args()

    if args.self_test:
        return _self_test()
    if args.backup_only:
        return _backup_only(force=args.force)

    if not args.no_elevate:
        from wsm.elevation import ensure_admin

        ensure_admin()

    from wsm.ui import App

    app = App()
    app.mainloop()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001 - error fatal antes de abrir la GUI
        traceback.print_exc()
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None,
                "WinServiceManager no pudo arrancar.\n\n"
                "Ejecuta `python app.py --self-test` en una consola para ver el detalle.",
                "WinServiceManager",
                0x10,
            )
        except Exception:
            pass
        raise SystemExit(1) from None
