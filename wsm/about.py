"""Textos del menú Acerca de: características, guía rápida y consejos."""
from __future__ import annotations

from . import __version__

FEATURES_TEXT = """CARACTERÍSTICAS PRINCIPALES

SERVICIOS DE WINDOWS
• Lista completa de servicios con nombre, nombre visible, estado, tipo de
  inicio y ruta del ejecutable.
• Buscador y filtro por estado.
• Iniciar, detener y cambiar entre Automático, Manual y Deshabilitado.
• Refresco automático del estado cada 2,5 segundos.
• Los servicios críticos y los de red/Internet están marcados y bloqueados.

INICIO DE WINDOWS
• Lectura de HKCU\\...\\Run y HKLM\\...\\Run en vistas de 64 y 32 bits.
• Lectura de las carpetas Startup del usuario y de todos los usuarios.
• Activar y desactivar programas de inicio al instante.
• Los programas de red/Internet o pantalla/GPU aparecen como Protegido y no
  se pueden desactivar desde la interfaz.

PROTECCIÓN
• Lista blanca de servicios críticos: RPC, DCOM, Plug and Play, audio, red,
  firewall, etc.
• Protección adicional de todo lo relacionado con Internet: DHCP, DNS, NSI,
  NLA, Wi-Fi, VPN, proxy, firewall, IPsec, SMB, RDP, WinRM, etc.
• Protección de pantalla/GPU: NVIDIA Display Container, NVIDIA LocalSystem
  Container, DispBrokerDesktopSvc, DisplayEnhancementService, GraphicsPerfSvc,
  DWM (UxSms), servicios de AMD/Intel y palabras clave de pantalla/gráficos.
• Protección de las dependencias de los servicios críticos.
• Estos servicios no se pueden detener ni deshabilitar, ni desde las acciones
  masivas ni desde los botones individuales.

COPIA DE SEGURIDAD
• La primera vez crea automáticamente backupservices.json.
• Guarda el estado, tipo de inicio y ruta de todos los servicios, y los
  programas de inicio activos.
• Copia los archivos de las carpetas Startup a backup_state/startup_snapshot/.
• Puede sobrescribirse manualmente con confirmación.
• Antes de una acción masiva guarda además un snapshot pre_bulk_*.json.

RESTAURACIÓN
• Botón "Recargar servicios predeterminados".
• Compara el estado actual con backupservices.json.
• Restaura el tipo de inicio y el estado de ejecución de cada servicio.
• Restaura los programas de inicio originales.
• Nunca detiene ni deshabilita servicios críticos o de red/Internet.

ACCIONES MASIVAS
• "Deshabilitar servicios básicos (no esenciales) y programas de inicio":
  cambia el tipo de inicio a Deshabilitado, sin detener lo que ya corre.
• "Deshabilitar servicios básicos y DETENER los que estén en ejecución":
  variante agresiva que además intenta parar los servicios en ejecución.
• Solo afectan a servicios no críticos con inicio Automático y a programas de
  inicio activos. Los servicios y programas de red/Internet quedan fuera.
• Antes de cambiar nada crean o validan el respaldo y guardan un snapshot.

OTROS
• Pestaña Registro con el detalle de cada operación y sus errores. Se puede
  seleccionar con el ratón, copiar la selección o todo el registro al
  portapapeles y limpiarlo.
• Comprobación previa al reinicio: compara los servicios protegidos con
  backupservices.json y avisa si alguno que estaba activo ahora está parado o
  deshabilitado. Se ejecuta al abrir la app y desde el menú Acciones.
• Reactivación selectiva: el botón "Reactivar solo protegidos" arranca o
  reactiva únicamente servicios críticos, de red/Internet o de pantalla/GPU.
  No toca servicios no esenciales ni programas de inicio.
• Solicita elevación UAC al arrancar.
• Sin dependencias externas: tkinter, ctypes, winreg y biblioteca estándar.
"""

