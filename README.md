# WinServiceManager

Aplicación de escritorio independiente para Windows que permite **ver, iniciar,
detener y cambiar el tipo de inicio de servicios**, y **activar/desactivar
programas de inicio** (`HKCU\...\Run`, `HKLM\...\Run` y carpetas Startup).

No importa ni modifica nada de otros proyectos: todo vive dentro de esta
carpeta.

## Características

- **Servicios en tiempo real:** lista con buscador, estado, tipo de inicio y ruta
  del ejecutable. Refresco automático cada 2,5 s. Botones para iniciar, detener
  y cambiar entre Automático / Manual / Deshabilitado.
- **Inicio de Windows:** lectura de las dos vistas de registro (64 y 32 bits) y
  de las carpetas Startup del usuario y de todos los usuarios. Activar y
  desactivar al instante.
- **Protección crítica:** una lista conservadora de servicios esenciales (RPC,
  DCOM, Plug and Play, audio, red, firewall, etc.) se muestra marcada como
  **CRÍTICO** y no se puede detener ni deshabilitar desde la interfaz. También
  se protegen las **dependencias** de esos servicios para no romperlos al
  deshabilitar algo de lo que dependen. Incluye acceso remoto/VPN/telefonía
  (`RasMan`, `Netman`, `SstpSvc`, `TapiSrv`) y cualquier `CaptureService_*`
  (captura de pantalla de `Windows.Graphics.Capture`, cuyo sufijo cambia por
  usuario/sesión).
- **Red/Internet intocable:** además de la lista crítica, se protegen los
  servicios y programas de inicio relacionados con red, Wi-Fi, VPN, proxy, DNS,
  DHCP, firewall, SMB, RDP, etc. Se detectan por nombre de servicio, nombre
  visible, ruta o comando. Aparecen como **Protegido** y las acciones
  masivas no los tocan.
- **Pantalla/GPU intocable:** se protegen NVIDIA Display Container, NVIDIA
  LocalSystem Container, DispBrokerDesktopSvc, DisplayEnhancementService,
  GraphicsPerfSvc, DWM/UxSms y servicios de AMD/Intel de pantalla. Así no se
  rompe Configuración > Pantalla ni cambia el monitor principal tras reiniciar.
- **Menú Acciones → “Deshabilitar servicios básicos (no esenciales) y programas
  de inicio”:** con un clic deshabilita todos los servicios no críticos con
  inicio **Automático** y todos los programas de inicio activos. No detiene los
  servicios que ya están en ejecución: solo cambia su tipo de inicio. Antes
  garantiza que exista `backupservices.json`; se puede revertir con “Recargar
  servicios predeterminados”.
- **Menú Acciones → “Deshabilitar servicios básicos y DETENER los que estén en
  ejecución”:** variante agresiva y separada. Hace lo mismo, pero además intenta
  parar los servicios que están corriendo. Puede cortar la red, el audio, la
  impresión o servicios de terceros de inmediato. También se puede revertir con
  “Recargar servicios predeterminados”.
- **Copia de seguridad automática:** en el primer arranque se crea
  `backupservices.json` con estado, tipo de inicio, ruta, nombre visible y
  programas de inicio. Si ya existe, no se sobrescribe sin confirmación.
- **Recargar servicios predeterminados:** compara el estado actual con el
  respaldo y restaura el tipo de inicio y el estado de ejecución de cada
  servicio, además de los programas de inicio. Los servicios críticos nunca se
  detienen ni se deshabilitan desde la restauración.
- **Registro:** pestaña con el detalle de cada operación y sus errores. Se puede
  seleccionar con el ratón, copiar la selección o todo el registro al
  portapapeles y limpiarlo.
- **Comprobación previa al reinicio:** al abrir la app y desde
  **Acciones → Comprobar servicios protegidos antes de reiniciar**, compara los
  servicios críticos/red/pantalla con `backupservices.json` y avisa si alguno
  que estaba activo ahora está parado o deshabilitado.
- **Reactivar solo protegidos:** botón en la cabecera y en
  **Acciones → Reactivar solo servicios protegidos**. Arranca o reactiva
  únicamente servicios críticos, de red/Internet o de pantalla/GPU. No detiene
  nada ni modifica servicios no esenciales o programas de inicio.
- **Menú Acerca de:** características, guía rápida, consejos de seguridad y
  detalles de versión, todo dentro de la propia aplicación.

## Requisitos

- Windows 10 u 11 de 64 bits.
- **Python 3.10 o superior** (probado con 3.12 y 3.14).
- `tkinter` (viene incluido con el instalador oficial de Python).
- Permisos de **Administrador**: la app solicita UAC al arrancar.

**No hay dependencias externas**: no usa `pywin32`, `psutil`, `customtkinter`
ni `PySide6`. La API de servicios se llama con `ctypes` y el registro con
`winreg`.

## Ejecutar

Desde esta carpeta:

```powershell
.\run.ps1
```

o directamente:

```powershell
python app.py
```

Al arrancar aparece el diálogo de UAC. Si se cancela, la aplicación se cierra.

Para una comprobación de solo lectura, sin UAC ni interfaz:

```powershell
python app.py --self-test
```

Para crear el respaldo sin abrir la interfaz:

```powershell
python app.py --backup-only
```

