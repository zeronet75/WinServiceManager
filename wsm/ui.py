"""Interfaz gráfica de WinServiceManager (tkinter/ttk, sin dependencias)."""
from __future__ import annotations

import os
import threading
from datetime import datetime
import tkinter as tk
from tkinter import messagebox, scrolledtext, ttk

from . import __version__
from .about import ABOUT_TEXT, FEATURES_TEXT, QUICK_GUIDE_TEXT, TIPS_TEXT
from .backup import BackupManager
from .bulk import BulkDisabler
from .elevation import is_admin
from .health import check_protected as check_protected_services, format_issue
from .paths import BACKUP_PATH, PROJECT_DIR
from .recovery import reactivate_protected_services
from .services import (
    STATE_CODES,
    ServiceManager,
    UI_START_OPTIONS,
)
from .startup import StartupItem, StartupManager


class App(tk.Tk):
    """Ventana principal."""

    def __init__(self) -> None:
        super().__init__()
        self.title("WinServiceManager — Servicios y arranque de Windows")
        self.geometry("1260x800")
        self.minsize(1050, 620)

        self.service_manager = ServiceManager()
        self.startup_manager = StartupManager()
        self.backup_manager = BackupManager()
        self._restore_running = False
        self._bulk_running = False
        self._reactivating = False
        self._about_window = None

        self._setup_style()
        self._build_menu()
        self._build_header()
        self._build_notebook()
        self._build_statusbar()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(120, self._initial_load)

    # --- Construcción de la ventana ------------------------------------

    def _setup_style(self) -> None:
        style = ttk.Style(self)
        for theme in ("vista", "winnative", "clam"):
            try:
                style.theme_use(theme)
                break
            except tk.TclError:
                continue
        style.configure("Title.TLabel", font=("Segoe UI", 16, "bold"))
        style.configure("Subtle.TLabel", foreground="#555555")
        style.configure("Critical.TLabel", foreground="#9b1c1c")
        style.configure("Treeview", rowheight=24)
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))

    def _build_menu(self) -> None:
        menubar = tk.Menu(self)
        self.actions_menu = tk.Menu(menubar, tearoff=0)
        self.bulk_menu_index = 0
        self.bulk_stop_menu_index = 1
        self.actions_menu.add_command(
            label="Deshabilitar servicios básicos (no esenciales) y programas de inicio",
            command=lambda: self.bulk_disable(stop_running=False),
        )
        self.actions_menu.add_command(
            label="Deshabilitar servicios básicos y DETENER los que estén en ejecución",
            command=lambda: self.bulk_disable(stop_running=True),
        )
        self.actions_menu.add_separator()
        self.actions_menu.add_command(
            label="Crear copia de seguridad",
            command=lambda: self.create_backup(manual=True),
        )
        self.actions_menu.add_command(
            label="Recargar servicios predeterminados",
            command=self.restore_backup,
        )
        self.actions_menu.add_command(
            label="Comprobar servicios protegidos antes de reiniciar",
            command=self.check_protected,
        )
        self.actions_menu.add_command(
            label="Reactivar solo servicios protegidos",
            command=self.reactivate_protected,
        )
        self.reactivate_menu_index = 6
        self.actions_menu.add_separator()
        self.actions_menu.add_command(label="Salir", command=self._on_close)
        menubar.add_cascade(label="Acciones", menu=self.actions_menu)

        about_menu = tk.Menu(menubar, tearoff=0)
        about_menu.add_command(
            label="Características", command=lambda: self.show_about("features")
        )
        about_menu.add_command(
            label="Guía rápida", command=lambda: self.show_about("guide")
        )
        about_menu.add_command(
            label="Consejos y seguridad", command=lambda: self.show_about("tips")
        )
        about_menu.add_separator()
        about_menu.add_command(
            label="Versión y detalles", command=lambda: self.show_about("about")
        )
        menubar.add_cascade(label="Acerca de", menu=about_menu)

        self.config(menu=menubar)

    def show_about(self, section: str = "features") -> None:
        """Abre (o reutiliza) la ventana Acerca de con la sección pedida."""
        if self._about_window is not None and self._about_window.winfo_exists():
            self._about_window.lift()
            self._about_window.focus_force()
            tabs = getattr(self._about_window, "_tabs", {})
            if section in tabs:
                self._about_window.notebook.select(tabs[section])
            return

        window = tk.Toplevel(self)
        self._about_window = window
        window.title("Acerca de WinServiceManager")
        window.geometry("900x650")
        window.minsize(720, 520)
        window.transient(self)

        header = ttk.Frame(window, padding=(16, 14, 16, 4))
        header.pack(fill="x")
        ttk.Label(header, text="WinServiceManager", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text=f"Versión {__version__} · Servicios y arranque de Windows",
            style="Subtle.TLabel",
        ).pack(anchor="w")

        notebook = ttk.Notebook(window)
        notebook.pack(fill="both", expand=True, padx=16, pady=8)
        window.notebook = notebook

        sections = (
            ("features", "Características", FEATURES_TEXT),
            ("guide", "Guía rápida", QUICK_GUIDE_TEXT),
            ("tips", "Consejos y seguridad", TIPS_TEXT),
            ("about", "Versión y detalles", ABOUT_TEXT),
        )
        tabs: dict[str, ttk.Frame] = {}
        for key, label, content in sections:
            frame = ttk.Frame(notebook)
            text = scrolledtext.ScrolledText(
                frame,
                wrap="word",
                padx=12,
                pady=12,
                font=("Segoe UI", 9),
                relief="flat",
            )
            text.insert("1.0", content.strip() + "\n")
            text.configure(state="disabled")
            text.pack(fill="both", expand=True)
            notebook.add(frame, text=label)
            tabs[key] = frame
        window._tabs = tabs
        notebook.select(tabs.get(section, tabs["features"]))

        footer = ttk.Frame(window, padding=(16, 4, 16, 14))
        footer.pack(fill="x")
        ttk.Button(
            footer, text="Cerrar", command=lambda: self._close_about(window)
        ).pack(side="right")

        window.protocol("WM_DELETE_WINDOW", lambda: self._close_about(window))
        window.lift()

    def _close_about(self, window: tk.Toplevel) -> None:
        try:
            window.destroy()
        finally:
            if self._about_window is window:
                self._about_window = None

    def _build_header(self) -> None:
        header = ttk.Frame(self, padding=(12, 10, 12, 4))
        header.pack(fill="x")

        left = ttk.Frame(header)
        left.pack(side="left", fill="x", expand=True)
        ttk.Label(left, text="WinServiceManager", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            left,
            text="Servicios de Windows y programas de inicio · los cambios se aplican al instante",
            style="Subtle.TLabel",
        ).pack(anchor="w")

        right = ttk.Frame(header)
        right.pack(side="right")

        admin_text = "● Administrador" if is_admin() else "● Sin privilegios de administrador"
        admin_color = "#1a7f37" if is_admin() else "#b42318"
        tk.Label(
            right,
            text=admin_text,
            fg=admin_color,
            font=("Segoe UI", 9, "bold"),
        ).pack(side="left", padx=(0, 14))

        self.backup_var = tk.StringVar(value="Copia: comprobando...")
        ttk.Label(right, textvariable=self.backup_var).pack(side="left", padx=(0, 14))

        ttk.Button(right, text="Actualizar", command=self.refresh_all).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(
            right,
            text="Crear copia de seguridad",
            command=lambda: self.create_backup(manual=True),
        ).pack(side="left", padx=(0, 10))

        self.reactivate_btn = ttk.Button(
            right,
            text="Reactivar solo protegidos",
            command=self.reactivate_protected,
        )
        self.reactivate_btn.pack(side="left", padx=(8, 0))

        self.restore_btn = tk.Button(
            right,
            text="⟳  Recargar servicios predeterminados",
            command=self.restore_backup,
            bg="#0b5cad",
            fg="white",
            activebackground="#084a8a",
            activeforeground="white",
            relief="flat",
            padx=12,
            pady=6,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
        )
        self.restore_btn.pack(side="left")

    def _build_notebook(self) -> None:
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True, padx=12, pady=6)

        self.services_tab = ServicesTab(self.notebook, self)
        self.startup_tab = StartupTab(self.notebook, self)
        self.backup_tab = BackupTab(self.notebook, self)
        self.log_tab = LogTab(self.notebook)

        self.notebook.add(self.services_tab, text="Servicios")
        self.notebook.add(self.startup_tab, text="Inicio de Windows")
        self.notebook.add(self.backup_tab, text="Copia de seguridad")
        self.notebook.add(self.log_tab, text="Registro")

    def _build_statusbar(self) -> None:
        self.status_var = tk.StringVar(value="Listo.")
        ttk.Label(
            self,
            textvariable=self.status_var,
            relief="sunken",
            anchor="w",
            padding=(8, 4),
        ).pack(fill="x", side="bottom")

    # --- Carga inicial y respaldo --------------------------------------

    def _initial_load(self) -> None:
        self.set_status("Cargando servicios y programas de inicio...")
        self.update_idletasks()
        try:
            if self.backup_manager.exists():
                try:
                    data = self.backup_manager.load()
                    self.log(
                        "Copia cargada: "
                        f"{data.get('created_at', '?')} · "
                        f"{len(data.get('services', []))} servicios · "
                        f"{len(data.get('startup', []))} inicios."
                    )
                except Exception as exc:  # noqa: BLE001
                    corrupt = BACKUP_PATH.with_name(
                        f"backupservices.corrupt-{int(datetime.now().timestamp())}.json"
                    )
                    try:
                        BACKUP_PATH.replace(corrupt)
                    except OSError:
                        pass
                    self.log(
                        f"AVISO: la copia no era válida ({exc}); se renombró a {corrupt.name}."
                    )
                    self._create_backup_silent()
            else:
                self._create_backup_silent()
        except Exception as exc:  # noqa: BLE001
            self.log(f"ERROR en la carga inicial: {exc}")
            messagebox.showerror(
                "WinServiceManager",
                f"No se pudo preparar la copia inicial:\n\n{exc}",
            )
        finally:
            self.services_tab.refresh(full=True)
            self.startup_tab.refresh()
            self.backup_tab.refresh()
            self._update_backup_label()
            self.services_tab.start_auto_refresh()
            self.set_status("Listo.")
            self.after(700, lambda: self.check_protected(show_ok=False))

    def _create_backup_silent(self) -> None:
        self.set_status("Creando copia de seguridad inicial...")
        self.update_idletasks()
        services = self.service_manager.list_services()
        startup = self.startup_manager.list_items()
        data = self.backup_manager.create(services, startup)
        self.log(
            f"Copia inicial creada: {len(services)} servicios y "
            f"{len(data.get('startup', []))} programas de inicio."
        )
        for warning in self.startup_manager.warnings:
            self.log(warning)
        self._update_backup_label()

    def create_backup(self, manual: bool = True) -> None:
        if self.action_busy():
            messagebox.showinfo(
                "Acción en curso",
                "Espera a que termine la operación actual antes de crear otra copia.",
            )
            return
        if manual and self.backup_manager.exists():
            if not messagebox.askyesno(
                "Sobrescribir copia",
                "Ya existe backupservices.json.\n\n"
                "¿Quieres sustituirlo por el estado actual del sistema?",
            ):
                return

        self.config(cursor="watch")
        self.update_idletasks()
        try:
            services = self.service_manager.list_services()
            startup = self.startup_manager.list_items()
            data = self.backup_manager.create(services, startup)
            self.log(
                f"Copia creada: {len(services)} servicios y "
                f"{len(data.get('startup', []))} programas de inicio."
            )
            for warning in self.startup_manager.warnings:
                self.log(warning)
            self._update_backup_label()
            self.backup_tab.refresh()
            if manual:
                messagebox.showinfo(
                    "Copia creada",
                    f"Guardada en:\n{BACKUP_PATH}\n\n"
                    f"Servicios: {len(services)}\n"
                    f"Programas de inicio: {len(data.get('startup', []))}",
                )
        except Exception as exc:  # noqa: BLE001
            self.log(f"ERROR creando la copia: {exc}")
            messagebox.showerror("Error", f"No se pudo crear la copia:\n\n{exc}")
        finally:
            self.config(cursor="")

    def restore_backup(self) -> None:
        if self.action_busy():
            messagebox.showinfo(
                "Acción en curso",
                "Espera a que termine la operación actual antes de restaurar.",
            )
            return
        if not self.backup_manager.exists():
            messagebox.showerror("Error", "No existe backupservices.json.")
            return
        if not messagebox.askyesno(
            "Recargar servicios predeterminados",
            "Se comparará el estado actual con backupservices.json y se restaurarán:\n"
            "  • el tipo de inicio de cada servicio,\n"
            "  • su estado en ejecución/detenido,\n"
            "  • los programas de inicio originales.\n\n"
            "Los servicios críticos nunca se detendrán ni deshabilitarán.\n\n"
            "¿Continuar?",
        ):
            return

        self._restore_running = True
        self.restore_btn.configure(state="disabled")
        self.set_status("Restaurando servicios y programas de inicio...")

        def worker() -> None:
            try:
                logs = self.backup_manager.restore(
                    self.service_manager, self.startup_manager
                )
                self.after(0, lambda: self._restore_done(logs, None))
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda e=exc: self._restore_done([], e))

        threading.Thread(target=worker, daemon=True).start()

    def _restore_done(self, logs: list[str], error: Exception | None) -> None:
        self._restore_running = False
        self.restore_btn.configure(state="normal")
        if error is not None:
            self.log(f"ERROR restaurando: {error}")
            messagebox.showerror("Error", f"No se pudo restaurar:\n\n{error}")
        else:
            for line in logs:
                self.log(line)
            messagebox.showinfo(
                "Restauración terminada",
                f"Se procesaron {len(logs)} operaciones/avisos.\n"
                "Revisa la pestaña Registro para ver el detalle.",
            )
        self.services_tab.refresh(full=True)
        self.startup_tab.refresh()
        self.backup_tab.refresh()
        self._update_backup_label()
        self.set_status("Listo.")
        self.after(700, lambda: self.check_protected(show_ok=False))

    def check_protected(self, show_ok: bool = True) -> None:
        """Comprueba servicios protegidos parados/deshabilitados antes de reiniciar."""
        services = list(self.services_tab.services.values())
        if not services:
            try:
                services = self.service_manager.list_services()
            except Exception as exc:  # noqa: BLE001
                self.log(f"ERROR comprobando servicios protegidos: {exc}")
                return

        backup_data = None
        if self.backup_manager.exists():
            try:
                backup_data = self.backup_manager.load()
            except Exception as exc:  # noqa: BLE001
                self.log(
                    f"AVISO: no se pudo leer el respaldo para la comprobación: {exc}"
                )

        issues = check_protected_services(services, backup_data)
        if issues:
            self.log(
                f"Comprobación de servicios protegidos: {len(issues)} problema(s)."
            )
            for issue in issues:
                self.log("  " + format_issue(issue))
            preview = "\n".join(
                "• " + format_issue(issue) for issue in issues[:8]
            )
            extra = (
                ""
                if len(issues) <= 8
                else f"\n… y {len(issues) - 8} más. Ver Registro."
            )
            messagebox.showwarning(
                "Servicios protegidos con problemas",
                f"Se han detectado {len(issues)} avisos:\n\n{preview}{extra}\n\n"
                "Puedes usar «Reactivar solo protegidos» o «Recargar servicios "
                "predeterminados». También puedes reactivarlos uno a uno desde la "
                "pestaña Servicios (Automático o Manual).",
            )
        else:
            self.log("Comprobación de servicios protegidos: OK.")
            if show_ok:
                messagebox.showinfo(
                    "Comprobación correcta",
                    "No hay servicios protegidos parados o deshabilitados "
                    "respecto al respaldo.",
                )

    def reactivate_protected(self) -> None:
        """Reactiva solo servicios protegidos; no toca los no esenciales."""
        if self.action_busy():
            return

        services = list(self.services_tab.services.values())
        if not services:
            try:
                services = self.service_manager.list_services()
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("Error", f"No se pudieron leer los servicios:\n\n{exc}")
                return

        backup_data = None
        if self.backup_manager.exists():
            try:
                backup_data = self.backup_manager.load()
            except Exception as exc:  # noqa: BLE001
                self.log(f"AVISO: no se pudo leer el respaldo: {exc}")

        issues = check_protected_services(services, backup_data)
        if not issues:
            messagebox.showinfo(
                "Sin cambios",
                "No hay servicios protegidos parados o deshabilitados que reactivar.",
            )
            return

        preview = "\n".join(
            "• " + format_issue(issue) for issue in issues[:6]
        )
        extra = (
            ""
            if len(issues) <= 6
            else f"\n… y {len(issues) - 6} más. Ver Registro tras la operación."
        )
        if not messagebox.askyesno(
            "Reactivar solo servicios protegidos",
            f"Se reactivarán {len(issues)} servicios protegidos:\n\n"
            f"{preview}{extra}\n\n"
            "Solo se tocan servicios críticos, de red/Internet o de pantalla/GPU. "
            "No se detendrá ningún servicio ni se modificarán los programas de "
            "inicio ni los servicios no esenciales.\n\n¿Continuar?",
        ):
            return

        self._reactivating = True
        self.reactivate_btn.state(["disabled"])
        self.actions_menu.entryconfigure(self.reactivate_menu_index, state="disabled")
        self.set_status("Reactivando servicios protegidos...")

        def worker() -> None:
            try:
                logs = reactivate_protected_services(self.service_manager, backup_data)
                self.after(0, lambda: self._reactivate_done(logs, None))
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda e=exc: self._reactivate_done([], e))

        threading.Thread(target=worker, daemon=True).start()

    def _reactivate_done(self, logs: list[str], error: Exception | None) -> None:
        self._reactivating = False
        self.reactivate_btn.state(["!disabled"])
        self.actions_menu.entryconfigure(self.reactivate_menu_index, state="normal")

        if error is not None:
            self.log(f"ERROR reactivando servicios protegidos: {error}")
            messagebox.showerror(
                "Error",
                f"No se pudo completar la reactivación:\n\n{error}",
            )
        else:
            for line in logs:
                self.log(line)
            has_errors = any(line.startswith("ERROR") for line in logs)
            if has_errors:
                messagebox.showwarning(
                    "Reactivación completada con errores",
                    "Se procesaron los servicios protegidos, pero hubo errores.\n"
                    "Revisa la pestaña Registro.",
                )
            else:
                messagebox.showinfo(
                    "Reactivación completada",
                    "Se reactivaron los servicios protegidos necesarios.\n"
                    "Los servicios no esenciales y los programas de inicio no se "
                    "han tocado.",
                )

        self.services_tab.refresh(full=True)
        self.startup_tab.refresh()
        self.backup_tab.refresh()
        self._update_backup_label()
        self.set_status("Listo.")
        self.after(700, lambda: self.check_protected(show_ok=False))

    def _update_backup_label(self) -> None:
        try:
            if not self.backup_manager.exists():
                self.backup_var.set("Copia: no existe")
                return
            data = self.backup_manager.load()
            self.backup_var.set(
                f"Copia: {data.get('created_at', '?')} · "
                f"{len(data.get('services', []))} servicios · "
                f"{len(data.get('startup', []))} inicios"
            )
        except Exception:
            self.backup_var.set("Copia: ilegible")

    def refresh_all(self) -> None:
        self.set_status("Actualizando...")
        self.services_tab.refresh(full=True)
        self.startup_tab.refresh()
        self.backup_tab.refresh()
        self._update_backup_label()
        for warning in self.startup_manager.warnings:
            self.log(warning)
        self.set_status("Listo.")

    # --- Acción masiva --------------------------------------------------

    def bulk_disable(self, stop_running: bool = False) -> None:
        """Deshabilita servicios no esenciales automáticos y programas de inicio.

        Con ``stop_running=True`` también intenta detener los servicios que
        estén en ejecución. Es la variante agresiva, separada de la segura.
        """
        if self.action_busy():
            return

        self.set_status("Calculando servicios no esenciales y programas de inicio...")
        self.update_idletasks()
        try:
            services = self.service_manager.list_services()
            startup = self.startup_manager.list_items()
            disabler = BulkDisabler(
                self.service_manager, self.startup_manager, self.backup_manager
            )
            plan = disabler.plan(services, startup)
        except Exception as exc:  # noqa: BLE001
            self.log(f"ERROR calculando la acción masiva: {exc}")
            messagebox.showerror("Error", f"No se pudo calcular la acción:\n\n{exc}")
            return

        if plan.total == 0:
            messagebox.showinfo(
                "Sin cambios",
                "No hay servicios no esenciales con inicio Automático "
                "ni programas de inicio activos.",
            )
            return

        hints = (
            "anydesk",
            "teamviewer",
            "rustdesk",
            "vnc",
            "defender",
            "security",
            "antivirus",
            "remote",
        )
        sensitive = sorted(
            {
                item.name
                for item in plan.startup
                if any(hint in item.name.lower() for hint in hints)
            }
        )

        running_targets = sum(
            1
            for service in plan.services
            if service.state_code in (4, 2, 5, 7)  # running, start/continue pending, paused
        )

        message = (
            "Se van a deshabilitar:\n"
            f"  • {len(plan.services)} servicios no críticos con inicio Automático\n"
            f"  • {len(plan.startup)} programas de inicio activos\n\n"
        )
        if stop_running:
            message += (
                f"Además se intentará DETENER los {running_targets} servicios que "
                "están en ejecución. Esto puede cortar la red, el audio, la impresión "
                "o servicios de terceros de forma inmediata.\n\n"
            )
        else:
            message += (
                "Se cambiará el tipo de inicio a Deshabilitado. Los servicios que ya "
                "están en ejecución NO se detendrán; dejarán de arrancar en el próximo "
                "inicio de Windows.\n\n"
            )

        message += (
            "No se tocarán los servicios críticos ni sus dependencias protegidas.\n"
            "Antes se usará o creará backupservices.json. Podrás volver atrás con "
            "«Recargar servicios predeterminados».\n\n"
        )
        if sensitive:
            preview = "\n  • ".join(sensitive[:10])
            message += (
                "ATENCIÓN: también se incluyen programas de seguridad o acceso "
                f"remoto:\n  • {preview}\n\n"
            )
        message += "¿Continuar?"

        title = (
            "Deshabilitar y detener servicios"
            if stop_running
            else "Deshabilitar servicios básicos"
        )
        if not messagebox.askyesno(title, message):
            return

        self._bulk_running = True
        self.actions_menu.entryconfigure(self.bulk_menu_index, state="disabled")
        self.actions_menu.entryconfigure(self.bulk_stop_menu_index, state="disabled")
        self.set_status(
            "Deshabilitando y deteniendo servicios..."
            if stop_running
            else "Deshabilitando servicios y programas de inicio..."
        )

        def worker() -> None:
            try:
                logs = disabler.run(
                    services, startup, plan, stop_running=stop_running
                )
                self.after(0, lambda: self._bulk_done(logs, None))
            except Exception as exc:  # noqa: BLE001
                self.after(0, lambda e=exc: self._bulk_done([], e))

        threading.Thread(target=worker, daemon=True).start()

    def _bulk_done(self, logs: list[str], error: Exception | None) -> None:
        self._bulk_running = False
        self.actions_menu.entryconfigure(self.bulk_menu_index, state="normal")
        self.actions_menu.entryconfigure(self.bulk_stop_menu_index, state="normal")

        if error is not None:
            self.log(f"ERROR en la acción masiva: {error}")
            messagebox.showerror(
                "Error",
                f"La acción masiva no se completó:\n\n{error}\n\n"
                "Revisa la pestaña Registro. Si se modificó algo, puedes restaurar "
                "con «Recargar servicios predeterminados».",
            )
        else:
            for line in logs:
                self.log(line)
            messagebox.showinfo(
                "Acción completada",
                "Se procesó la deshabilitación masiva.\n"
                "Revisa la pestaña Registro para ver el detalle y los errores.",
            )

        self.services_tab.refresh(full=True)
        self.startup_tab.refresh()
        self.backup_tab.refresh()
        self._update_backup_label()
        self.set_status("Listo.")
        self.after(700, lambda: self.check_protected(show_ok=False))

    # --- Utilidades -----------------------------------------------------

    def log(self, message: str) -> None:
        self.log_tab.append(message)
        self.set_status(message)

    def set_status(self, message: str) -> None:
        self.status_var.set(message)

    def action_busy(self) -> bool:
        """True si hay una operación de servicios o inicios en curso."""
        return (
            self._restore_running
            or self._bulk_running
            or self._reactivating
            or getattr(self.services_tab, "_busy", False)
            or getattr(self.startup_tab, "_busy", False)
        )

    def _on_close(self) -> None:
        if self.action_busy():
            messagebox.showinfo(
                "Acción en curso",
                "Espera a que termine la operación actual antes de cerrar.",
            )
            return
        try:
            self.services_tab.stop_auto_refresh()
        except Exception:
            pass
        self.destroy()