QUICK_GUIDE_TEXT = f"""GUÍA RÁPIDA

1. ARRANCAR
   Ejecuta run.ps1 o dist\\WinServiceManager.exe.
   Acepta el diálogo de UAC: sin permisos de administrador no se pueden
   modificar servicios.

2. PRIMERA EJECUCIÓN
   La app crea backupservices.json con el estado actual. No lo borres: es la
   referencia para "Recargar servicios predeterminados".

3. SERVICIOS
   • Usa el buscador para localizar un servicio.
   • Selecciona una fila para ver su estado y tipo de inicio.
   • Iniciar / Detener actúan sobre el servicio seleccionado.
   • Cambia el tipo de inicio y pulsa Aplicar.
   • Los servicios marcados CRÍTICO o de red/Internet/pantalla están bloqueados
     para detener/deshabilitar, pero si están deshabilitados puedes reactivarlos
     a Automático o Manual.

4. INICIO DE WINDOWS
   • Selecciona un programa de la lista.
   • Activar / Desactivar lo saca o lo devuelve al arranque.
   • Los elementos Protegido no se pueden desactivar.
   • Después de desactivar, el elemento sigue visible como Deshabilitado para
     poder reactivarlo.

5. ACCIONES MASIVAS
   • Menú Acciones → elige la variante segura o la agresiva.
   • Lee el recuento y las advertencias de la confirmación.
   • La variante segura no detiene servicios en ejecución.
   • La variante agresiva sí intenta detenerlos y puede cortar audio, impresión
     o servicios de terceros de inmediato.
   • Los servicios y programas de red/Internet nunca se tocan.

6. VOLVER ATRÁS
   Pulsa "Recargar servicios predeterminados".
   Revisa la pestaña Registro para ver qué se restauró y qué errores hubo.

7. ANTES DE REINICIAR
   Menú Acciones → "Comprobar servicios protegidos antes de reiniciar".
   Si avisa de servicios parados o deshabilitados, pulsa "Reactivar solo
   protegidos" o usa "Recargar servicios predeterminados". La reactivación
   selectiva no toca los servicios no esenciales ni los programas de inicio.

8. COMPROBAR SIN CAMBIAR NADA
   python app.py --self-test
   Enumera servicios, programas de inicio, protecciones, el objetivo de las
   acciones masivas y los problemas de servicios protegidos.

9. COMPILAR
   .\\build.ps1
   Genera dist\\WinServiceManager.exe con UAC.

Versión instalada: {__version__}
"""

