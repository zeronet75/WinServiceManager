"""Protección de servicios y programas relacionados con red/Internet.

El usuario quiere que Internet y sus servicios asociados no se toquen nunca
desde las acciones masivas. Esta lista es deliberadamente amplia: además de los
servicios de red de Windows, detecta por nombre visible o ruta palabras como
VPN, proxy, Wi-Fi, DNS, DHCP, firewall, etc.
"""
from __future__ import annotations

# Nombres internos de servicio (case-insensitive).
NETWORK_SERVICES: dict[str, str] = {
    "dhcp": "Cliente DHCP; asigna direcciones IP.",
    "dnscache": "Cliente DNS; resuelve nombres de Internet.",
    "nsi": "Servicio de interfaz de red.",
    "netprofm": "Lista de redes y perfiles de conexión.",
    "nlasvc": "Conocimiento de ubicación de red.",
    "lanmanworkstation": "Cliente de red SMB.",
    "lanmanserver": "Servidor de archivos SMB.",
    "wcmsvc": "Administrador de conexiones de Windows.",
    "winhttpautoproxysvc": "Detección automática de proxy WinHTTP.",
    "iphlpsvc": "Servicio auxiliar de IP (IPv6/túneles).",
    "bfe": "Motor de filtrado base de la red.",
    "mpssvc": "Firewall de Windows Defender.",
    "wlansvc": "Servicio Wi-Fi.",
    "wwansvc": "Banda ancha móvil.",
    "ncasvc": "Asistente de conectividad de red.",
    "ncbservice": "Broker de conexiones de red.",
    "netman": "Conexiones de red.",
    "netsetupsvc": "Configuración de red.",
    "policyagent": "Directivas IPsec.",
    "ikeext": "Modo de clave de Internet (IPsec).",
    "remoteaccess": "Acceso remoto.",
    "sstpsvc": "Túneles SSTP.",
    "termservice": "Escritorio remoto.",
    "umrdpservice": "Servicios de usuario de escritorio remoto.",
    "sessionenv": "Entorno de sesión remota.",
    "webclient": "Cliente WebDAV.",
    "winrm": "Administración remota WinRM.",
    "sharedaccess": "Uso compartido de conexión a Internet.",
    "netbt": "NetBIOS sobre TCP/IP.",
    "mrxsmb": "Cliente SMB.",
    "mrxsmb20": "Cliente SMB 2.0.",
    "bowser": "Examinador de red.",
    "rmsvc": "Administración de radio (Wi-Fi/Bluetooth).",
    "dot3svc": "Configuración automática de redes cableadas.",
    "ncdautosetup": "Configuración automática de dispositivos conectados a la red.",
    "icssvc": "Zona con cobertura inalámbrica móvil / uso compartido.",
    "wfdsconmgrsvc": "Wi-Fi Direct.",
    "wmpnetworksvc": "Uso compartido de red del Reproductor de Windows Media.",
    "nettcpportsharing": "Uso compartido de puertos Net.TCP.",
}

# Palabras que se buscan en nombre visible, comando o ruta. No se incluyen
# términos demasiado genéricos como "lan" o "ip" para evitar falsos positivos.
NETWORK_KEYWORDS: tuple[str, ...] = (
    "vpn",
    "proxy",
    "internet",
    "network",
    "networking",
    "wifi",
    "wireless",
    "broadband",
    "ethernet",
    "firewall",
    "dns",
    "dhcp",
    "tcp",
    "http",
    "ssl",
    "tls",
    "netbios",
    "smb",
    "rdp",
    "remote access",
    "wlan",
    "wwan",
    "ipsec",
    "sstp",
    "webdav",
    "winrm",
    "lanman",
    "netlogon",
)


def network_reason(name: str, *texts: str) -> str:
    """Devuelve un motivo si el servicio/programa parece de red o Internet."""
    key = name.strip().lower()
    if key in NETWORK_SERVICES:
        return NETWORK_SERVICES[key]

    haystack = " ".join([name, *texts]).lower()
    for keyword in NETWORK_KEYWORDS:
        if keyword in haystack:
            return f"Relacionado con red/Internet (coincide con «{keyword}»)."
    return ""