class ServicesTab(ttk.Frame):
    """Pestaña de servicios con búsqueda, estado y acciones."""

    COLUMNS = ("name", "display", "state", "start", "critical", "path")

    def __init__(self, parent: ttk.Notebook, app: App) -> None:
        super().__init__(parent, padding=8)
        self.app = app
        self.manager = app.service_manager
        self.services: dict[str, object] = {}
        self._busy = False
        self._auto_id: str | None = None
        self._build()

    def _build(self) -> None:
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")

        ttk.Label(toolbar, text="Buscar:").pack(side="left")
        self.search_var = tk.StringVar()
        search = ttk.Entry(toolbar, textvariable=self.search_var, width=32)
        search.pack(side="left", padx=(6, 16))
        self.search_var.trace_add("write", lambda *_args: self.rebuild())

        ttk.Label(toolbar, text="Estado:").pack(side="left")
        self.filter_var = tk.StringVar(value="Todos")
        filter_box = ttk.Combobox(
            toolbar,
            textvariable=self.filter_var,
            values=["Todos", "En ejecución", "Detenidos"],
            state="readonly",
            width=16,
        )
        filter_box.pack(side="left", padx=(6, 16))
        filter_box.bind("<<ComboboxSelected>>", lambda _event: self.rebuild())

        ttk.Button(toolbar, text="Actualizar", command=lambda: self.refresh(full=True)).pack(
            side="left"
        )

        self.count_var = tk.StringVar(value="")
        ttk.Label(toolbar, textvariable=self.count_var).pack(side="right")

        tree_frame = ttk.Frame(self)
        tree_frame.pack(fill="both", expand=True, pady=(8, 6))
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        self.tree = ttk.Treeview(
            tree_frame,
            columns=self.COLUMNS,
            show="headings",
            selectmode="browse",
        )
        headings = {
            "name": "Servicio",
            "display": "Nombre para mostrar",
            "state": "Estado",
            "start": "Inicio",
            "critical": "Protección",
            "path": "Ruta del ejecutable",
        }
        widths = {
            "name": 170,
            "display": 300,
            "state": 110,
            "start": 110,
            "critical": 95,
            "path": 430,
        }
        for column in self.COLUMNS:
            self.tree.heading(column, text=headings[column])
            self.tree.column(column, width=widths[column], minwidth=70, stretch=column in ("display", "path"))
        self.tree.tag_configure("critical", background="#fde8e8", foreground="#7a1010")
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._update_selection())

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        vsb.grid(row=0, column=1, sticky="ns")
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        hsb.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        actions = ttk.Frame(self)
        actions.pack(fill="x")
        self.selection_var = tk.StringVar(value="Selecciona un servicio")
        ttk.Label(actions, textvariable=self.selection_var, font=("Segoe UI", 9, "bold")).pack(
            side="left"
        )
        self.critical_var = tk.StringVar(value="")
        ttk.Label(
            actions,
            textvariable=self.critical_var,
            style="Critical.TLabel",
        ).pack(side="left", padx=(12, 0))

        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=(6, 0))
        self.start_btn = ttk.Button(controls, text="Iniciar", command=self.start_selected)
        self.start_btn.pack(side="left", padx=(0, 6))
        self.stop_btn = ttk.Button(controls, text="Detener", command=self.stop_selected)
        self.stop_btn.pack(side="left", padx=(0, 18))

        ttk.Label(controls, text="Tipo de inicio:").pack(side="left")
        self.start_type_var = tk.StringVar(value="Automático")
        self.start_combo = ttk.Combobox(
            controls,
            textvariable=self.start_type_var,
            values=UI_START_OPTIONS,
            state="readonly",
            width=16,
        )
        self.start_combo.pack(side="left", padx=(6, 6))
        self.apply_btn = ttk.Button(
            controls, text="Aplicar", command=self.apply_start_type
        )
        self.apply_btn.pack(side="left")

        self.start_note_var = tk.StringVar(value="")
        ttk.Label(controls, textvariable=self.start_note_var, style="Subtle.TLabel").pack(
            side="left", padx=(12, 0)
        )

        self._set_controls(False)

    # --- Datos ----------------------------------------------------------

    def _values(self, service) -> tuple:
        return (
            service.name,
            service.display_name,
            service.state,
            service.start_type,
            "CRÍTICO" if service.critical else "",
            service.executable,
        )

    def _matches(self, service) -> bool:
        query = self.search_var.get().strip().lower()
        if query:
            haystack = f"{service.name} {service.display_name} {service.executable}".lower()
            if query not in haystack:
                return False
        selected_filter = self.filter_var.get()
        if selected_filter == "En ejecución" and service.state_code != 4:
            return False
        if selected_filter == "Detenidos" and service.state_code != 1:
            return False
        return True

    def rebuild(self) -> None:
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for service in sorted(
            self.services.values(),
            key=lambda item: (item.display_name.lower(), item.name.lower()),
        ):
            if not self._matches(service):
                continue
            tags = ("critical",) if service.critical else ()
            self.tree.insert(
                "",
                "end",
                iid=service.name,
                values=self._values(service),
                tags=tags,
            )
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
        self.count_var.set(
            f"{len(self.tree.get_children())} visibles / {len(self.services)} servicios"
        )
        self._update_selection()

    def refresh(self, full: bool = False) -> None:
        if self._busy or self.app.action_busy():
            return
        try:
            if full or not self.services:
                self.services = {s.name: s for s in self.manager.list_services()}
                self.rebuild()
            else:
                states = self.manager.refresh_states()
                if set(states) != set(self.services):
                    self.services = {s.name: s for s in self.manager.list_services()}
                    self.rebuild()
                else:
                    for name, label in states.items():
                        service = self.services.get(name)
                        if service and service.state != label:
                            service.state = label
                            service.state_code = STATE_CODES.get(label, -1)
                            if self.tree.exists(name):
                                self.tree.item(name, values=self._values(service))
                    self._update_selection()
        except Exception as exc:  # noqa: BLE001
            self.app.log(f"ERROR actualizando servicios: {exc}")

    # --- Selección y acciones ------------------------------------------

    def _selected_service(self):
        selection = self.tree.selection()
        if not selection:
            return None
        return self.services.get(selection[0])

    def _update_selection(self) -> None:
        service = self._selected_service()
        if service is None:
            self.selection_var.set("Selecciona un servicio")
            self.critical_var.set("")
            self.start_note_var.set("")
            self._set_controls(False)
            return

        self.selection_var.set(f"{service.display_name} ({service.name})")
        if service.critical:
            self.critical_var.set(f"Protegido: {service.critical_reason}")
            self._update_protected_controls(service)
            return

        self.critical_var.set("")
        self._set_controls(True)
        if service.start_type in UI_START_OPTIONS:
            self.start_type_var.set(service.start_type)
            self.apply_btn.state(["!disabled"])
            self.start_note_var.set("")
        else:
            self.start_type_var.set("Automático")
            self.apply_btn.state(["disabled"])
            self.start_note_var.set(f"Tipo actual: {service.start_type} (no editable aquí)")

    def _update_protected_controls(self, service) -> None:
        """Protegido: se puede iniciar/reactivar, pero no detener/deshabilitar."""
        self.stop_btn.state(["disabled"])
        if service.start_type == "Deshabilitado":
            self.start_btn.state(["disabled"])
            self.start_combo.configure(
                state="readonly", values=["Automático", "Manual"]
            )
            self.start_type_var.set("Automático")
            self.apply_btn.state(["!disabled"])
            self.start_note_var.set(
                "Protegido y deshabilitado: puedes reactivarlo a Automático o Manual."
            )
            return

        self.start_combo.configure(state="disabled", values=UI_START_OPTIONS)
        if service.start_type in UI_START_OPTIONS:
            self.start_type_var.set(service.start_type)
        else:
            self.start_type_var.set("Automático")
        self.apply_btn.state(["disabled"])
        running = service.state_code == 4
        self.start_btn.state(["disabled"] if running else ["!disabled"])
        if service.start_type in ("Automático", "Manual"):
            self.start_note_var.set(
                "Protegido: no se puede detener ni deshabilitar; sí iniciar si está parado."
            )
        else:
            self.start_note_var.set(f"Tipo actual: {service.start_type} (protegido).")

    def _set_controls(self, enabled: bool) -> None:
        state = ["!disabled"] if enabled else ["disabled"]
        for widget in (self.start_btn, self.stop_btn, self.apply_btn):
            widget.state(state)
        self.start_combo.configure(
            state="readonly" if enabled else "disabled",
            values=UI_START_OPTIONS,
        )

    def start_selected(self) -> None:
        service = self._selected_service()
        if service is None:
            return
        if service.critical:
            if service.start_type == "Deshabilitado":
                messagebox.showwarning(
                    "Servicio protegido",
                    f"{service.display_name} está deshabilitado.\n\n"
                    "Para iniciarlo, cámbialo primero a Automático o Manual.",
                )
                return
            if service.state_code == 4:
                self.app.log(f"{service.name}: ya está en ejecución.")
                return
            self._run_action(
                f"Iniciar {service.name}",
                lambda: self.manager.start(service.name),
                full=False,
            )
            return
        self._run_action(
            f"Iniciar {service.name}",
            lambda: self.manager.start(service.name),
            full=False,
        )

    def stop_selected(self) -> None:
        service = self._selected_service()
        if service is None:
            return
        if service.critical:
            messagebox.showwarning(
                "Servicio protegido",
                f"{service.display_name} es crítico y no se puede detener.\n\n"
                f"{service.critical_reason}",
            )
            return
        if not messagebox.askyesno(
            "Detener servicio",
            f"¿Detener «{service.display_name}» ({service.name})?\n\n"
            "Los servicios dependientes también pueden detenerse.",
        ):
            return
        self._run_action(
            f"Detener {service.name}",
            lambda: self.manager.stop(service.name),
            full=False,
        )

    def apply_start_type(self) -> None:
        service = self._selected_service()
        if service is None:
            return
        target = self.start_type_var.get()
        if target not in UI_START_OPTIONS:
            return
        if service.critical:
            if target == "Deshabilitado":
                messagebox.showwarning(
                    "Servicio protegido",
                    f"{service.display_name} está protegido y no se puede deshabilitar.",
                )
                return
            if service.start_type != "Deshabilitado":
                messagebox.showwarning(
                    "Servicio protegido",
                    f"{service.display_name} ya está en un tipo de inicio seguro.\n\n"
                    "Solo se permite reactivarlo si estuviera deshabilitado.",
                )
                return
            if not messagebox.askyesno(
                "Reactivar servicio protegido",
                f"¿Reactivar «{service.display_name}» como {target}?\n\n"
                "Es un servicio protegido; esta acción solo lo saca de Deshabilitado.",
            ):
                return
            self._run_action(
                f"Reactivar {service.name} a {target}",
                lambda: self.manager.set_start_type(service.name, target),
                full=True,
            )
            return
        if target == service.start_type:
            self.app.log(f"{service.name}: ya tiene el tipo de inicio {target}.")
            return
        if target == "Deshabilitado":
            if not messagebox.askyesno(
                "Deshabilitar servicio",
                f"¿Deshabilitar «{service.display_name}» ({service.name})?\n\n"
                "No volverá a arrancar hasta que cambies el tipo de inicio.",
            ):
                return
        self._run_action(
            f"Cambiar {service.name} a {target}",
            lambda: self.manager.set_start_type(service.name, target),
            full=True,
        )

    def _run_action(self, label: str, function, full: bool) -> None:
        if self._busy or self.app.action_busy():
            return
        self._busy = True
        self._set_controls(False)
        self.app.set_status(f"{label}...")

        def worker() -> None:
            try:
                result = function()
                self.app.after(0, lambda: self._action_done(label, result, None, full))
            except Exception as exc:  # noqa: BLE001
                self.app.after(0, lambda e=exc: self._action_done(label, None, e, full))

        threading.Thread(target=worker, daemon=True).start()

    def _action_done(self, label: str, result, error: Exception | None, full: bool) -> None:
        self._busy = False
        if error is not None:
            self.app.log(f"ERROR · {label}: {error}")
            messagebox.showerror("Error", f"{label}:\n\n{error}")
        else:
            self.app.log(f"OK · {label}: {result}")
        self.refresh(full=full)
        self._update_selection()

    # --- Refresco automático -------------------------------------------

    def start_auto_refresh(self) -> None:
        if self._auto_id is None:
            self._auto_id = self.after(2500, self._auto_tick)

    def stop_auto_refresh(self) -> None:
        if self._auto_id is not None:
            try:
                self.after_cancel(self._auto_id)
            except tk.TclError:
                pass
            self._auto_id = None

    def _auto_tick(self) -> None:
        self._auto_id = None
        if not self._busy:
            self.refresh(full=False)
        self.start_auto_refresh()


