import argparse
import math
import sqlite3
import tempfile
import time
import tkinter as tk
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path
from queue import Empty
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from .interfaces import Interface
from .metrics import format_bytes, summarize
from .monitor import Monitor, Snapshot
from .reports import export_csv
from .settings import DATA_DIR, Settings
from .storage import Measurement, Storage
from .traffic import Traffic


def value(number: float | None, unit: str = "ms") -> str:
    return "—" if number is None else f"{number:.1f}".replace(".", ",") + f" {unit}"


class App(ctk.CTk):
    def __init__(self, data_dir: Path, demo: bool = False) -> None:
        self.settings_path = data_dir / "settings.json"
        self.settings = Settings.load(self.settings_path)
        ctk.set_appearance_mode("dark" if self.settings.theme == "Escuro" else "light")
        ctk.set_default_color_theme("blue")
        super().__init__()
        self.demo = demo
        self.icon_path = Path(__file__).resolve().parent / "assets" / "networkmonitor.ico"
        if self.icon_path.is_file():
            self.iconbitmap(str(self.icon_path))
        self.title("NetworkMonitor")
        self.geometry("1160x790")
        self.minsize(880, 680)
        self.storage = Storage(data_dir / "history.sqlite")
        self.worker: Monitor | None = None
        self.closing = False
        self.switching = False
        self.last: Snapshot | None = None
        self.series: deque[Measurement] = deque(maxlen=60)
        self.page = "Painel"
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, width=172, corner_radius=0, fg_color=("#e3ebf4", "#101a29"))
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(6, weight=1)
        ctk.CTkLabel(sidebar, text="NetworkMonitor", font=("Segoe UI", 17, "bold")).grid(
            row=0, column=0, padx=12, pady=(24, 20))
        self.nav = {}
        for index, name in enumerate(("Painel", "Interfaces", "Histórico", "Configurações"), 1):
            button = ctk.CTkButton(sidebar, text=name, anchor="w", height=38,
                                   command=lambda page=name: self.show(page))
            button.grid(row=index, column=0, sticky="ew", padx=13, pady=4)
            self.nav[name] = button
        ctk.CTkLabel(sidebar, text="0.1.0", text_color=("#4d647e", "#94abc4")).grid(
            row=7, column=0, pady=16)
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=0, column=1, sticky="nsew", padx=24, pady=16)
        self.protocol("WM_DELETE_WINDOW", self.close)
        if demo:
            self.seed_demo()
        else:
            self.start()
        self.show("Painel")
        self.poll_id = self.after(150, self.poll)

    def seed_demo(self) -> None:
        interface = Interface("Wi-Fi de demonstração", True, ("192.0.2.24",), ("2001:db8::24",),
                              "192.0.2.1", ("192.0.2.53",))
        samples = []
        now = time.time()
        for index in range(42):
            latency = 24 + 5 * math.sin(index / 2) + (11 if index % 11 == 0 else 0)
            samples.append(latency)
            row = Measurement(now - (41 - index) * 5, interface.name, latency, 0,
                              65536 * (5 + 4 * math.sin(index / 4) ** 2),
                              65536 * (1 + math.cos(index / 5) ** 2), "Destino acessível",
                              "Reconexão" if index == 7 else "")
            self.series.append(row)
            self.storage.record(row)
        self.last = Snapshot(row, summarize(samples[-30:]),
                             Traffic(row.download, row.upload, 94_371_840, 18_874_368),
                             (interface,), 205)

    def start(self) -> None:
        self.worker = Monitor(self.settings, self.storage)
        self.worker.start()

    def show(self, page: str) -> None:
        self.page = page
        for widget in self.body.winfo_children():
            widget.destroy()
        if hasattr(self, "figure"):
            self.figure.clear()
            del self.figure, self.canvas, self.axes
        for name, button in self.nav.items():
            button.configure(fg_color=("#275991", "#204775") if name == page else "transparent",
                             text_color=("white", "#e6eef8") if name == page else ("#1c3450", "#cedcef"))
        ctk.CTkLabel(self.body, text=page, font=("Segoe UI", 28, "bold")).pack(anchor="w", pady=(1, 10))
        {
            "Painel": self.dashboard, "Interfaces": self.interfaces,
            "Histórico": self.history, "Configurações": self.preferences,
        }[page]()

    def dashboard(self) -> None:
        self.status = ctk.CTkLabel(self.body, text="Aguardando primeira medição",
                                   font=("Segoe UI", 14, "bold"), anchor="w")
        self.status.pack(fill="x")
        self.alert = ctk.CTkLabel(self.body, text="", anchor="w", text_color=("#8b5104", "#f5ba63"))
        self.alert.pack(fill="x")
        grid = ctk.CTkFrame(self.body, fg_color="transparent")
        grid.pack(fill="x", pady=(3, 10))
        self.cards = {}
        for index, label in enumerate((
            "Latência atual", "Latência média", "Perda de pacotes", "Jitter",
            "Download atual", "Upload atual", "Recebido na sessão", "Enviado na sessão",
        )):
            column = index % 4
            grid.grid_columnconfigure(column, weight=1, uniform="metric")
            card = ctk.CTkFrame(grid, fg_color=("#edf3fa", "#162438"))
            card.grid(row=index // 4, column=column, sticky="nsew", padx=3, pady=4)
            ctk.CTkLabel(card, text=label, text_color=("#405774", "#a8bed7"),
                         font=("Segoe UI", 11)).pack(anchor="w", padx=10, pady=(7, 0))
            result = ctk.CTkLabel(card, text="—", font=("Segoe UI", 20, "bold"))
            result.pack(anchor="w", padx=10, pady=(0, 8))
            self.cards[label] = result
        self.extremes = ctk.CTkLabel(self.body, text="", anchor="w")
        self.extremes.pack(fill="x")
        chart = ctk.CTkFrame(self.body, fg_color=("#edf3fa", "#162438"))
        chart.pack(fill="both", expand=True)
        self.figure = Figure(figsize=(7.3, 3.4), dpi=100, layout="constrained")
        self.axes = self.figure.subplots(2, 1, sharex=True)
        self.canvas = FigureCanvasTkAgg(self.figure, master=chart)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)
        self.render_dashboard()

    def render_dashboard(self) -> None:
        if self.last:
            row, stats, traffic = self.last.row, self.last.latency, self.last.traffic
            elapsed = int(self.last.elapsed)
            duration = f"{elapsed // 3600:02}:{elapsed // 60 % 60:02}:{elapsed % 60:02}"
            color = {
                "Destino acessível": ("#106437", "#79e5aa"),
                "Desconectado": ("#9e2433", "#ff8d9b"),
            }.get(row.status, ("#8b5104", "#f5ba63"))
            self.status.configure(text=f"{row.status}   •   {row.interface or 'Sem interface'}   •   {duration}",
                                  text_color=color)
            if row.events or self.last.notice:
                self.alert.configure(text=self.last.notice or f"Último alerta · {row.events}")
            entries = (
                value(row.latency), value(stats.average), value(stats.loss, "%"), value(stats.jitter),
                format_bytes(traffic.download, "/s"), format_bytes(traffic.upload, "/s"),
                format_bytes(traffic.received), format_bytes(traffic.sent),
            )
            for label, metric in zip(self.cards.values(), entries):
                label.configure(text=metric)
            self.extremes.configure(text=f"Mín. {value(stats.minimum)}   ·   Máx. {value(stats.maximum)}")
        dark = self.settings.theme == "Escuro"
        surface = "#162438" if dark else "#edf3fa"
        foreground = "#cad9eb" if dark else "#253d5b"
        self.figure.set_facecolor(surface)
        rows = list(self.series)
        offsets = [(row.timestamp - rows[-1].timestamp) / 60 for row in rows]
        latency, traffic = self.axes
        for axis in self.axes:
            axis.clear()
            axis.set_facecolor(surface)
            axis.grid(axis="y", color="#6a84a4", alpha=.27)
            axis.tick_params(colors=foreground, labelsize=8)
            axis.yaxis.set_major_locator(MaxNLocator(4))
            for spine in axis.spines.values():
                spine.set_visible(False)
        latency.set_title("Latência (ms)", color=foreground, loc="left", fontsize=10)
        latency.plot(offsets, [row.latency for row in rows], color="#408ee0", linewidth=1.7)
        traffic.set_title("Tráfego da interface (KiB/s)", color=foreground, loc="left", fontsize=10)
        traffic.plot(offsets, [row.download / 1024 for row in rows], color="#408ee0", label="Download")
        traffic.plot(offsets, [row.upload / 1024 for row in rows], color="#29a58f", label="Upload")
        traffic.legend(loc="upper right", fontsize=8, labelcolor=foreground, frameon=False)
        traffic.set_xlabel("Minutos em relação à última amostra", color=foreground, fontsize=8)
        self.canvas.draw_idle()

    def table(self, columns: tuple[tuple[str, int], ...]) -> ttk.Treeview:
        frame = ctk.CTkFrame(self.body, fg_color="transparent")
        frame.pack(fill="both", expand=True, pady=(8, 0))
        dark = self.settings.theme == "Escuro"
        style = ttk.Style(self)
        style.theme_use("clam")
        background, foreground = ("#172539", "#dce9f8") if dark else ("#eef3f9", "#253d5b")
        style.configure("Treeview", background=background, fieldbackground=background,
                        foreground=foreground, rowheight=30)
        style.configure("Treeview.Heading", background=("#243a55" if dark else "#dce8f5"),
                        foreground=foreground)
        names = [name for name, _ in columns]
        table = ttk.Treeview(frame, columns=names, show="headings")
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        horizontal = ttk.Scrollbar(frame, orient="horizontal", command=table.xview)
        table.configure(yscrollcommand=scrollbar.set, xscrollcommand=horizontal.set)
        scrollbar.pack(side="right", fill="y")
        horizontal.pack(side="bottom", fill="x")
        table.pack(fill="both", expand=True)
        for name, width in columns:
            table.heading(name, text=name)
            table.column(name, width=width, minwidth=width)
        return table

    def interfaces(self) -> None:
        self.interface_table = self.table((("Interface", 160), ("Estado", 78), ("IPv4", 145),
                                           ("IPv6", 190), ("Gateway", 115), ("DNS", 120)))
        self.render_interfaces()
        details = ctk.CTkTextbox(self.body, height=112, wrap="word")
        details.pack(fill="x", pady=(10, 0))
        details.configure(state="disabled")

        def show_details(_event: object) -> None:
            selection = self.interface_table.selection()
            if selection:
                values = self.interface_table.item(selection[0], "values")
                details.configure(state="normal")
                details.delete("1.0", "end")
                details.insert("end", "\n".join(f"{name} · {field}" for name, field in
                               zip(("Interface", "Estado", "IPv4", "IPv6", "Gateway", "DNS"), values)))
                details.configure(state="disabled")

        self.interface_table.bind("<<TreeviewSelect>>", show_details)

    def render_interfaces(self) -> None:
        for item in self.last.interfaces if self.last else ():
            fields = (item.name, "Ativa" if item.up else "Inativa", ", ".join(item.ipv4) or "—",
                      ", ".join(item.ipv6) or "—", item.gateway or "—", ", ".join(item.dns) or "—")
            if self.interface_table.exists(item.name):
                self.interface_table.item(item.name, values=fields)
            else:
                self.interface_table.insert("", "end", iid=item.name, values=fields)
        names = {item.name for item in self.last.interfaces} if self.last else set()
        for key in self.interface_table.get_children():
            if key not in names:
                self.interface_table.delete(key)

    def history(self) -> None:
        filters = ctk.CTkFrame(self.body, fg_color="transparent")
        filters.pack(fill="x")
        self.period = tk.StringVar(value="Últimas 24 horas")
        ctk.CTkOptionMenu(filters, variable=self.period, values=["Últimas 24 horas", "Últimos 7 dias",
                          "Últimos 30 dias", "Personalizado"]).grid(row=0, column=0, padx=4, pady=4)
        self.history_interface = tk.StringVar(value="Todas")
        names = [item.name for item in self.last.interfaces] if self.last else []
        ctk.CTkComboBox(filters, variable=self.history_interface, values=["Todas", *names]).grid(
            row=0, column=1, padx=4)
        self.events_only = tk.BooleanVar()
        ctk.CTkCheckBox(filters, text="Somente eventos", variable=self.events_only).grid(
            row=0, column=2, padx=4)
        today = datetime.now().date()
        self.start_date = tk.StringVar(value=(today - timedelta(days=7)).strftime("%d/%m/%Y"))
        self.end_date = tk.StringVar(value=today.strftime("%d/%m/%Y"))
        for column, label, variable in ((0, "De (DD/MM/AAAA)", self.start_date),
                                        (1, "Até (DD/MM/AAAA)", self.end_date)):
            group = ctk.CTkFrame(filters, fg_color="transparent")
            group.grid(row=1, column=column, sticky="w", padx=4)
            ctk.CTkLabel(group, text=label).pack(anchor="w")
            ctk.CTkEntry(group, textvariable=variable).pack()
        buttons = ctk.CTkFrame(self.body, fg_color="transparent")
        buttons.pack(fill="x", pady=8)
        for label, action in (("Aplicar filtros", self.refresh_history), ("Exportar CSV", self.export),
                              ("Excluir histórico", self.clear_history)):
            ctk.CTkButton(buttons, text=label, command=action).pack(side="left", padx=(0, 8))
        self.history_summary = ctk.CTkLabel(self.body, text="", anchor="w")
        self.history_summary.pack(fill="x")
        self.history_table = self.table((("Data e hora", 136), ("Interface", 130), ("Latência", 74),
                                         ("Perda", 65), ("Download", 94), ("Upload", 94),
                                         ("Estado", 120), ("Eventos", 110)))
        self.refresh_history()

    def history_filter(self) -> tuple[float, float, str, bool]:
        duration = {"Últimas 24 horas": 1, "Últimos 7 dias": 7, "Últimos 30 dias": 30}
        if self.period.get() in duration:
            end = time.time()
            start = end - duration[self.period.get()] * 86400
        else:
            start = datetime.strptime(self.start_date.get(), "%d/%m/%Y").timestamp()
            end = (datetime.strptime(self.end_date.get(), "%d/%m/%Y") + timedelta(days=1)).timestamp()
            if start >= end:
                raise ValueError("O início do período deve preceder o fim.")
        interface = self.history_interface.get().strip()
        return start, end, "" if interface == "Todas" else interface, self.events_only.get()

    def refresh_history(self) -> None:
        try:
            filters = self.history_filter()
            rows = self.storage.history(*filters, limit=500)
            count, minimum, average, maximum = self.storage.summary(*filters)
        except (ValueError, OSError, sqlite3.Error) as error:
            messagebox.showerror("Histórico", str(error), parent=self)
            return
        self.history_table.delete(*self.history_table.get_children())
        for row in rows:
            date = datetime.fromtimestamp(row.timestamp).strftime("%d/%m/%Y %H:%M:%S")
            self.history_table.insert("", "end", values=(date, row.interface, value(row.latency),
                value(row.loss, "%"), format_bytes(row.download, "/s"), format_bytes(row.upload, "/s"),
                row.status, row.events))
        self.history_summary.configure(text=f"{count} medições · {len(rows)} na tabela   |   "
            f"Mín. {value(minimum)}   Média {value(average)}   Máx. {value(maximum)}")

    def export(self) -> None:
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                           filetypes=[("CSV", "*.csv")], initialfile="NetworkMonitor.csv")
        if path:
            try:
                export_csv(Path(path), self.storage.history(*self.history_filter()))
            except (ValueError, OSError, sqlite3.Error) as error:
                messagebox.showerror("Exportação", str(error), parent=self)
            else:
                messagebox.showinfo("Exportação", "CSV salvo.", parent=self)

    def clear_history(self) -> None:
        if messagebox.askyesno("Excluir histórico", "Excluir todas as medições e eventos locais?",
                               icon="warning", parent=self):
            try:
                self.storage.clear()
            except sqlite3.Error as error:
                messagebox.showerror("Histórico", str(error), parent=self)
            else:
                self.refresh_history()

    def preferences(self) -> None:
        form = ctk.CTkFrame(self.body)
        form.pack(fill="x")
        fields = (
            ("Destino ICMP", "destination"), ("Intervalo (segundos)", "interval"),
            ("Interface", "interface"), ("Latência elevada (ms)", "latency"),
            ("Limite de perda (%)", "loss"), ("Retenção (dias)", "retention"), ("Tema", "theme"),
        )
        self.inputs = {}
        for row, (label, key) in enumerate(fields):
            ctk.CTkLabel(form, text=label).grid(row=row, column=0, sticky="w", padx=16, pady=8)
            current = getattr(self.settings, key)
            var = tk.StringVar(value=str(current) or "Automática")
            self.inputs[key] = var
            if key == "interface":
                names = [item.name for item in self.last.interfaces] if self.last else []
                choices = list(dict.fromkeys(["Automática", *names]))
                if current and current not in choices:
                    choices.append(current)
                widget = ctk.CTkOptionMenu(form, variable=var, values=choices, width=235)
            elif key == "theme":
                widget = ctk.CTkOptionMenu(form, variable=var, values=["Escuro", "Claro"], width=235)
            else:
                widget = ctk.CTkEntry(form, textvariable=var, width=235)
            widget.grid(row=row, column=1, sticky="w", padx=16, pady=8)
        self.save_button = ctk.CTkButton(self.body, text="Salvar configurações", command=self.save)
        self.save_button.pack(anchor="w", pady=14)

    def save(self) -> None:
        data = {key: variable.get().strip() for key, variable in self.inputs.items()}
        try:
            updated = Settings(data["destination"], int(data["interval"]),
                               "" if data["interface"] == "Automática" else data["interface"],
                               int(data["latency"]), int(data["loss"]), int(data["retention"]),
                               data["theme"])
            updated.save(self.settings_path)
        except (ValueError, OSError) as error:
            messagebox.showerror("Configurações", str(error), parent=self)
            return
        self.switching = True
        self.save_button.configure(state="disabled", text="Aplicando…")
        if self.worker:
            self.worker.stop_event.set()
        self.finish_save(updated)

    def finish_save(self, updated: Settings) -> None:
        if self.closing:
            return
        if self.worker and self.worker.thread.is_alive():
            self.after(100, self.finish_save, updated)
            return
        self.settings = updated
        ctk.set_appearance_mode("dark" if updated.theme == "Escuro" else "light")
        if not self.demo:
            self.last = None
            self.series.clear()
            self.start()
        self.switching = False
        self.show("Painel")

    def poll(self) -> None:
        self.poll_id = None
        if self.closing:
            return
        dirty = False
        if self.worker and not self.switching:
            while True:
                try:
                    update = self.worker.updates.get_nowait()
                except Empty:
                    break
                if isinstance(update, str):
                    if self.page == "Painel":
                        self.alert.configure(text=update)
                    continue
                if self.last and update.row.interface != self.last.row.interface:
                    self.series.clear()
                self.last = update
                self.series.append(update.row)
                if update.row.events and self.page == "Painel":
                    self.alert.configure(text=f"Último alerta · {update.row.events}")
                dirty = True
        if dirty and self.page == "Painel":
            self.render_dashboard()
        if dirty and self.page == "Interfaces":
            self.render_interfaces()
        self.poll_id = self.after(150, self.poll)

    def close(self) -> None:
        self.closing = True
        if self.poll_id is not None:
            self.after_cancel(self.poll_id)
            self.poll_id = None
        if self.worker:
            self.worker.stop_event.set()
            if self.worker.thread.is_alive():
                self.after(80, self.close)
                return
        self.quit()

    def run(self) -> None:
        self.update()
        if not self.closing or (self.worker and self.worker.thread.is_alive()):
            self.mainloop()
        self.destroy()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Exibe dados fictícios em um banco temporário.")
    args = parser.parse_args()
    if args.demo:
        with tempfile.TemporaryDirectory(prefix="networkmonitor-demo-") as folder:
            App(Path(folder), demo=True).run()
    else:
        App(DATA_DIR).run()

