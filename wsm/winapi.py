"""Acceso de bajo nivel a la API de servicios de Windows mediante ctypes.

No usa pywin32 ni psutil: solo la biblioteca estándar. Así el proyecto es
autocontenido y no depende de entornos virtuales ajenos.

Referencias principales:
  * OpenSCManagerW / OpenServiceW / CloseServiceHandle
  * EnumServicesStatusExW (SC_ENUM_PROCESS_INFO)
  * QueryServiceConfigW / QueryServiceStatus
  * ChangeServiceConfigW / StartServiceW / ControlService
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from dataclasses import dataclass, field

advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

SC_HANDLE = wintypes.HANDLE

# Derechos de acceso.
SC_MANAGER_CONNECT = 0x0001
SC_MANAGER_ENUMERATE_SERVICE = 0x0004
SERVICE_QUERY_CONFIG = 0x0001
SERVICE_CHANGE_CONFIG = 0x0002
SERVICE_QUERY_STATUS = 0x0004
SERVICE_START = 0x0010
SERVICE_STOP = 0x0020

# Tipos de servicio y estados.
SERVICE_WIN32 = 0x00000030
SERVICE_STATE_ALL = 0x00000003
SC_ENUM_PROCESS_INFO = 0
SC_STATUS_PROCESS_INFO = 0

# Constantes de ChangeServiceConfig.
SERVICE_NO_CHANGE = 0xFFFFFFFF
SERVICE_CONTROL_STOP = 1

# Códigos de error Win32 que nos interesa distinguir.
ERROR_ACCESS_DENIED = 5
ERROR_INSUFFICIENT_BUFFER = 122
ERROR_MORE_DATA = 234
ERROR_SERVICE_ALREADY_RUNNING = 1056
ERROR_SERVICE_DISABLED = 1058
ERROR_SERVICE_DOES_NOT_EXIST = 1060
ERROR_SERVICE_CANNOT_ACCEPT_CTRL = 1061
ERROR_SERVICE_NOT_ACTIVE = 1062
ERROR_SERVICE_DEPENDENCY_FAIL = 1068
ERROR_SERVICE_MARKED_FOR_DELETE = 1072
ERROR_SERVICE_DEPENDENCY_DELETED = 1075

# Estados de servicio.
SERVICE_STOPPED = 1
SERVICE_START_PENDING = 2
SERVICE_STOP_PENDING = 3
SERVICE_RUNNING = 4
SERVICE_CONTINUE_PENDING = 5
SERVICE_PAUSE_PENDING = 6
SERVICE_PAUSED = 7

# Tipos de inicio.
SERVICE_BOOT_START = 0
SERVICE_SYSTEM_START = 1
SERVICE_AUTO_START = 2
SERVICE_DEMAND_START = 3
SERVICE_DISABLED = 4


class SERVICE_STATUS(ctypes.Structure):
    _fields_ = [
        ("dwServiceType", wintypes.DWORD),
        ("dwCurrentState", wintypes.DWORD),
        ("dwControlsAccepted", wintypes.DWORD),
        ("dwWin32ExitCode", wintypes.DWORD),
        ("dwServiceSpecificExitCode", wintypes.DWORD),
        ("dwCheckPoint", wintypes.DWORD),
        ("dwWaitHint", wintypes.DWORD),
    ]


class SERVICE_STATUS_PROCESS(ctypes.Structure):
    _fields_ = [
        ("dwServiceType", wintypes.DWORD),
        ("dwCurrentState", wintypes.DWORD),
        ("dwControlsAccepted", wintypes.DWORD),
        ("dwWin32ExitCode", wintypes.DWORD),
        ("dwServiceSpecificExitCode", wintypes.DWORD),
        ("dwCheckPoint", wintypes.DWORD),
        ("dwWaitHint", wintypes.DWORD),
        ("dwProcessId", wintypes.DWORD),
        ("dwServiceFlags", wintypes.DWORD),
    ]


class ENUM_SERVICE_STATUS_PROCESSW(ctypes.Structure):
    _fields_ = [
        ("lpServiceName", wintypes.LPWSTR),
        ("lpDisplayName", wintypes.LPWSTR),
        ("ServiceStatusProcess", SERVICE_STATUS_PROCESS),
    ]


class QUERY_SERVICE_CONFIGW(ctypes.Structure):
    # Los LPWSTR se guardan como punteros crudos (c_void_p) para no perder la
    # cadena MULTI_SZ de dependencias: c_wchar_p la truncaría en el primer NUL.
    _fields_ = [
        ("dwServiceType", wintypes.DWORD),
        ("dwStartType", wintypes.DWORD),
        ("dwErrorControl", wintypes.DWORD),
        ("lpBinaryPathName", ctypes.c_void_p),
        ("lpLoadOrderGroup", ctypes.c_void_p),
        ("lpdwTagId", ctypes.POINTER(wintypes.DWORD)),
        ("lpDependencies", ctypes.c_void_p),
        ("lpServiceStartName", ctypes.c_void_p),
        ("lpDisplayName", ctypes.c_void_p),
    ]


class WinApiError(OSError):
    """Error de una llamada Win32 con código y mensaje legibles."""

    def __init__(self, action: str, code: int | None = None) -> None:
        self.code = ctypes.get_last_error() if code is None else code
        self.action = action
        message = ctypes.FormatError(self.code).strip() if self.code else "error desconocido"
        super().__init__(f"{action}: {message} (código {self.code})")


@dataclass
class RawServiceStatus:
    name: str
    display_name: str
    state: int
    pid: int


@dataclass
class ServiceConfig:
    start_type: int
    binary_path: str
    display_name: str
    dependencies: list[str] = field(default_factory=list)


# --- Prototipos -----------------------------------------------------------

advapi32.OpenSCManagerW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
advapi32.OpenSCManagerW.restype = SC_HANDLE

advapi32.CloseServiceHandle.argtypes = [SC_HANDLE]
advapi32.CloseServiceHandle.restype = wintypes.BOOL

advapi32.OpenServiceW.argtypes = [SC_HANDLE, wintypes.LPCWSTR, wintypes.DWORD]
advapi32.OpenServiceW.restype = SC_HANDLE

advapi32.EnumServicesStatusExW.argtypes = [
    SC_HANDLE,
    ctypes.c_int,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD),
    wintypes.LPCWSTR,
]
advapi32.EnumServicesStatusExW.restype = wintypes.BOOL

advapi32.QueryServiceConfigW.argtypes = [
    SC_HANDLE,
    ctypes.POINTER(QUERY_SERVICE_CONFIGW),
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
]
advapi32.QueryServiceConfigW.restype = wintypes.BOOL

advapi32.QueryServiceStatus.argtypes = [SC_HANDLE, ctypes.POINTER(SERVICE_STATUS)]
advapi32.QueryServiceStatus.restype = wintypes.BOOL

advapi32.ChangeServiceConfigW.argtypes = [
    SC_HANDLE,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
]
advapi32.ChangeServiceConfigW.restype = wintypes.BOOL

advapi32.StartServiceW.argtypes = [SC_HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.LPCWSTR)]
advapi32.StartServiceW.restype = wintypes.BOOL

advapi32.ControlService.argtypes = [SC_HANDLE, wintypes.DWORD, ctypes.POINTER(SERVICE_STATUS)]
advapi32.ControlService.restype = wintypes.BOOL


def _raise(action: str, code: int | None = None) -> None:
    raise WinApiError(action, code)


def close_handle(handle: SC_HANDLE) -> None:
    """Cierra un handle de servicio/SCM si es válido."""
    if handle:
        advapi32.CloseServiceHandle(handle)


def open_scm() -> SC_HANDLE:
    """Abre el gestor de servicios con permisos de conexión y enumeración."""
    handle = advapi32.OpenSCManagerW(
        None, None, SC_MANAGER_CONNECT | SC_MANAGER_ENUMERATE_SERVICE
    )
    if not handle:
        _raise("OpenSCManagerW")
    return handle


def open_service(scm: SC_HANDLE, name: str, access: int) -> SC_HANDLE:
    handle = advapi32.OpenServiceW(scm, name, access)
    if not handle:
        _raise(f"OpenServiceW({name})")
    return handle


def enum_services(scm: SC_HANDLE):
    """Genera RawServiceStatus para todos los servicios Win32.

    El buffer se amplía si Windows devuelve ERROR_MORE_DATA. Las cadenas se
    copian antes de que el buffer quede fuera de alcance.
    """
    buffer_size = 256 * 1024
    while True:
        needed = wintypes.DWORD()
        returned = wintypes.DWORD()
        resume = wintypes.DWORD(0)
        buffer = ctypes.create_string_buffer(buffer_size)

        ok = advapi32.EnumServicesStatusExW(
            scm,
            SC_ENUM_PROCESS_INFO,
            SERVICE_WIN32,
            SERVICE_STATE_ALL,
            buffer,
            buffer_size,
            ctypes.byref(needed),
            ctypes.byref(returned),
            ctypes.byref(resume),
            None,
        )
        if not ok:
            code = ctypes.get_last_error()
            if code == ERROR_MORE_DATA:
                buffer_size = max(needed.value, buffer_size * 2)
                continue
            _raise("EnumServicesStatusExW", code)

        entries = ctypes.cast(buffer, ctypes.POINTER(ENUM_SERVICE_STATUS_PROCESSW))
        for index in range(returned.value):
            entry = entries[index]
            status = entry.ServiceStatusProcess
            name = ctypes.wstring_at(entry.lpServiceName) if entry.lpServiceName else ""
            display = ctypes.wstring_at(entry.lpDisplayName) if entry.lpDisplayName else name
            yield RawServiceStatus(
                name=name,
                display_name=display or name,
                state=status.dwCurrentState,
                pid=status.dwProcessId,
            )
        return


def _read_multisz(pointer) -> list[str]:
    """Lee una cadena MULTI_SZ (secuencia terminada por doble NUL)."""
    if not pointer:
        return []
    address = int(pointer)
    if not address:
        return []
    values: list[str] = []
    offset = 0
    while True:
        text = ctypes.wstring_at(address + offset)
        if not text:
            break
        values.append(text)
        offset += (len(text) + 1) * ctypes.sizeof(ctypes.c_wchar)
    return values


def query_config(scm: SC_HANDLE, name: str) -> ServiceConfig:
    """Lee tipo de inicio, ruta del ejecutable y nombre visible."""
    handle = open_service(scm, name, SERVICE_QUERY_CONFIG)
    try:
        buffer_size = 8 * 1024
        while True:
            buffer = ctypes.create_string_buffer(buffer_size)
            needed = wintypes.DWORD()
            config_ptr = ctypes.cast(buffer, ctypes.POINTER(QUERY_SERVICE_CONFIGW))
            ok = advapi32.QueryServiceConfigW(
                handle, config_ptr, buffer_size, ctypes.byref(needed)
            )
            if ok:
                break
            code = ctypes.get_last_error()
            if code == ERROR_INSUFFICIENT_BUFFER:
                buffer_size = max(needed.value, buffer_size * 2)
                continue
            _raise(f"QueryServiceConfigW({name})", code)

        config = config_ptr.contents
        binary_path = (
            ctypes.wstring_at(config.lpBinaryPathName) if config.lpBinaryPathName else ""
        )
        display_name = (
            ctypes.wstring_at(config.lpDisplayName) if config.lpDisplayName else ""
        )
        return ServiceConfig(
            start_type=int(config.dwStartType),
            binary_path=binary_path,
            display_name=display_name,
            dependencies=_read_multisz(config.lpDependencies),
        )
    finally:
        close_handle(handle)


def query_status_handle(handle: SC_HANDLE) -> int:
    status = SERVICE_STATUS()
    if not advapi32.QueryServiceStatus(handle, ctypes.byref(status)):
        _raise("QueryServiceStatus")
    return int(status.dwCurrentState)


def query_status(scm: SC_HANDLE, name: str) -> int:
    handle = open_service(scm, name, SERVICE_QUERY_STATUS)
    try:
        return query_status_handle(handle)
    finally:
        close_handle(handle)


def change_start_type(scm: SC_HANDLE, name: str, start_type: int) -> None:
    """Cambia solo el tipo de inicio; el resto de campos queda igual."""
    handle = open_service(scm, name, SERVICE_CHANGE_CONFIG)
    try:
        ok = advapi32.ChangeServiceConfigW(
            handle,
            SERVICE_NO_CHANGE,
            start_type,
            SERVICE_NO_CHANGE,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
        )
        if not ok:
            _raise(f"ChangeServiceConfigW({name})")
    finally:
        close_handle(handle)


def _wait_for_state(handle: SC_HANDLE, desired: int, timeout: float) -> int:
    deadline = time.monotonic() + timeout
    last_state = query_status_handle(handle)
    while time.monotonic() < deadline:
        last_state = query_status_handle(handle)
        if last_state == desired:
            return last_state
        if desired == SERVICE_RUNNING and last_state == SERVICE_STOPPED:
            return last_state
        if desired == SERVICE_STOPPED and last_state == SERVICE_STOPPED:
            return last_state
        time.sleep(0.25)
    return last_state


def start_service(scm: SC_HANDLE, name: str, timeout: float = 15.0) -> str:
    """Inicia un servicio y espera a que esté en ejecución (o agota timeout)."""
    handle = open_service(scm, name, SERVICE_START | SERVICE_QUERY_STATUS)
    try:
        ok = advapi32.StartServiceW(handle, 0, None)
        if not ok:
            code = ctypes.get_last_error()
            if code == ERROR_SERVICE_ALREADY_RUNNING:
                return "ya estaba en ejecución"
            if code == ERROR_SERVICE_DISABLED:
                raise WinApiError(
                    f"StartServiceW({name}) está deshabilitado; cambia el tipo de inicio primero",
                    code,
                )
            _raise(f"StartServiceW({name})", code)

        final_state = _wait_for_state(handle, SERVICE_RUNNING, timeout)
        if final_state == SERVICE_RUNNING:
            return "iniciado"
        return "inicio solicitado (aún pendiente)"
    finally:
        close_handle(handle)


def stop_service(scm: SC_HANDLE, name: str, timeout: float = 25.0) -> str:
    """Detiene un servicio y espera a que quede parado."""
    handle = open_service(scm, name, SERVICE_STOP | SERVICE_QUERY_STATUS)
    try:
        status = SERVICE_STATUS()
        ok = advapi32.ControlService(handle, SERVICE_CONTROL_STOP, ctypes.byref(status))
        if not ok:
            code = ctypes.get_last_error()
            if code == ERROR_SERVICE_NOT_ACTIVE:
                return "ya estaba detenido"
            if code == ERROR_SERVICE_CANNOT_ACCEPT_CTRL:
                # Puede estar en transición; se espera de todos modos.
                pass
            else:
                _raise(f"ControlService({name})", code)

        final_state = _wait_for_state(handle, SERVICE_STOPPED, timeout)
        if final_state == SERVICE_STOPPED:
            return "detenido"
        if final_state == SERVICE_STOP_PENDING:
            return "detención solicitada (aún pendiente)"
        return f"estado final {final_state}"
    finally:
        close_handle(handle)