class StartupTab(ttk.Frame):
    """Pestaña de programas de inicio (registro Run y carpetas Startup)."""

    COLUMNS = ("name", "command", "location", "status", "source")

    def __init__(self, parent: ttk.Notebook, app: App) -> None:
        super().__init__(parent, padding=8)
        self.app = app
        self.manager = app.startup_manager
        self.items: dict[str, StartupItem] = {}
        self._busy = False
        self._build()

    def _build(self) -> None:
        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x")
        ttk.Label(toolbar, text="Buscar:").pack(side="left")
        self.search_var = tk.StringVar()
        ttk.Entry(toolbar, textvariable=self.search_var, width=36).pack(
            side="left", padx=(6, 16)
        )
        self.search_var.trace_add("write", lambda *_args: self.rebuild())
        ttk.Button(toolbar, text="Actualizar", command=self.refresh).pack(side="left")
        self.count_var = tk.StringVar(value="")
        ttk.Label(toolbar, textvariable=self.count_var).pack(side="right")

        tree_frame = ttk.Frame(self)
        tree_frame.pack(fill="both", expand=True, pady=(8, 6))
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        self.tree = ttk.Treeview(
            tree_frame,
            columns=self.COLUMNS,
            show="headings",
            selectmode="browse",
        )
        headings = {
            "name": "Programa",
            "command": "Comando / ruta",
            "location": "Ubicación",
            "status": "Estado",
            "source": "Origen",
        }
        widths = {
            "name": 220,
            "command": 430,
            "location": 330,
            "status": 110,
            "source": 130,
        }
        for column in self.COLUMNS:
            self.tree.heading(column, text=headings[column])
            self.tree.column(column, width=widths[column], minwidth=70, stretch=column in ("command", "location"))
        self.tree.tag_configure("disabled", background="#eeeeee", foreground="#555555")
        self.tree.tag_configure("protected", background="#e8f1fb", foreground="#0b4f8a")
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._update_buttons())

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        vsb.grid(row=0, column=1, sticky="ns")
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        hsb.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        actions = ttk.Frame(self)
        actions.pack(fill="x")
        self.selection_var = tk.StringVar(value="Selecciona un programa de inicio")
        ttk.Label(actions, textvariable=self.selection_var, font=("Segoe UI", 9, "bold")).pack(
            side="left"
        )
        self.enable_btn = ttk.Button(
            actions, text="Activar", command=self.enable_selected
        )
        self.enable_btn.pack(side="right", padx=(6, 0))
        self.disable_btn = ttk.Button(
            actions, text="Desactivar", command=self.disable_selected
        )
        self.disable_btn.pack(side="right", padx=(6, 0))
        self._update_buttons()

    def refresh(self) -> None:
        if self._busy or self.app.action_busy():
            return
        try:
            self.items = {item.id: item for item in self.manager.list_items()}
            for warning in self.manager.warnings:
                self.app.log(warning)
            self.rebuild()
        except Exception as exc:  # noqa: BLE001
            self.app.log(f"ERROR leyendo programas de inicio: {exc}")

    def _matches(self, item: StartupItem) -> bool:
        query = self.search_var.get().strip().lower()
        if not query:
            return True
        return query in f"{item.name} {item.command} {item.location}".lower()

    def rebuild(self) -> None:
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for item in sorted(
            self.items.values(),
            key=lambda entry: (entry.name.lower(), entry.location.lower()),
        ):
            if not self._matches(item):
                continue
            if not item.enabled:
                tags = ("disabled",)
                status = "Deshabilitado"
            elif item.protected:
                tags = ("protected",)
                status = "Protegido"
            else:
                tags = ()
                status = "Activo"
            self.tree.insert(
                "",
                "end",
                iid=item.id,
                values=(
                    item.name,
                    item.command,
                    item.location,
                    status,
                    self._source_label(item),
                ),
                tags=tags,
            )
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
        self.count_var.set(f"{len(self.tree.get_children())} visibles / {len(self.items)}")
        self._update_buttons()

    @staticmethod
    def _source_label(item: StartupItem) -> str:
        if item.kind == "registry":
            return f"Registro {item.hive}"
        return "Carpeta usuario" if item.scope == "user" else "Carpeta común"

    def _selected_item(self) -> StartupItem | None:
        selection = self.tree.selection()
        if not selection:
            return None
        return self.items.get(selection[0])

    def _update_buttons(self) -> None:
        item = self._selected_item()
        if item is None:
            self.selection_var.set("Selecciona un programa de inicio")
            self.enable_btn.state(["disabled"])
            self.disable_btn.state(["disabled"])
            return
        if item.protected:
            suffix = " · Protegido" if item.enabled else " · Deshabilitado"
            self.selection_var.set(f"{item.name}{suffix}")
            self.enable_btn.state(["!disabled"] if not item.enabled else ["disabled"])
            self.disable_btn.state(["disabled"])
            return
        self.selection_var.set(f"{item.name} · {self._source_label(item)}")
        self.enable_btn.state(["!disabled"] if not item.enabled else ["disabled"])
        self.disable_btn.state(["!disabled"] if item.enabled else ["disabled"])

    def enable_selected(self) -> None:
        item = self._selected_item()
        if item is None or item.enabled:
            return
        self._run_action(f"Activar {item.name}", lambda: self.manager.enable(item))

    def disable_selected(self) -> None:
        item = self._selected_item()
        if item is None or not item.enabled:
            return
        if item.protected:
            messagebox.showwarning(
                "Programa protegido",
                f"«{item.name}» está protegido por ser de red/Internet o de "
                f"pantalla/GPU y no se puede desactivar desde aquí.\n\n"
                f"{item.protected_reason}",
            )
            return
        if not messagebox.askyesno(
            "Desactivar inicio",
            f"¿Desactivar «{item.name}» del inicio de Windows?\n\n"
            f"Origen: {self._source_label(item)}\n"
            f"Comando: {item.command}",
        ):
            return
        self._run_action(f"Desactivar {item.name}", lambda: self.manager.disable(item))

    def _run_action(self, label: str, function) -> None:
        if self._busy or self.app.action_busy():
            return
        self._busy = True
        self.enable_btn.state(["disabled"])
        self.disable_btn.state(["disabled"])
        self.app.set_status(f"{label}...")

        def worker() -> None:
            try:
                result = function()
                self.app.after(0, lambda: self._action_done(label, result, None))
            except Exception as exc:  # noqa: BLE001
                self.app.after(0, lambda e=exc: self._action_done(label, None, e))

        threading.Thread(target=worker, daemon=True).start()

    def _action_done(self, label: str, result, error: Exception | None) -> None:
        self._busy = False
        if error is not None:
            self.app.log(f"ERROR · {label}: {error}")
            messagebox.showerror("Error", f"{label}:\n\n{error}")
        else:
            self.app.log(f"OK · {label}: {result}")
        self.refresh()