TIPS_TEXT = """CONSEJOS Y SEGURIDAD

ANTES DE UNA ACCIÓN MASIVA
• Crea un punto de restauración de Windows o una copia de la VM.
• Comprueba que backupservices.json existe y es legible.
• Revisa el recuento de la confirmación: no es lo mismo 5 servicios que 50.
• Si usas acceso remoto (AnyDesk, TeamViewer, RDP), asegúrate de tener acceso
  local antes de deshabilitar programas de inicio.

SOBRE LOS SERVICIOS
• La variante segura solo cambia el tipo de inicio: los servicios que ya están
  ejecutándose siguen activos hasta que se detengan o reinicies.
• La variante agresiva intenta detenerlos; algunos tardan, fallan o requieren
  reinicio. Revisa el Registro.
• No fuerces la parada de un servicio crítico. La app lo bloquea, pero otros
  servicios no marcados pueden tener dependencias.
• Algunos cambios de tipo de inicio no surten efecto hasta reiniciar.

SOBRE INTERNET Y LA RED
• Los servicios de red/Internet están protegidos por nombre y por palabras
  clave: DHCP, DNS, Wi-Fi, VPN, proxy, firewall, IPsec, SMB, RDP, etc.
• La detección es deliberadamente amplia. Si un servicio de red no aparece
  protegido, no lo deshabilites a ciegas: añádelo a wsm/network.py.
• La restauración puede devolver el estado original de estos servicios, pero
  nunca los detiene ni los deshabilita.

SOBRE PANTALLA Y GPU
• También están protegidos NVIDIA Display Container, NVIDIA LocalSystem
  Container, DispBrokerDesktopSvc, DisplayEnhancementService, GraphicsPerfSvc,
  DWM/UxSms y los servicios de AMD/Intel relacionados con pantalla.
• Esto evita que tras un reinicio falle Configuración > Pantalla o que el
  monitor principal cambie de número.
• Si un servicio de pantalla está deshabilitado, selecciónalo en la pestaña
  Servicios y reactívalo a Automático o Manual; la app permite esa recuperación,
  pero no volver a deshabilitarlo.
• Si usas otra GPU o un servicio de pantalla que no aparezca protegido,
  añádelo a wsm/display.py antes de usar las acciones masivas.

SOBRE EL RESPALDO
• backupservices.json es la línea base. "Crear copia nueva" la sustituye; si
  quieres conservar la anterior, cópiala antes.
• La restauración no elimina programas de inicio añadidos después del respaldo;
  solo repara los que estaban en él.
• El respaldo contiene rutas y nombres del equipo. No lo publiques sin revisar.
• No borres backup_state/: contiene copias de los archivos de Startup.

ANTES DE REINICIAR
• Usa Acciones → "Comprobar servicios protegidos antes de reiniciar".
• Si avisa de servicios protegidos parados o deshabilitados, pulsa el botón
  "Reactivar solo protegidos". Solo arranca/reactiva servicios protegidos; no
  toca los no esenciales ni los programas de inicio.
• También puedes reactivarlos uno a uno desde la pestaña Servicios o restaurar
  todo el respaldo.
• La comprobación también se ejecuta al abrir la aplicación.

SI ALGO FALLA
• Revisa la pestaña Registro.
• Comprueba que la app se abrió como administrador.
• Si la ventana se queda bloqueada, cierra y vuelve a abrir; el respaldo sigue
  disponible.
• Para diagnóstico sin cambios: python app.py --self-test.

LÍMITES CONOCIDOS
• Los accesos directos .lnk se muestran por su ruta; no se resuelve el destino.
• No se usa la clave StartupApproved del Administrador de tareas.
• Algunos servicios ignoran Stop o necesitan reinicio.
• La lista de protecciones es conservadora, no exhaustiva.
• Prueba primero en una VM o con un punto de restauración.
"""

ABOUT_TEXT = f"""ACERCA DE WINSERVICEMANAGER

Versión: {__version__}
Plataforma: Windows 10/11 de 64 bits
Interfaz: tkinter/ttk
Backend: ctypes (advapi32), winreg y biblioteca estándar de Python

El proyecto es independiente y autocontenido. No importa código de otros
proyectos.

ARCHIVOS IMPORTANTES
• app.py: entrada, UAC, --self-test y --backup-only.
• wsm/ui.py: interfaz gráfica y menús.
• wsm/services.py: servicios de Windows.
• wsm/startup.py: registro Run y carpetas Startup.
• wsm/backup.py: backupservices.json y restauración.
• wsm/bulk.py: acciones masivas reversibles.
• wsm/critical.py: lista blanca de servicios críticos.
• wsm/network.py: protección de red/Internet.
• wsm/display.py: protección de pantalla/GPU.
• wsm/winapi.py: llamadas Win32 con ctypes.
• backupservices.json: línea base del equipo.
• backup_state/: copias de archivos de Startup y snapshots pre_bulk_*.

REQUISITOS
• Python 3.10 o superior para ejecutar desde código.
• tkinter incluido con el instalador oficial de Python.
• Permisos de administrador para modificar servicios.
• El EXE se compila con PyInstaller (build.ps1).

El EXE no está firmado digitalmente; Windows puede mostrar SmartScreen como
"editor desconocido". Es normal en compilaciones locales.
"""
