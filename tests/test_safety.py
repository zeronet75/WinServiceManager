"""Pruebas de regresión de las protecciones de seguridad de WinServiceManager.

No requieren administrador, no modifican servicios reales y no tocan el
registro: usan mocks y directorios temporales.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from wsm import winapi
from wsm.backup import BackupManager
from wsm.bulk import BulkDisabler, BulkPlan
from wsm.critical import critical_reason
from wsm.health import check_protected
from wsm.models import ServiceInfo, StartupItem
from wsm.recovery import reactivate_protected_services
from wsm.services import ServiceManager
from wsm.startup import StartupError, StartupManager


class ServiceProtectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manager = ServiceManager()
        self.manager._protected_reasons = {"wlansvc": "Servicio Wi-Fi."}

    @mock.patch("wsm.services.winapi.close_handle")
    @mock.patch("wsm.services.winapi.open_scm", return_value=123)
    @mock.patch("wsm.services.winapi.stop_service")
    def test_stop_protected_service_is_blocked(
        self, stop_service, _open_scm, _close_handle
    ) -> None:
        with self.assertRaises(PermissionError):
            self.manager.stop("WlanSvc")
        stop_service.assert_not_called()

    @mock.patch("wsm.services.winapi.close_handle")
    @mock.patch("wsm.services.winapi.open_scm", return_value=123)
    @mock.patch("wsm.services.winapi.change_start_type")
    def test_disable_protected_service_is_blocked(
        self, change_start_type, _open_scm, _close_handle
    ) -> None:
        with self.assertRaises(PermissionError):
            self.manager.set_start_type("WlanSvc", "Deshabilitado")
        change_start_type.assert_not_called()

    def test_windows_image_acquisition_services_are_protected(self) -> None:
        self.assertIn("WIA", critical_reason("StiSvc"))
        self.assertIn("imágenes", critical_reason("WiaRpc"))

    def test_theme_print_camera_notification_services_are_protected(self) -> None:
        names = [
            "Themes",
            "Spooler",
            "HPPrintScanDoctorService",
            "camsvc",
            "StateRepository",
            "ShellHWDetection",
            "WpnService",
            "SENS",
            "EventSystem",
            "FrameServer",
            "FrameServerMonitor",
        ]
        for name in names:
            with self.subTest(name=name):
                self.assertTrue(critical_reason(name), name)

    @mock.patch("wsm.services.winapi.close_handle")
    @mock.patch("wsm.services.winapi.open_scm", return_value=123)
    @mock.patch("wsm.services.winapi.change_start_type")
    @mock.patch("wsm.services.winapi.query_config")
    def test_stisvc_cannot_be_disabled(
        self, query_config, change_start_type, _open_scm, _close_handle
    ) -> None:
        query_config.return_value = winapi.ServiceConfig(
            start_type=winapi.SERVICE_AUTO_START,
            binary_path=r"C:\Windows\System32\svchost.exe -k imgsvc",
            display_name="Adquisición de imágenes de Windows (WIA)",
            dependencies=[],
        )
        with self.assertRaises(PermissionError):
            self.manager.set_start_type("StiSvc", "Deshabilitado")
        change_start_type.assert_not_called()

    @mock.patch("wsm.services.winapi.close_handle")
    @mock.patch("wsm.services.winapi.open_scm", return_value=123)
    @mock.patch("wsm.services.winapi.stop_service", return_value="detenido")
    @mock.patch("wsm.services.winapi.query_config")
    def test_network_service_detected_by_display_name_is_blocked(
        self, query_config, stop_service, _open_scm, _close_handle
    ) -> None:
        self.manager._protected_reasons = {}
        query_config.return_value = winapi.ServiceConfig(
            start_type=winapi.SERVICE_AUTO_START,
            binary_path=r"C:\Program Files\VPN\vpn.exe",
            display_name="Cliente VPN",
            dependencies=[],
        )
        with self.assertRaises(PermissionError):
            self.manager.stop("ServicioDesconocido")
        stop_service.assert_not_called()

    @mock.patch("wsm.services.winapi.close_handle")
    @mock.patch("wsm.services.winapi.open_scm", return_value=123)
    @mock.patch("wsm.services.winapi.stop_service", return_value="detenido")
    @mock.patch("wsm.services.winapi.query_config")
    def test_delivery_optimization_is_not_blocked_by_network_service_account(
        self, query_config, stop_service, _open_scm, _close_handle
    ) -> None:
        self.manager._protected_reasons = {}
        query_config.return_value = winapi.ServiceConfig(
            start_type=winapi.SERVICE_AUTO_START,
            binary_path=r"C:\Windows\System32\svchost.exe -k NetworkService",
            display_name="Optimización de entrega",
            dependencies=[],
        )
        result = self.manager.stop("DoSvc")
        self.assertEqual(result, "detenido")
        stop_service.assert_called_once()


class StartupDisableTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.state = base / "startup_overrides.json"
        self.backup_dir = base / "startup_backup"
        self.manager = StartupManager(
            state_path=self.state, backup_dir=self.backup_dir
        )
        self.source = base / "App.lnk"
        self.source.write_text("contenido de prueba", encoding="utf-8")
        self.item = StartupItem(
            id="folder:test",
            kind="folder",
            name="App.lnk",
            command=str(self.source),
            location=str(base),
            enabled=True,
            path=str(self.source),
            scope="user",
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_protected_startup_is_blocked(self) -> None:
        item = StartupItem(
            id="registry:test",
            kind="registry",
            name="VPN Client",
            command="vpn.exe",
            location="Run",
            enabled=True,
            hive="HKCU",
            key=r"Software\Microsoft\Windows\CurrentVersion\Run",
            view=0,
            value_type=1,
            value_data="vpn.exe",
        )
        with self.assertRaises(StartupError):
            self.manager.disable(item)
        self.assertFalse(self.state.exists())

    def test_folder_disable_is_transactional_and_reversible(self) -> None:
        result = self.manager.disable(self.item)
        self.assertEqual(result, "deshabilitado")
        self.assertFalse(self.source.exists())

        data = json.loads(self.state.read_text(encoding="utf-8"))
        saved = data["items"][self.item.id]
        self.assertTrue(Path(saved["disabled_path"]).exists())

        self.manager.enable(self.item)
        self.assertTrue(self.source.exists())
        data = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertNotIn(self.item.id, data["items"])

    def test_failed_save_does_not_move_file(self) -> None:
        with mock.patch.object(
            self.manager, "_save_overrides", side_effect=OSError("disco lleno")
        ):
            with self.assertRaises(OSError):
                self.manager.disable(self.item)
        self.assertTrue(self.source.exists())
        self.assertFalse(self.state.exists())


class FakeServiceManager:
    def __init__(self, service: ServiceInfo) -> None:
        self.service = service
        self.calls: list[tuple] = []

    def list_services(self) -> list[ServiceInfo]:
        return [self.service]

    def set_start_type(self, *args) -> None:
        self.calls.append(("set_start_type", args))

    def start(self, *args) -> str:
        self.calls.append(("start", args))
        return "ok"

    def stop(self, *args) -> str:
        self.calls.append(("stop", args))
        return "ok"


class FakeStartupManager:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def restore_from_backup(self, items) -> list[str]:
        self.calls.append(("restore", items))
        return []


class DependencyRetryServiceManager(FakeServiceManager):
    def __init__(self, service: ServiceInfo) -> None:
        super().__init__(service)
        self.start_attempts = 0

    def start(self, *args) -> str:
        self.start_attempts += 1
        self.calls.append(("start", args))
        if self.start_attempts == 1:
            raise winapi.WinApiError(
                "dependencia", winapi.ERROR_SERVICE_DEPENDENCY_FAIL
            )
        return "iniciado"


class AccessDeniedStartServiceManager(FakeServiceManager):
    def start(self, *args) -> str:
        self.calls.append(("start", args))
        raise winapi.WinApiError(
            "acceso denegado", winapi.ERROR_ACCESS_DENIED
        )


class BackupRestoreTests(unittest.TestCase):
    def _restore(self, raw_service: dict) -> tuple[list[str], FakeServiceManager]:
        service = ServiceInfo(
            name="TestSvc",
            display_name="Test",
            state="En ejecución",
            state_code=4,
            start_type="Automático",
            start_type_code=2,
        )
        fake = FakeServiceManager(service)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "backup.json"
            path.write_text(
                json.dumps({"services": [raw_service], "startup": []}),
                encoding="utf-8",
            )
            logs = BackupManager(path).restore(fake, FakeStartupManager())
        return logs, fake

    def test_invalid_start_and_state_do_not_touch_service(self) -> None:
        logs, fake = self._restore(
            {"name": "TestSvc", "start_type_code": "malo", "state_code": "malo"}
        )
        self.assertEqual(fake.calls, [])
        self.assertTrue(any("tipo de inicio inválido" in line for line in logs))

    def test_invalid_state_only_restores_nothing(self) -> None:
        logs, fake = self._restore(
            {"name": "TestSvc", "start_type_code": 2, "state_code": "malo"}
        )
        self.assertEqual(fake.calls, [])
        self.assertTrue(any("estado inválido" in line for line in logs))

    def test_per_user_services_are_skipped_quietly(self) -> None:
        service = ServiceInfo(
            name="TestSvc",
            display_name="Test",
            state="En ejecución",
            state_code=4,
            start_type="Automático",
            start_type_code=2,
        )
        fake = FakeServiceManager(service)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "backup.json"
            path.write_text(
                json.dumps(
                    {
                        "services": [
                            {
                                "name": "AarSvc_be2b5",
                                "start_type_code": 2,
                                "state_code": 4,
                            }
                        ],
                        "startup": [],
                    }
                ),
                encoding="utf-8",
            )
            logs = BackupManager(path).restore(fake, FakeStartupManager())
        self.assertEqual(fake.calls, [])
        self.assertTrue(any("servicios por usuario" in line for line in logs))
        self.assertFalse(any("AarSvc_be2b5" in line for line in logs))

    def test_start_is_retried_after_dependency_failure(self) -> None:
        service = ServiceInfo(
            name="TestSvc",
            display_name="Test",
            state="Detenido",
            state_code=1,
            start_type="Automático",
            start_type_code=2,
        )
        fake = DependencyRetryServiceManager(service)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "backup.json"
            path.write_text(
                json.dumps(
                    {
                        "services": [
                            {
                                "name": "TestSvc",
                                "start_type_code": 2,
                                "state_code": 4,
                            }
                        ],
                        "startup": [],
                    }
                ),
                encoding="utf-8",
            )
            logs = BackupManager(path).restore(fake, FakeStartupManager())
        self.assertEqual(fake.start_attempts, 2)
        self.assertTrue(any("reintento" in line for line in logs))

    def test_access_denied_start_is_a_warning(self) -> None:
        service = ServiceInfo(
            name="TestSvc",
            display_name="Test",
            state="Detenido",
            state_code=1,
            start_type="Automático",
            start_type_code=2,
        )
        fake = AccessDeniedStartServiceManager(service)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "backup.json"
            path.write_text(
                json.dumps(
                    {
                        "services": [
                            {
                                "name": "TestSvc",
                                "start_type_code": 2,
                                "state_code": 4,
                            }
                        ],
                        "startup": [],
                    }
                ),
                encoding="utf-8",
            )
            logs = BackupManager(path).restore(fake, FakeStartupManager())
        self.assertTrue(any("no permite inicio manual" in line for line in logs))
        self.assertFalse(any(line.startswith("ERROR arrancando") for line in logs))


class HealthRecoveryTests(unittest.TestCase):
    def _service(self) -> ServiceInfo:
        return ServiceInfo(
            name="TestSvc",
            display_name="Test",
            state="En ejecución",
            state_code=4,
            start_type="Automático",
            start_type_code=2,
            critical=True,
            critical_reason="prueba",
        )

    def _stopped_service(self, start_code: int, name: str = "TestSvc") -> ServiceInfo:
        return ServiceInfo(
            name=name,
            display_name="Test",
            state="Detenido",
            state_code=1,
            start_type="Manual" if start_code == 3 else "Automático",
            start_type_code=start_code,
            critical=True,
            critical_reason="prueba",
        )

    def test_health_ignores_invalid_backup_codes(self) -> None:
        issues = check_protected(
            [self._service()],
            {"services": [{"name": "TestSvc", "state_code": "malo", "start_type_code": "malo"}]},
        )
        self.assertEqual(issues, [])

    def test_recovery_ignores_invalid_backup_codes(self) -> None:
        fake = FakeServiceManager(self._service())
        logs = reactivate_protected_services(
            fake,
            {"services": [{"name": "TestSvc", "state_code": "malo", "start_type_code": "malo"}]},
        )
        self.assertEqual(fake.calls, [])
        self.assertTrue(logs)

    def test_manual_service_running_in_backup_is_not_flagged(self) -> None:
        issues = check_protected(
            [self._stopped_service(3)],
            {"services": [{"name": "TestSvc", "state_code": 4, "start_type_code": 3}]},
        )
        self.assertEqual(issues, [])

    def test_automatic_service_running_in_backup_is_flagged(self) -> None:
        issues = check_protected(
            [self._stopped_service(2)],
            {"services": [{"name": "TestSvc", "state_code": 4, "start_type_code": 2}]},
        )
        self.assertEqual(len(issues), 1)

    def test_recovery_does_not_start_manual_service(self) -> None:
        fake = FakeServiceManager(self._stopped_service(3))
        logs = reactivate_protected_services(
            fake,
            {"services": [{"name": "TestSvc", "state_code": 4, "start_type_code": 3}]},
        )
        self.assertEqual(fake.calls, [])
        self.assertTrue(logs)

    def test_recovery_starts_automatic_service(self) -> None:
        fake = FakeServiceManager(self._stopped_service(2))
        reactivate_protected_services(
            fake,
            {"services": [{"name": "TestSvc", "state_code": 4, "start_type_code": 2}]},
        )
        self.assertTrue(any(call[0] == "start" for call in fake.calls))

    def test_health_ignores_self_stopping_services(self) -> None:
        for name in ("sppsvc", "gpsvc"):
            with self.subTest(name=name):
                issues = check_protected(
                    [self._stopped_service(2, name)],
                    {"services": [{"name": name, "state_code": 4, "start_type_code": 2}]},
                )
                self.assertEqual(issues, [])

    def test_recovery_does_not_start_self_stopping_services(self) -> None:
        for name in ("sppsvc", "gpsvc"):
            with self.subTest(name=name):
                fake = FakeServiceManager(self._stopped_service(2, name))
                logs = reactivate_protected_services(
                    fake,
                    {"services": [{"name": name, "state_code": 4, "start_type_code": 2}]},
                )
                self.assertEqual(fake.calls, [])
                self.assertTrue(logs)


class FakeBulkServiceManager:
    def __init__(self) -> None:
        self.stop_calls: list[tuple] = []

    def set_start_type(self, *args) -> None:
        raise winapi.WinApiError("acceso denegado", winapi.ERROR_ACCESS_DENIED)

    def stop(self, *args) -> str:
        self.stop_calls.append(args)
        return "detenido"


class FakeBulkBackup:
    path = Path("backup.json")

    def exists(self) -> bool:
        return True

    def load(self) -> dict:
        return {"services": [], "startup": []}


class BulkRunTests(unittest.TestCase):
    @mock.patch("wsm.bulk.BackupManager")
    def test_stop_is_not_attempted_when_disable_fails(self, _backup_cls) -> None:
        service = ServiceInfo(
            name="AutoSvc",
            display_name="Auto",
            state="En ejecución",
            state_code=4,
            start_type="Automático",
            start_type_code=winapi.SERVICE_AUTO_START,
        )
        fake = FakeBulkServiceManager()
        disabler = BulkDisabler(fake, object(), FakeBulkBackup())
        plan = BulkPlan(services=[service], startup=[])
        logs = disabler.run(
            [service], [], plan=plan, stop_running=True
        )
        self.assertEqual(fake.stop_calls, [])
        self.assertTrue(any("no se detiene" in line for line in logs))
        self.assertTrue(any("no detenidos por fallo" in line for line in logs))


class BulkPlanTests(unittest.TestCase):
    def test_per_user_automatic_services_are_not_targeted(self) -> None:
        normal = ServiceInfo(
            name="AutoSvc",
            display_name="Auto",
            state="Detenido",
            state_code=1,
            start_type="Automático",
            start_type_code=winapi.SERVICE_AUTO_START,
        )
        per_user = ServiceInfo(
            name="AarSvc_be2b5",
            display_name="Aar",
            state="Detenido",
            state_code=1,
            start_type="Automático",
            start_type_code=winapi.SERVICE_AUTO_START,
        )
        plan = BulkDisabler(None, None, None).plan([normal, per_user], [])
        self.assertEqual([service.name for service in plan.services], ["AutoSvc"])

    def test_windows_protected_services_are_marked(self) -> None:
        for name in (
            "WinDefend",
            "wscsvc",
            "LSM",
            "CoreMessagingRegistrar",
            "GamingServices",
            "MBAMService",
            "sppsvc",
            "AppXSvc",
            "TextInputManagementService",
            "MDCoreSvc",
        ):
            self.assertTrue(critical_reason(name), name)


if __name__ == "__main__":
    unittest.main()