Si ya existe `backupservices.json`, no se sobrescribe; usa `--force` para reemplazarlo.

## Pruebas

Las pruebas de seguridad no necesitan administrador, no tocan servicios reales
ni el registro y usan solo la biblioteca estándar:

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

## Compilar un EXE

```powershell
.\build.ps1
```

El script instala/actualiza PyInstaller y genera:

```text
dist\WinServiceManager.exe
```

El ejecutable se compila con `--windowed` y `--uac-admin`, así que solicita
elevación al abrirse. El respaldo se crea **junto al EXE** (si se ejecuta desde
`dist`, queda en `dist`). Si quieres el JSON en la raíz del proyecto, copia el
EXE a `WinServiceManager\` o usa la versión Python.

## Estructura

```text
WinServiceManager/
├── app.py                  # entrada, UAC, --self-test, --backup-only
├── wsm/
│   ├── about.py            # textos del menú Acerca de
│   ├── backup.py           # backupservices.json y restauración
│   ├── bulk.py             # deshabilitación masiva reversible
│   ├── critical.py         # lista blanca de servicios críticos
│   ├── display.py          # protección de pantalla/GPU
│   ├── elevation.py        # solicitud de UAC
│   ├── health.py           # comprobación previa al reinicio
│   ├── models.py           # ServiceInfo / StartupItem
│   ├── network.py          # protección de red/Internet
│   ├── paths.py            # rutas autocontenidas
│   ├── recovery.py         # reactivar solo servicios protegidos
│   ├── services.py         # enumeración y acciones de servicios
│   ├── startup.py          # registro Run y carpetas Startup
│   ├── ui.py               # interfaz tkinter/ttk
│   └── winapi.py           # ctypes: OpenSCManager, EnumServicesStatusEx, etc.
├── backupservices.json     # se genera en el primer arranque
├── startup_overrides.json  # estado de inicios deshabilitados por la app
├── backup_state/           # copias de archivos de Startup
├── run.ps1
├── build.ps1
├── requirements.txt
└── README.md
```

## Formato del respaldo

`backupservices.json` guarda:

- `services`: `name`, `display_name`, `state`, `state_code`, `start_type`,
  `start_type_code`, `executable`, `pid`, `critical`, `critical_reason`.
  Se guardan **todos los servicios enumerados**, no solo los que están en
  ejecución, para poder restaurar también los que estaban detenidos.
- `startup`: `id`, `kind`, `name`, `command`, `location`, `enabled`, datos de
  registro (`hive`, `key`, `view`, `value_type`, `value_data`) o de carpeta
  (`path`, `scope`, `snapshot_path`).
- `created_at`, `computer`, `schema_version`.

Los archivos de las carpetas Startup se copian a
`backup_state/startup_snapshot/` para poder restaurarlos si el original
desaparece.

## Seguridad y limitaciones

- **No ejecutes esta app en un equipo de producción sin probarla antes.** Cambiar
  servicios puede afectar al arranque, a la red o al audio.
- La acción masiva **segura** no detiene los servicios en ejecución: solo cambia
  su tipo de inicio a Deshabilitado. La variante **agresiva** sí intenta
  detenerlos. Si quieres liberar recursos ahora, usa la agresiva o detenlos
  manualmente desde la pestaña Servicios.
- La acción masiva **nunca toca** los servicios ni programas de inicio
  relacionados con red/Internet o pantalla/GPU. Se excluyen por las listas de
  red y pantalla, y por las palabras clave de nombre, ruta o comando.
- La acción masiva incluye todos los programas de inicio activos, también
  herramientas de seguridad o acceso remoto. La confirmación avisa si detecta
  nombres como AnyDesk, TeamViewer, RustDesk, VNC o Defender.
- Los servicios críticos y los de red/Internet/pantalla están bloqueados para
  detener/deshabilitar, pero si están deshabilitados puedes reactivarlos a
  Automático o Manual desde la pestaña Servicios. El bloqueo se aplica también
  en `ServiceManager.stop()` y `ServiceManager.set_start_type()` (no solo en la
  interfaz), para que ninguna acción masiva o restauración pueda saltárselo.
- La lista de protecciones no es infinita: si un servicio no marcado tiene
  dependencias, detenerlo puede detener dependientes. La app avisa de ello en el
  diálogo de confirmación.
- Algunos servicios no aceptan `Stop` o requieren reinicio; la app muestra el
  error y no fuerza el proceso.
- Los accesos directos `.lnk` de la carpeta Startup se muestran por su ruta; no
  se resuelve el destino del acceso directo.
- No se usa la clave `StartupApproved` del Task Manager. Si un programa se
  deshabilitó desde Task Manager, puede seguir apareciendo en `Run`; la app
  trabaja sobre el valor de `Run` y las carpetas Startup.
- La restauración **no elimina** programas de inicio añadidos después de crear
  el respaldo; solo repara los que estaban en él.
- El respaldo es un JSON legible; no contiene secretos, pero sí rutas y nombres
  de usuario. Trátalo como información del equipo.
- `--no-elevate` existe solo para depuración: sin UAC muchas operaciones
  fallarán con acceso denegado.
- La app no crea puntos de restauración del sistema; el respaldo es propio.

## Verificación rápida

```powershell
python -m compileall -q .
python app.py --self-test
```

`--self-test` no modifica servicios ni programas de inicio.