class BackupTab(ttk.Frame):
    """Información y acciones sobre backupservices.json."""

    def __init__(self, parent: ttk.Notebook, app: App) -> None:
        super().__init__(parent, padding=16)
        self.app = app
        self._build()

    def _build(self) -> None:
        ttk.Label(self, text="Copia de seguridad del estado original", style="Title.TLabel").pack(
            anchor="w"
        )
        ttk.Label(
            self,
            text=(
                "El respaldo guarda el estado y el tipo de inicio de todos los servicios, "
                "y los programas de inicio activos. Se crea automáticamente la primera vez."
            ),
            style="Subtle.TLabel",
            wraplength=900,
            justify="left",
        ).pack(anchor="w", pady=(4, 16))

        self.info_var = tk.StringVar(value="")
        ttk.Label(self, textvariable=self.info_var, justify="left").pack(anchor="w")
        self.path_var = tk.StringVar(value=str(BACKUP_PATH))
        ttk.Label(self, textvariable=self.path_var, foreground="#0b5cad").pack(
            anchor="w", pady=(8, 0)
        )

        buttons = ttk.Frame(self)
        buttons.pack(anchor="w", pady=(20, 0))
        ttk.Button(
            buttons, text="Crear copia nueva", command=lambda: self.app.create_backup(manual=True)
        ).pack(side="left", padx=(0, 8))
        ttk.Button(
            buttons,
            text="Recargar servicios predeterminados",
            command=self.app.restore_backup,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Abrir carpeta del proyecto", command=self._open_folder).pack(
            side="left"
        )

        ttk.Separator(self, orient="horizontal").pack(fill="x", pady=24)
        ttk.Label(
            self,
            text=(
                "Protección: los servicios marcados como CRÍTICOS no se pueden detener ni "
                "deshabilitar desde la interfaz ni desde la restauración. Los programas de "
                "inicio deshabilitados se guardan en backup_state/startup."
            ),
            style="Subtle.TLabel",
            wraplength=900,
            justify="left",
        ).pack(anchor="w")

    def refresh(self) -> None:
        if not self.app.backup_manager.exists():
            self.info_var.set("No hay copia de seguridad. Se creará al iniciar o con el botón.")
            return
        try:
            data = self.app.backup_manager.load()
            self.info_var.set(
                f"Creada: {data.get('created_at', '?')}\n"
                f"Equipo: {data.get('computer', '?')}\n"
                f"Servicios respaldados: {len(data.get('services', []))}\n"
                f"Programas de inicio respaldados: {len(data.get('startup', []))}"
            )
        except Exception as exc:  # noqa: BLE001
            self.info_var.set(f"No se pudo leer la copia: {exc}")

    def _open_folder(self) -> None:
        try:
            os.startfile(str(PROJECT_DIR))
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Error", f"No se pudo abrir la carpeta:\n{exc}")


