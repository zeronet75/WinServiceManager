"""Modelos de datos compartidos por los módulos de WinServiceManager."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any


@dataclass
class ServiceInfo:
    """Estado resumido de un servicio de Windows."""

    name: str
    display_name: str
    state: str
    state_code: int
    start_type: str
    start_type_code: int
    executable: str = ""
    pid: int = 0
    critical: bool = False
    critical_reason: str = ""
    network_protected: bool = False
    display_protected: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StartupItem:
    """Elemento de inicio de Windows (registro o carpeta Startup).

    ``kind`` es ``"registry"`` o ``"folder"``.
    Para registro se usan ``hive``, ``key``, ``view``, ``value_type`` y
    ``value_data``. Para carpeta se usan ``path``, ``scope`` y, si está
    deshabilitado, ``disabled_path``.
    """

    id: str
    kind: str
    name: str
    command: str
    location: str
    enabled: bool = True
    hive: str = ""
    key: str = ""
    view: int = 0
    value_type: int = 1
    value_data: Any = ""
    path: str = ""
    scope: str = ""
    disabled_path: str = ""
    snapshot_path: str = ""
    protected: bool = False
    protected_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StartupItem":
        allowed = {field.name for field in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in allowed})
