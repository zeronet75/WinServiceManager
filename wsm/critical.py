"""Servicios críticos que la interfaz nunca debe detener ni deshabilitar.

La lista es deliberadamente conservadora. No pretende ser exhaustiva: cubre los
servicios cuya parada puede provocar un pantallazo azul, perder el escritorio,
cortar la red o impedir que el propio administrador siga controlando el equipo.

Las claves son nombres internos de servicio (no nombres para mostrar) y se
comparan sin distinguir mayúsculas.
"""
from __future__ import annotations

CRITICAL_SERVICES: dict[str, str] = {
    # Núcleo de RPC / DCOM / PnP: casi todo depende de ellos.
    "rpcss": "RPC de Windows; muchos servicios y aplicaciones dependen de él.",
    "rpceptmapper": "Asignador de puntos finales RPC.",
    "dcomlaunch": "Iniciador de procesos DCOM.",
    "plugplay": "Plug and Play; sin él no se detectan dispositivos.",
    "power": "Administrador de energía del sistema.",
    "systemeventsbroker": "Broker de eventos del sistema.",
    "brokerinfrastructure": "Infraestructura de tareas en segundo plano.",
    # Sesión, políticas y registro.
    "eventlog": "Registro de eventos de Windows.",
    "schedule": "Programador de tareas.",
    "profsvc": "Servicio de perfiles de usuario.",
    "usermanager": "Administrador de usuarios.",
    "gpsvc": "Cliente de directivas de grupo.",
    "samss": "Administrador de cuentas de seguridad.",
    "lsasrv": "Autoridad de seguridad local.",
    "keyiso": "Aislamiento de claves CNG.",
    "netlogon": "Servicio Netlogon (dominios).",
    "winmgmt": "Instrumental de administración de Windows (WMI).",
    # Audio: detenerlo no suele dar BSOD, pero deja el equipo sin sonido.
    "audiosrv": "Servicio de audio de Windows.",
    "audioendpointbuilder": "Constructor de puntos finales de audio.",
    # Red básica: DHCP, DNS, perfiles y firewall.
    "dhcp": "Cliente DHCP; sin él se pierde la IP dinámica.",
    "dnscache": "Cliente DNS.",
    "nsi": "Interfaz de servicio de red.",
    "netprofm": "Servicio de lista de redes.",
    "nlasvc": "Conocimiento de ubicación de red.",
    "lanmanworkstation": "Estación de trabajo; acceso a recursos de red.",
    "wcmsvc": "Administrador de conexiones de Windows.",
    "winhttpautoproxysvc": "Detección automática de proxy WinHTTP.",
    "iphlpsvc": "Servicio auxiliar de IP.",
    "bfe": "Motor de filtrado base; base del firewall de Windows.",
    "mpssvc": "Firewall de Windows Defender.",
    # Acceso remoto, VPN y telefonía (avisos de la captura del 2026-11-16).
    "rasman": "Administrador de conexiones de acceso remoto (RAS/VPN).",
    "netman": "Conexiones de red; interfaz de configuración de red.",
    "sstpsvc": "Protocolo de túnel de sockets seguros (SSTP/VPN).",
    "tapisrv": "Telefonía (TAPI); depende de RAS.",
    # Criptografía y actualizaciones.
    "cryptsvc": "Servicios criptográficos.",
    "trustedinstaller": "Instalador de módulos de Windows.",
    # Captura de pantalla e imágenes: StiSvc es Automático de serie y su
    # deshabilitación deja sin funcionar Recortes, escáneres y cámaras WIA.
    "stisvc": "Adquisición de imágenes de Windows (WIA); necesario para Recortes y escáneres.",
    "wiarpc": "Eventos de adquisición de imágenes estáticas; depende de WIA.",
    # Temas, impresión, cámara y notificaciones (restaurados el 2026-11-28).
    "themes": "Temas visuales de Windows.",
    "spooler": "Cola de impresión; necesario para imprimir.",
    "hpprintscandoctorservice": "Diagnóstico de impresoras HP.",
    "camsvc": "Administrador de funcionalidad de acceso; permisos de cámara y micrófono.",
    "staterepository": "Almacén de estado de aplicaciones; dependencia de camsvc y apps UWP.",
    "shellhwdetection": "Detección de hardware shell; cámaras, impresoras y dispositivos.",
    "wpnservice": "Notificaciones de inserción de Windows.",
    "sens": "Notificación de eventos del sistema.",
    "eventsystem": "Sistema de eventos COM+; dependencia de SENS.",
    "frameserver": "Servidor de marcos de la cámara de Windows.",
    "frameservermonitor": "Monitor del servidor de marcos de la cámara.",
    # Servicios protegidos por Windows o por su propio producto: el SCM niega
    # cambios incluso a un administrador. Se excluyen de las acciones masivas.
    "lsm": "Administrador de sesiones local; protegido por Windows.",
    "wscsvc": "Centro de seguridad de Windows; protegido por Windows.",
    "coremessagingregistrar": "Registro de mensajería del sistema; protegido por Windows.",
    "sppsvc": "Protección de software de Windows; protegido por Windows.",
    "windefend": "Microsoft Defender; protegido por Windows.",
    "textinputmanagementservice": "Entrada de texto de Windows; protegido por Windows.",
    "appxsvc": "Implementación de AppX; protegido por Windows.",
    "mdcoresvc": "Microsoft Defender Core; protegido por Windows.",
    "gamingservices": "Servicios de Xbox; el sistema deniega cambios.",
    "gamingservicesnet": "Servicios de Xbox; el sistema deniega cambios.",
    "mbamservice": "Malwarebytes; protegido por el propio producto.",
}

# Servicios por usuario cuyo nombre lleva un sufijo variable (por ejemplo
# CaptureService_f0967). Se comparan por prefijo, en minúsculas.
CRITICAL_PREFIXES: dict[str, str] = {
    "captureservice_": "Captura de pantalla (Windows.Graphics.Capture).",
}


def _critical_reason(service_name: str) -> str:
    key = service_name.strip().lower()
    if key in CRITICAL_SERVICES:
        return CRITICAL_SERVICES[key]
    for prefix, reason in CRITICAL_PREFIXES.items():
        if key.startswith(prefix):
            return reason
    return ""


def is_critical(service_name: str) -> bool:
    """Devuelve True si el nombre interno está en la lista protegida."""
    return bool(_critical_reason(service_name))


def critical_reason(service_name: str) -> str:
    """Motivo legible de la protección, o cadena vacía si no es crítico."""
    return _critical_reason(service_name)
