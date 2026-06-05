"""Desktop launcher for DengueInsight ETL + API + Dashboard."""

from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import BOTH, END, LEFT, RIGHT, TOP, X, Button, Frame, Label, Tk, messagebox
from tkinter.scrolledtext import ScrolledText


PROJECT_ROOT = Path(__file__).resolve().parent
MAIN_SCRIPT = PROJECT_ROOT / "main.py"
RUN_API_SCRIPT = PROJECT_ROOT / "run_api.py"
DB_PATH = PROJECT_ROOT / "dengue.db"
DEFAULT_DASHBOARD_URL = "http://127.0.0.1:5055"


class DengueInsightLauncher(Tk):
    """Simple GUI launcher for non-technical users."""

    def __init__(self) -> None:
        super().__init__()
        self.palette = {
            "bg": "#f4f7fb",
            "title": "#0b2e59",
            "text": "#2f4f6f",
            "button_primary": "#0d6efd",
            "button_success": "#198754",
            "button_neutral": "#6f42c1",
            "button_danger": "#000000",
            "button_text": "#ffffff",
            "log_bg": "#0d1117",
            "log_text": "#f8f9fa",
        }

        self.title("DengueInsight")
        self.geometry("900x620")
        self.minsize(860, 560)
        self.configure(bg=self.palette["bg"])

        self.pipeline_process: subprocess.Popen[str] | None = None
        self.api_process: subprocess.Popen[str] | None = None
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.dashboard_url = DEFAULT_DASHBOARD_URL
        self._api_autobrowser_done = False

        self._build_ui()
        self._refresh_buttons()
        self.after(120, self._drain_log_queue)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._log("Launcher iniciado.")

    def _build_ui(self) -> None:
        title = Label(
            self,
            text="DengueInsight",
            font=("Segoe UI", 24, "bold"),
            bg=self.palette["bg"],
            fg=self.palette["title"],
        )
        title.pack(side=TOP, anchor="w", padx=24, pady=(20, 2))

        desc = Label(
            self,
            text=(
                "Camada amigavel para preparar dados, iniciar API Flask e abrir o dashboard "
                "sem usar terminal."
            ),
            font=("Segoe UI", 11),
            bg=self.palette["bg"],
            fg=self.palette["text"],
        )
        desc.pack(side=TOP, anchor="w", padx=24, pady=(0, 14))

        button_row = Frame(self, bg=self.palette["bg"])
        button_row.pack(side=TOP, fill=X, padx=24, pady=(0, 12))

        self.btn_prepare = Button(
            button_row,
            text="Preparar dados",
            font=("Segoe UI", 10, "bold"),
            bg=self.palette["button_primary"],
            fg=self.palette["button_text"],
            activebackground="#0b5ed7",
            activeforeground=self.palette["button_text"],
            width=20,
            padx=10,
            pady=10,
            relief="flat",
            cursor="hand2",
            command=self._prepare_data_clicked,
        )
        self.btn_prepare.pack(side=LEFT, padx=(0, 10))

        self.btn_start_api = Button(
            button_row,
            text="Iniciar Dashboard",
            font=("Segoe UI", 10, "bold"),
            bg=self.palette["button_success"],
            fg=self.palette["button_text"],
            activebackground="#157347",
            activeforeground=self.palette["button_text"],
            width=20,
            padx=10,
            pady=10,
            relief="flat",
            cursor="hand2",
            command=self._start_api_clicked,
        )
        self.btn_start_api.pack(side=LEFT, padx=10)

        self.btn_open_browser = Button(
            button_row,
            text="Abrir Dashboard no navegador",
            font=("Segoe UI", 10, "bold"),
            bg=self.palette["button_neutral"],
            fg=self.palette["button_text"],
            activebackground="#5a32a3",
            activeforeground=self.palette["button_text"],
            width=25,
            padx=10,
            pady=10,
            relief="flat",
            cursor="hand2",
            command=self._open_dashboard_clicked,
        )
        self.btn_open_browser.pack(side=LEFT, padx=10)

        self.btn_stop_api = Button(
            button_row,
            text="Encerrar API",
            font=("Segoe UI", 10, "bold"),
            bg=self.palette["button_danger"],
            fg=self.palette["button_text"],
            activebackground="#1f1f1f",
            activeforeground=self.palette["button_text"],
            width=16,
            padx=10,
            pady=10,
            relief="flat",
            cursor="hand2",
            command=self._stop_api_clicked,
        )
        self.btn_stop_api.pack(side=RIGHT, padx=(10, 0))

        status_frame = Frame(self, bg=self.palette["bg"])
        status_frame.pack(side=TOP, fill=BOTH, expand=True, padx=24, pady=(0, 22))

        status_title = Label(
            status_frame,
            text="Logs e status",
            font=("Segoe UI", 12, "bold"),
            bg=self.palette["bg"],
            fg="#1f2d3d",
        )
        status_title.pack(side=TOP, anchor="w", pady=(0, 8))

        self.log_box = ScrolledText(
            status_frame,
            wrap="word",
            font=("Consolas", 10),
            bg=self.palette["log_bg"],
            fg=self.palette["log_text"],
            insertbackground=self.palette["log_text"],
            relief="flat",
            padx=10,
            pady=10,
        )
        self.log_box.pack(side=TOP, fill=BOTH, expand=True)
        self.log_box.configure(state="disabled")

    def _log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        entry = f"[{timestamp}] {message}\n"
        self.log_box.configure(state="normal")
        self.log_box.insert(END, entry)
        self.log_box.see(END)
        self.log_box.configure(state="disabled")

    def _queue_log(self, message: str) -> None:
        self.log_queue.put(message)

    def _drain_log_queue(self) -> None:
        while True:
            try:
                message = self.log_queue.get_nowait()
            except queue.Empty:
                break
            self._log(message)
        self.after(120, self._drain_log_queue)

    def _is_pipeline_running(self) -> bool:
        return self.pipeline_process is not None and self.pipeline_process.poll() is None

    def _is_api_running(self) -> bool:
        return self.api_process is not None and self.api_process.poll() is None

    def _refresh_buttons(self) -> None:
        pipeline_running = self._is_pipeline_running()
        api_running = self._is_api_running()

        self.btn_prepare.configure(state="disabled" if pipeline_running else "normal")
        self.btn_start_api.configure(state="disabled" if api_running else "normal")
        self.btn_open_browser.configure(state="normal" if api_running else "disabled")
        self.btn_stop_api.configure(state="normal" if api_running else "disabled")

    def _get_script_command(self, script_path: Path) -> list[str]:
        if getattr(sys, "frozen", False):
            py_exe = shutil.which("python")
            if py_exe:
                return [py_exe, str(script_path)]

            py_launcher = shutil.which("py")
            if py_launcher:
                return [py_launcher, "-3", str(script_path)]

            raise RuntimeError(
                "Nao foi encontrado Python no PATH. Instale Python para executar ETL/API via launcher.exe."
            )

        return [sys.executable, str(script_path)]

    def _start_subprocess(self, kind: str, script_path: Path) -> subprocess.Popen[str]:
        command = self._get_script_command(script_path)
        creation_flags = 0
        if os.name == "nt":
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        process = subprocess.Popen(
            command,
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=creation_flags,
        )

        if kind == "pipeline":
            self.pipeline_process = process
        else:
            self.api_process = process

        threading.Thread(
            target=self._stream_process_output,
            args=(kind, process),
            daemon=True,
        ).start()
        threading.Thread(
            target=self._watch_process_end,
            args=(kind, process),
            daemon=True,
        ).start()
        self._refresh_buttons()
        return process

    def _stream_process_output(self, kind: str, process: subprocess.Popen[str]) -> None:
        assert process.stdout is not None
        prefix = "ETL" if kind == "pipeline" else "API"
        for raw_line in process.stdout:
            line = raw_line.rstrip()
            if not line:
                continue
            if kind == "api":
                match = re.search(r"(http://127\.0\.0\.1:\d+)", line)
                if match:
                    self.dashboard_url = match.group(1)
            self._queue_log(f"[{prefix}] {line}")

    def _watch_process_end(self, kind: str, process: subprocess.Popen[str]) -> None:
        code = process.wait()
        self.after(0, self._handle_process_end, kind, process, code)

    def _handle_process_end(self, kind: str, process: subprocess.Popen[str], code: int) -> None:
        if kind == "pipeline" and self.pipeline_process is process:
            self.pipeline_process = None
            self._log(f"Pipeline finalizado com codigo {code}.")
        elif kind == "api" and self.api_process is process:
            self.api_process = None
            self._api_autobrowser_done = False
            self._log(f"API finalizada com codigo {code}.")
        self._refresh_buttons()

    def _prepare_data_clicked(self) -> None:
        if self._is_pipeline_running():
            messagebox.showinfo("Pipeline em andamento", "O pipeline ja esta em execucao.")
            return

        if self._is_api_running():
            should_continue = messagebox.askyesno(
                "API em execucao",
                "A API esta em execucao. Deseja continuar mesmo assim?",
            )
            if not should_continue:
                return

        proceed = messagebox.askyesno(
            "Preparar dados",
            "A preparacao de dados pode demorar bastante (milhoes de registros).\nDeseja continuar?",
        )
        if not proceed:
            self._log("Preparacao de dados cancelada pelo usuario.")
            return

        if DB_PATH.exists():
            decision = messagebox.askyesnocancel(
                "Banco ja existe",
                "O arquivo dengue.db ja existe.\n\n"
                "Sim: recriar os dados agora.\n"
                "Nao: pular preparacao e apenas iniciar dashboard.\n"
                "Cancelar: interromper acao.",
            )
            if decision is None:
                self._log("Acao cancelada.")
                return
            if decision is False:
                self._log("Recriacao de dados ignorada pelo usuario.")
                if not self._is_api_running():
                    start_now = messagebox.askyesno(
                        "Iniciar Dashboard",
                        "Deseja iniciar o dashboard agora?",
                    )
                    if start_now:
                        self._start_api_clicked()
                return

        self._log("Iniciando pipeline de dados (main.py)...")
        try:
            self._start_subprocess("pipeline", MAIN_SCRIPT)
        except Exception as exc:  # noqa: BLE001
            self._log(f"Falha ao iniciar pipeline: {exc}")
            messagebox.showerror("Erro", f"Nao foi possivel iniciar o pipeline.\n{exc}")

    def _wait_api_ready_and_open(self, process: subprocess.Popen[str]) -> None:
        self._queue_log("Aguardando API ficar disponivel...")
        health_url = f"{self.dashboard_url}/api/health"

        for _ in range(60):
            if process.poll() is not None:
                return
            try:
                with urllib.request.urlopen(health_url, timeout=2) as response:
                    if response.status == 200:
                        if not self._api_autobrowser_done:
                            self._api_autobrowser_done = True
                            self.after(0, self._open_dashboard_clicked, False)
                        return
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                time.sleep(1)

        self._queue_log("API iniciou, mas o health check nao respondeu dentro do tempo esperado.")

    def _start_api_clicked(self) -> None:
        if self._is_api_running():
            self._log("API ja esta em execucao.")
            return

        if self._is_pipeline_running():
            run_anyway = messagebox.askyesno(
                "Pipeline em execucao",
                "O pipeline ainda esta rodando. Deseja iniciar a API mesmo assim?",
            )
            if not run_anyway:
                return

        self._log("Iniciando API/dashboard (run_api.py)...")
        try:
            process = self._start_subprocess("api", RUN_API_SCRIPT)
        except Exception as exc:  # noqa: BLE001
            self._log(f"Falha ao iniciar API: {exc}")
            messagebox.showerror("Erro", f"Nao foi possivel iniciar a API.\n{exc}")
            return

        threading.Thread(
            target=self._wait_api_ready_and_open,
            args=(process,),
            daemon=True,
        ).start()

    def _open_dashboard_clicked(self, manual: bool = True) -> None:
        if manual and not self._is_api_running():
            messagebox.showinfo("API desligada", "Inicie a API antes de abrir o dashboard.")
            return

        webbrowser.open(self.dashboard_url)
        self._log(f"Dashboard aberto em {self.dashboard_url}")

    def _stop_api_clicked(self) -> None:
        if not self._is_api_running() or self.api_process is None:
            self._log("API ja estava parada.")
            self._refresh_buttons()
            return

        self._log("Encerrando API...")
        self.api_process.terminate()
        try:
            self.api_process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            self._log("API nao encerrou a tempo. Forcando finalizacao...")
            self.api_process.kill()
            self.api_process.wait(timeout=5)

        self.api_process = None
        self._api_autobrowser_done = False
        self._refresh_buttons()
        self._log("API encerrada.")

    def _on_close(self) -> None:
        if self._is_pipeline_running():
            confirm = messagebox.askyesno(
                "Pipeline em execucao",
                "O pipeline ainda esta executando. Deseja fechar mesmo assim?",
            )
            if not confirm:
                return

        if self._is_api_running():
            self._stop_api_clicked()

        self.destroy()


def main() -> None:
    """Launch the desktop UI."""
    app = DengueInsightLauncher()
    app.mainloop()


if __name__ == "__main__":
    main()