class LogTab(ttk.Frame):
    """Registro de operaciones, seleccionable y copiable con el ratón."""

    def __init__(self, parent: ttk.Notebook) -> None:
        super().__init__(parent, padding=8)

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 6))
        ttk.Button(
            toolbar, text="Copiar selección", command=self.copy_selection
        ).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Copiar todo", command=self.copy_all).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(toolbar, text="Seleccionar todo", command=self.select_all).pack(
            side="left", padx=(0, 6)
        )
        ttk.Button(toolbar, text="Limpiar", command=self.clear).pack(side="right")
        ttk.Label(
            toolbar,
            text="Selecciona con el ratón o usa «Copiar todo»",
            style="Subtle.TLabel",
        ).pack(side="left", padx=(12, 0))

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.text = tk.Text(body, wrap="word", state="disabled", height=18)
        self.text.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=self.text.yview)
        scrollbar.pack(side="right", fill="y")
        self.text.configure(yscrollcommand=scrollbar.set)

        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label="Copiar selección", command=self.copy_selection)
        self.menu.add_command(label="Copiar todo", command=self.copy_all)
        self.menu.add_command(label="Seleccionar todo", command=self.select_all)
        self.menu.add_separator()
        self.menu.add_command(label="Limpiar registro", command=self.clear)

        self.text.bind("<Button-3>", self._show_menu)
        self.text.bind("<Control-c>", self._on_copy)
        self.text.bind("<Control-Insert>", self._on_copy)
        self.text.bind("<Control-a>", self._on_select_all)

        self.text.configure(state="normal")
        self.text.insert("end", "WinServiceManager iniciado.\n")
        self.text.configure(state="disabled")

    def append(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.text.configure(state="normal")
        self.text.insert("end", f"[{timestamp}] {message}\n")
        self.text.see("end")
        self.text.configure(state="disabled")

    def copy_selection(self) -> None:
        try:
            text = self.text.get("sel.first", "sel.last")
        except tk.TclError:
            text = ""
        if not text:
            self._set_status(
                "No hay texto seleccionado. Usa «Copiar todo» o selecciona con el ratón."
            )
            return
        self._copy_to_clipboard(text)

    def copy_all(self) -> None:
        text = self.text.get("1.0", "end-1c")
        if not text.strip():
            self._set_status("El registro está vacío.")
            return
        self._copy_to_clipboard(text)

    def select_all(self) -> None:
        self.text.tag_add("sel", "1.0", "end-1c")
        self.text.mark_set("insert", "1.0")
        self.text.focus_set()
        self._set_status("Registro seleccionado. Pulsa «Copiar selección» o Ctrl+C.")

    def clear(self) -> None:
        if not messagebox.askyesno(
            "Limpiar registro",
            "¿Borrar todo el contenido del registro de esta sesión?",
        ):
            return
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", "WinServiceManager iniciado.\n")
        self.text.configure(state="disabled")
        self._set_status("Registro limpiado.")

    def _copy_to_clipboard(self, text: str) -> None:
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.update_idletasks()
        except tk.TclError as exc:
            self._set_status(f"No se pudo copiar al portapapeles: {exc}")
            return
        self._set_status(f"Copiado al portapapeles: {len(text)} caracteres.")

    def _set_status(self, message: str) -> None:
        top = self.winfo_toplevel()
        setter = getattr(top, "set_status", None)
        if callable(setter):
            setter(message)

    def _show_menu(self, event: tk.Event) -> None:
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def _on_copy(self, _event: tk.Event | None = None) -> str:
        self.copy_selection()
        return "break"

    def _on_select_all(self, _event: tk.Event | None = None) -> str:
        self.select_all()
        return "break"
