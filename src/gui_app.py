"""
Modern Desktop Studio for ESP32 Battery Square-Wave Current Pulse & EIS Parameterization.

Designed for both engineering lab use and live demonstrations:
- Tab 1 (Control & Measure): Serial detection, live OCV check, R_ref selector,
  real-time interactive I(t)/V(t) square-wave protocol waveform diagram, and live telemetry log.
- Tab 2 (Results & Interpretation): Plain-English diagnostic summary banner,
  8 self-explanatory Randles / 2-RC / EIS / DRT metric cards, run history, and 4-panel plot viewer.
- Tab 3 (Visual Guide & Wiring): Drawn 3-wire breadboard schematic, input parameter
  selection rules with 1-click presets, and physical parameter interpretation guide.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import serial
import serial.tools.list_ports
from PIL import Image, ImageTk

from src.acquire_pulse import auto_detect_esp32_port, trigger_and_acquire_esp32
from src.calibrate_model import fit_calibration_and_ml
from src.extract_parameters import BatteryParameters, extract_randles_parameters, save_all_run_outputs
from src.simulate_and_verify import generate_synthetic_pulse_df, run_verification_suite

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.json"
RUNS_DIR = PROJECT_ROOT / "data" / "runs"
VERIF_DIR = PROJECT_ROOT / "results" / "verification"
CAL_DIR = PROJECT_ROOT / "results" / "calibration"

THEMES: Dict[str, Dict[str, str]] = {
    "dark": {
        "bg_app": "#0B1120",
        "bg_header": "#111827",
        "bg_card": "#172033",
        "bg_card_alt": "#1E293B",
        "bg_input": "#090E1A",
        "bg_diag": "#0F1F38",
        "border_subtle": "#2B3952",
        "border_diag": "#0284C7",
        "fg_primary": "#F8FAFC",
        "fg_secondary": "#CBD5E1",
        "fg_muted": "#94A3B8",
        "accent_blue": "#38BDF8",
        "accent_blue_deep": "#0284C7",
        "accent_blue_hover": "#0369A1",
        "accent_green": "#22C55E",
        "accent_green_deep": "#16A34A",
        "fg_on_green": "#032010",
        "fg_on_accent": "#FFFFFF",
        "accent_amber": "#F59E0B",
        "accent_red": "#EF4444",
        "accent_purple": "#A78BFA",
        "phase_bg0": "#0D1628",
        "phase_bg1": "#122620",
        "phase_bg2": "#16142B",
        "wire_esp": "#162238",
        "wire_res": "#241E38",
        "wire_bat": "#122721",
        "node_outline": "#FFFFFF",
        "toggle_label": "☀ Light Mode",
    },
    "light": {
        "bg_app": "#F1F5F9",
        "bg_header": "#FFFFFF",
        "bg_card": "#FFFFFF",
        "bg_card_alt": "#E2E8F0",
        "bg_input": "#F8FAFC",
        "bg_diag": "#EFF6FF",
        "border_subtle": "#CBD5E1",
        "border_diag": "#38BDF8",
        "fg_primary": "#0F172A",
        "fg_secondary": "#334155",
        "fg_muted": "#64748B",
        "accent_blue": "#0284C7",
        "accent_blue_deep": "#0369A1",
        "accent_blue_hover": "#075985",
        "accent_green": "#16A34A",
        "accent_green_deep": "#15803D",
        "fg_on_green": "#FFFFFF",
        "fg_on_accent": "#FFFFFF",
        "accent_amber": "#D97706",
        "accent_red": "#DC2626",
        "accent_purple": "#7C3AED",
        "phase_bg0": "#F1F5F9",
        "phase_bg1": "#DCFCE7",
        "phase_bg2": "#F3E8FF",
        "wire_esp": "#E0F2FE",
        "wire_res": "#EDE9FE",
        "wire_bat": "#DCFCE7",
        "node_outline": "#0F172A",
        "toggle_label": "☾ Dark Mode",
    },
}


def load_config() -> Dict[str, Any]:
    """Load hardware, protocol, and UI defaults from config.json."""
    default_cfg: Dict[str, Any] = {
        "hardware": {"r_ref_ohm": 470.0},
        "protocol": {"ocv_hold_sec": 2.0, "pulse_duration_sec": 1.0, "relax_sec": 5.0, "sample_rate_hz": 1000},
        "serial": {"port": "AUTO", "baud_rate": 921600, "timeout_sec": 15.0},
        "paths": {"runs_dir": "data/runs"},
        "ui": {"theme": "dark"},
    }
    if not CONFIG_PATH.exists():
        return default_cfg
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        for k, v in default_cfg.items():
            if k not in loaded or not isinstance(loaded[k], dict):
                loaded[k] = v
            else:
                for sk, sv in v.items():
                    loaded[k].setdefault(sk, sv)
        return loaded
    except Exception:
        return default_cfg


def save_r_ref_to_config(r_ref_ohm: float) -> None:
    """Persist the chosen reference resistor value into config.json."""
    cfg = load_config()
    cfg.setdefault("hardware", {})["r_ref_ohm"] = round(float(r_ref_ohm), 3)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def save_theme_to_config(theme_name: str) -> None:
    """Persist UI color theme ('dark' or 'light') into config.json."""
    cfg = load_config()
    cfg.setdefault("ui", {})["theme"] = "light" if theme_name == "light" else "dark"
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


class BatteryPulseGUI:
    """Main desktop application controller."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("ESP32 Battery Pulse & EIS Parameterization Studio")
        self.root.geometry("1280x860")
        self.root.minsize(1080, 740)
        self.cfg = load_config()
        saved_theme = str(self.cfg.get("ui", {}).get("theme", "dark")).lower()
        self.theme_name = "light" if saved_theme == "light" else "dark"
        self._p = THEMES[self.theme_name]
        self.root.configure(bg=self._p["bg_app"])

        self.ui_queue: "queue.Queue[Tuple[str, Any]]" = queue.Queue()
        self.log_history: List[str] = []
        self.is_busy = False
        self.port_map: Dict[str, str] = {"AUTO (Auto-Detect ESP32)": "AUTO"}
        self.run_map: Dict[str, Path] = {}
        self.current_run_dir: Optional[Path] = None
        self.current_plot_path: Optional[Path] = None
        self.current_json_path: Optional[Path] = None
        self._pil_image: Optional[Image.Image] = None
        self._tk_image: Optional[ImageTk.PhotoImage] = None
        self._cal_pil_image: Optional[Image.Image] = None
        self._cal_tk_image: Optional[ImageTk.PhotoImage] = None
        self.current_cal_plot_path: Optional[Path] = None
        self.latest_cal_coeffs: Optional[Tuple[float, float, float]] = None
        self.proto_canvas: Optional[tk.Canvas] = None
        self.wiring_canvas: Optional[tk.Canvas] = None

        self._configure_styles()
        self._build_variables()
        self._build_layout()
        self.scan_ports(silent=True)
        self.refresh_runs_list(select_latest=True)
        self.refresh_system_health()
        self._load_existing_calibration()
        self._draw_protocol_canvas()
        self.root.after(100, self._poll_ui_queue)

    # ------------------------------------------------------------------
    # Styling & State Variables
    # ------------------------------------------------------------------
    def _configure_styles(self) -> None:
        p = self._p
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("TFrame", background=p["bg_app"])
        style.configure("Card.TFrame", background=p["bg_card"], relief="flat")
        style.configure("TLabel", background=p["bg_card"], foreground=p["fg_primary"], font=("Segoe UI", 10))
        style.configure("AppTitle.TLabel", background=p["bg_header"], foreground=p["fg_primary"], font=("Segoe UI", 15, "bold"))
        style.configure("AppSub.TLabel", background=p["bg_header"], foreground=p["fg_muted"], font=("Segoe UI", 9))
        style.configure("CardTitle.TLabel", background=p["bg_card"], foreground=p["accent_blue"], font=("Segoe UI", 11, "bold"))
        style.configure("CardSub.TLabel", background=p["bg_card"], foreground=p["fg_muted"], font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background=p["bg_card"], foreground=p["fg_muted"], font=("Segoe UI", 9))
        style.configure("MetricTitle.TLabel", background=p["bg_input"], foreground=p["fg_muted"], font=("Segoe UI", 8, "bold"))
        style.configure("MetricVal.TLabel", background=p["bg_input"], foreground=p["fg_primary"], font=("Segoe UI", 13, "bold"))
        style.configure("MetricSub.TLabel", background=p["bg_input"], foreground=p["accent_blue"], font=("Segoe UI", 8))
        style.configure("MetricExplain.TLabel", background=p["bg_input"], foreground=p["fg_muted"], font=("Segoe UI", 8))

        style.configure("TNotebook", background=p["bg_app"], borderwidth=0, tabmargins=(0, 6, 0, 0))
        style.configure(
            "TNotebook.Tab",
            background=p["bg_card"],
            foreground=p["fg_muted"],
            padding=(18, 9),
            font=("Segoe UI", 10, "bold"),
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", p["accent_blue_deep"]), ("active", p["bg_card_alt"])],
            foreground=[("selected", p["tab_sel_fg"] if "tab_sel_fg" in p else "#FFFFFF"), ("active", p["fg_primary"])],
        )

        style.configure(
            "TCombobox",
            fieldbackground=p["bg_input"],
            background=p["bg_card_alt"],
            foreground=p["fg_primary"],
            arrowcolor=p["fg_primary"],
            bordercolor=p["border_subtle"],
            padding=4,
        )
        style.map("TCombobox", fieldbackground=[("readonly", p["bg_input"])], foreground=[("readonly", p["fg_primary"])])

        style.configure(
            "TCheckbutton",
            background=p["bg_card"],
            foreground=p["fg_secondary"],
            font=("Segoe UI", 9),
        )
        style.map("TCheckbutton", background=[("active", p["bg_card"])])

        style.configure(
            "Blue.Horizontal.TProgressbar",
            troughcolor=p["bg_input"],
            background=p["accent_blue"],
            bordercolor=p["border_subtle"],
            lightcolor=p["accent_blue"],
            darkcolor=p["accent_blue_deep"],
        )

    def set_theme(self, mode: str, persist: bool = True) -> None:
        """Switch UI palette between 'dark' and 'light' without losing current state."""
        new_mode = "light" if mode == "light" else "dark"
        if new_mode == self.theme_name:
            return
        try:
            active_tab = self.notebook.index("current")
        except Exception:
            active_tab = 0

        self.theme_name = new_mode
        self._p = THEMES[new_mode]
        if persist:
            save_theme_to_config(new_mode)

        for child in list(self.root.winfo_children()):
            child.destroy()

        self.root.configure(bg=self._p["bg_app"])
        self._configure_styles()
        self._build_layout()
        self.scan_ports(silent=True)
        self.refresh_runs_list(select_run_dir=self.current_run_dir, select_latest=self.current_run_dir is None)
        self.refresh_system_health()
        if self._cal_pil_image is not None:
            self._render_cal_plot_preview()
        else:
            self._load_existing_calibration()

        if self.log_history:
            self.txt_log.configure(state="normal")
            self.txt_log.insert("end", "\n".join(self.log_history) + "\n")
            self.txt_log.see("end")
            self.txt_log.configure(state="disabled")

        self._draw_protocol_canvas()
        self._draw_wiring_diagram()
        try:
            self.notebook.select(active_tab)
        except Exception:
            pass
        if self.is_busy:
            self._set_busy(True)

    def toggle_theme(self) -> None:
        self.set_theme("light" if self.theme_name == "dark" else "dark")

    def _build_variables(self) -> None:
        hw = self.cfg.get("hardware", {})
        proto = self.cfg.get("protocol", {})
        ser_cfg = self.cfg.get("serial", {})

        self.var_port = tk.StringVar(value="AUTO (Auto-Detect ESP32)")
        self.var_baud = tk.StringVar(value=str(ser_cfg.get("baud_rate", 921600)))
        self.var_r_ref = tk.StringVar(value=str(hw.get("r_ref_ohm", 470.0)))
        self.var_r_ref_hint = tk.StringVar(value="Coin-cell sweet spot (~6.6 mA @ 3.1V) — clear RC drop on 12-bit ADC")
        self.var_temp_c = tk.StringVar(value="")
        self.var_soc_pct = tk.StringVar(value="")

        self.var_ocv_s = tk.StringVar(value=str(proto.get("ocv_hold_sec", 2.0)))
        self.var_pulse_s = tk.StringVar(value=str(proto.get("pulse_duration_sec", 1.0)))
        self.var_relax_s = tk.StringVar(value=str(proto.get("relax_sec", 5.0)))
        self.var_rate_hz = tk.StringVar(value=str(proto.get("sample_rate_hz", 1000)))

        self.var_auto_switch = tk.BooleanVar(value=True)
        self.var_save_cfg = tk.BooleanVar(value=True)

        self.var_ocv_live = tk.StringVar(value="OCV Probe: Not checked yet")
        self.var_phase_status = tk.StringVar(value="Ready. Connect ESP32 or click 'Simulate Pulse' to test the workflow.")
        self.var_progress = tk.DoubleVar(value=0.0)
        self.var_run_select = tk.StringVar(value="")
        self.var_run_meta = tk.StringVar(value="No measurement loaded yet.")
        self.var_diag_summary = tk.StringVar(
            value="Run a pulse measurement or simulation to generate a plain-English electrochemical diagnosis."
        )
        self.var_budget_hint = tk.StringVar(value="ESP32 RAM Buffer: ~8,200 / 10,000 samples (8.0s total — OK)")
        self.var_sys_python = tk.StringVar(value="Checking...")
        self.var_sys_libs = tk.StringVar(value="Checking...")
        self.var_sys_fw = tk.StringVar(value="Checking...")
        self.var_sys_ports = tk.StringVar(value="Checking...")
        self.var_cal_eq = tk.StringVar(value="No calibration fit loaded yet.")
        self.var_cal_scores = tk.StringVar(value="Run offline sweep or fit recorded runs to generate T/SoH models.")
        self.var_cal_cmd = tk.StringVar(value="ESP32 Command: CAL <c2> <c1> <c0>")

        self.var_r_ref.trace_add("write", lambda *_: self._on_param_edited())
        for v in (self.var_ocv_s, self.var_pulse_s, self.var_relax_s, self.var_rate_hz):
            v.trace_add("write", lambda *_: self._on_param_edited())

    def _on_param_edited(self) -> None:
        self._update_r_ref_hint()
        self._update_budget_hint()
        self._draw_protocol_canvas()

    def _update_r_ref_hint(self) -> None:
        try:
            r = float(self.var_r_ref.get().strip())
            if r <= 0:
                self.var_r_ref_hint.set("Warning: R_ref must be positive (> 0 Ohm).")
            elif r < 90:
                self.var_r_ref_hint.set(
                    f"High current (~{3.1 / r * 1000:.1f} mA @ 3.1V). Verify GPIO 25 stays <= 40 mA max!"
                )
            elif r <= 180:
                self.var_r_ref_hint.set(
                    f"AA / AAA Alkaline or NiMH preset (~{1.5 / r * 1000:.1f} mA @ 1.5V) — resolves low R_int."
                )
            elif r <= 560:
                self.var_r_ref_hint.set(
                    f"Coin-cell sweet spot (~{3.1 / r * 1000:.1f} mA @ 3.1V) — clear RC drop on 12-bit ADC."
                )
            else:
                self.var_r_ref_hint.set(
                    f"Gentle load (~{3.1 / r * 1000:.1f} mA @ 3.1V) — ideal for high-resistance / aged cells."
                )
        except ValueError:
            self.var_r_ref_hint.set("Enter a numeric resistance in Ohms (e.g., 470).")

    def _update_budget_hint(self) -> None:
        try:
            total_s = float(self.var_ocv_s.get()) + float(self.var_pulse_s.get()) + float(self.var_relax_s.get())
            rate = int(float(self.var_rate_hz.get()))
            est = int(round(total_s * rate)) + 200  # +200 for 5 ms 40 kHz edge burst
            if total_s <= 0 or rate <= 0:
                self.var_budget_hint.set("Durations and Sample Rate must be > 0.")
            elif est > 10000:
                self.var_budget_hint.set(
                    f"Warning: ~{est:,} samples exceeds ESP32 10,000 RAM limit! Lower Sample Rate (e.g. 500 Hz) or duration."
                )
            else:
                self.var_budget_hint.set(f"ESP32 RAM Buffer: ~{est:,} / 10,000 samples ({total_s:.1f}s total — OK)")
        except ValueError:
            self.var_budget_hint.set("Enter numeric durations (s) and sample rate (Hz).")

    # ------------------------------------------------------------------
    # Reusable Modern UI Primitives
    # ------------------------------------------------------------------
    def _make_card(
        self, parent: tk.Widget, title: str, subtitle: Optional[str] = None, accent: Optional[str] = None
    ) -> Tuple[tk.Frame, tk.Frame]:
        p = self._p
        accent_clr = accent or p["accent_blue"]
        outer = tk.Frame(parent, bg=p["border_subtle"], padx=1, pady=1)
        inner = tk.Frame(outer, bg=p["bg_card"], padx=14, pady=11)
        inner.pack(fill="both", expand=True)

        hdr = tk.Frame(inner, bg=p["bg_card"])
        hdr.pack(fill="x", pady=(0, 8))
        bar = tk.Frame(hdr, bg=accent_clr, width=3, height=16)
        bar.pack(side="left", padx=(0, 8), fill="y")
        title_col = tk.Frame(hdr, bg=p["bg_card"])
        title_col.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_col, text=title, bg=p["bg_card"], fg=p["fg_primary"], font=("Segoe UI", 11, "bold")
        ).pack(anchor="w")
        if subtitle:
            tk.Label(
                title_col, text=subtitle, bg=p["bg_card"], fg=p["fg_muted"], font=("Segoe UI", 9)
            ).pack(anchor="w")

        return outer, inner

    def _make_entry(self, parent: tk.Widget, var: tk.StringVar, width: int = 14, font_size: int = 10) -> tk.Entry:
        p = self._p
        return tk.Entry(
            parent,
            textvariable=var,
            width=width,
            bg=p["bg_input"],
            fg=p["fg_primary"],
            insertbackground=p["fg_primary"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=p["border_subtle"],
            highlightcolor=p["accent_blue"],
            font=("Consolas", font_size, "bold" if font_size >= 12 else "normal"),
        )

    def _make_btn(
        self,
        parent: tk.Widget,
        text: str,
        cmd: Any,
        bg: Optional[str] = None,
        hover_bg: Optional[str] = None,
        fg: Optional[str] = None,
        font: Tuple[Any, ...] = ("Segoe UI", 9, "bold"),
        padx: int = 12,
        pady: int = 6,
    ) -> tk.Button:
        p = self._p
        bg_clr = bg or p["bg_card_alt"]
        hover_clr = hover_bg or (p["accent_blue_hover"] if bg_clr == p["accent_blue_deep"] else p["border_subtle"])
        fg_clr = fg or (p["fg_on_accent"] if bg_clr in (p["accent_blue_deep"], p["accent_green_deep"]) else p["fg_primary"])
        btn = tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=bg_clr,
            fg=fg_clr,
            activebackground=hover_clr,
            activeforeground=fg_clr,
            relief="flat",
            cursor="hand2",
            font=font,
            padx=padx,
            pady=pady,
            bd=0,
        )
        btn.bind("<Enter>", lambda _e: btn.configure(bg=hover_clr) if str(btn["state"]) == "normal" else None)
        btn.bind("<Leave>", lambda _e: btn.configure(bg=bg_clr))
        return btn

    # ------------------------------------------------------------------
    # Top-Level Layout
    # ------------------------------------------------------------------
    def _build_layout(self) -> None:
        p = self._p
        header = tk.Frame(self.root, bg=p["bg_header"], padx=20, pady=12)
        header.pack(fill="x")
        tk.Frame(self.root, bg=p["border_subtle"], height=1).pack(fill="x")

        title_box = tk.Frame(header, bg=p["bg_header"])
        title_box.pack(side="left", fill="x", expand=True)
        ttk.Label(title_box, text="ESP32 Battery Pulse & EIS Studio", style="AppTitle.TLabel").pack(anchor="w")
        ttk.Label(
            title_box,
            text="3-Wire Square-Wave Load Modulation (GPIO 25 + GPIO 34)  |  1-RC / 2-RC / FFT EIS / DRT Diagnostics",
            style="AppSub.TLabel",
        ).pack(anchor="w", pady=(2, 0))

        right_hdr = tk.Frame(header, bg=p["bg_header"])
        right_hdr.pack(side="right")

        self.btn_theme_toggle = self._make_btn(
            right_hdr,
            p["toggle_label"],
            self.toggle_theme,
            bg=p["bg_card_alt"],
            hover_bg=p["border_subtle"],
            fg=p["fg_primary"],
            font=("Segoe UI", 9, "bold"),
            padx=11,
            pady=5,
        )
        self.btn_theme_toggle.pack(side="left", padx=(0, 8))

        self._make_btn(
            right_hdr,
            "? Wiring & Guide",
            lambda: self.notebook.select(self.tab_guide),
            bg=p["bg_card_alt"],
            hover_bg=p["border_subtle"],
            fg=p["accent_blue"],
            font=("Segoe UI", 9, "bold"),
            padx=11,
            pady=5,
        ).pack(side="left", padx=(0, 10))

        self.lbl_conn_badge = tk.Label(
            right_hdr,
            text="● READY",
            bg=p["bg_card"],
            fg=p["accent_green"],
            font=("Segoe UI", 9, "bold"),
            padx=13,
            pady=6,
            relief="flat",
            highlightthickness=1,
            highlightbackground=p["border_subtle"],
        )
        self.lbl_conn_badge.pack(side="left")

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=16, pady=(4, 14))

        self.tab_control = tk.Frame(self.notebook, bg=p["bg_app"])
        self.tab_results = tk.Frame(self.notebook, bg=p["bg_app"])
        self.tab_system = tk.Frame(self.notebook, bg=p["bg_app"])
        self.tab_guide = tk.Frame(self.notebook, bg=p["bg_app"])
        self.notebook.add(self.tab_control, text="  1. Control & Measure  ")
        self.notebook.add(self.tab_results, text="  2. Results & Interpretation  ")
        self.notebook.add(self.tab_system, text="  3. Calibration & System  ")
        self.notebook.add(self.tab_guide, text="  4. Visual Guide & Wiring  ")

        self._build_control_tab()
        self._build_results_tab()
        self._build_system_tab()
        self._build_guide_tab()

    # ------------------------------------------------------------------
    # Tab 1: Control & Measure
    # ------------------------------------------------------------------
    def _build_control_tab(self) -> None:
        p = self._p
        container = tk.Frame(self.tab_control, bg=p["bg_app"], pady=10)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=5, uniform="col")
        container.columnconfigure(1, weight=6, uniform="col")
        container.rowconfigure(0, weight=1)

        left_col = tk.Frame(container, bg=p["bg_app"])
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        right_col = tk.Frame(container, bg=p["bg_app"])
        right_col.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        # --- Card 1: Hardware / COM Port ---
        c_hw_out, c_hw = self._make_card(
            left_col,
            "1. ESP32 Hardware Link",
            "Auto-detect USB-UART bridge, check resting voltage (OCV), or upload firmware",
            accent=p["accent_blue"],
        )
        c_hw_out.pack(fill="x", pady=(0, 9))

        row_port = tk.Frame(c_hw, bg=p["bg_card"])
        row_port.pack(fill="x", pady=(0, 8))
        ttk.Label(row_port, text="COM Port:").pack(side="left")
        self.cmb_port = ttk.Combobox(row_port, textvariable=self.var_port, state="readonly", width=32)
        self.cmb_port.pack(side="left", padx=8, fill="x", expand=True)
        self._make_btn(row_port, "Scan", lambda: self.scan_ports(silent=False), bg=p["bg_card_alt"]).pack(side="left")

        row_hw_btns = tk.Frame(c_hw, bg=p["bg_card"])
        row_hw_btns.pack(fill="x")
        self._make_btn(
            row_hw_btns, "Check OCV / Ping", self.on_check_ocv, bg=p["accent_blue_deep"], hover_bg=p["accent_blue_hover"], fg=p["fg_on_accent"]
        ).pack(side="left", padx=(0, 8))
        self._make_btn(row_hw_btns, "Flash Firmware", self.on_flash_firmware, bg=p["bg_card_alt"]).pack(side="left")
        tk.Label(
            row_hw_btns, textvariable=self.var_ocv_live, bg=p["bg_card"], fg=p["accent_blue"], font=("Consolas", 9, "bold")
        ).pack(side="right")

        # --- Card 2: Reference Resistor & Cell Conditions ---
        c_ref_out, c_ref = self._make_card(
            left_col,
            "2. Reference Resistor (R_ref) & Cell Info",
            "Sets pulse load current I = V / R_ref (keep <= 40 mA on ESP32 GPIO 25, cell <= 3.3V)",
            accent=p["accent_green"],
        )
        c_ref_out.pack(fill="x", pady=(0, 9))

        row_rref = tk.Frame(c_ref, bg=p["bg_card"])
        row_rref.pack(fill="x", pady=(0, 5))
        ttk.Label(row_rref, text="R_ref (Ohms):", font=("Segoe UI", 10, "bold")).pack(side="left")
        self.ent_r_ref = self._make_entry(row_rref, self.var_r_ref, width=10, font_size=13)
        self.ent_r_ref.pack(side="left", padx=10, ipady=3)
        ttk.Checkbutton(row_rref, text="Save as default", variable=self.var_save_cfg).pack(side="left")

        tk.Label(
            c_ref, textvariable=self.var_r_ref_hint, bg=p["bg_card"], fg=p["fg_secondary"], font=("Segoe UI", 9), anchor="w"
        ).pack(fill="x", pady=(0, 7))

        row_presets = tk.Frame(c_ref, bg=p["bg_card"])
        row_presets.pack(fill="x", pady=(0, 8))
        ttk.Label(row_presets, text="Presets:", style="Muted.TLabel").pack(side="left", padx=(0, 6))
        for val, label in [("100", "100Ω AA"), ("220", "220Ω Coin"), ("330", "330Ω"), ("470", "470Ω CR2032"), ("990", "990Ω")]:
            self._make_btn(
                row_presets,
                label,
                lambda v=val: self.var_r_ref.set(v),
                bg=p["bg_input"],
                hover_bg=p["bg_card_alt"],
                fg=p["accent_blue"],
                font=("Segoe UI", 8, "bold"),
                padx=8,
                pady=3,
            ).pack(side="left", padx=2)

        row_meta = tk.Frame(c_ref, bg=p["bg_card"])
        row_meta.pack(fill="x")
        ttk.Label(row_meta, text="Temperature (°C, opt):").pack(side="left")
        self._make_entry(row_meta, self.var_temp_c, width=7).pack(side="left", padx=(6, 16), ipady=2)
        ttk.Label(row_meta, text="SoC (%, opt):").pack(side="left")
        self._make_entry(row_meta, self.var_soc_pct, width=7).pack(side="left", padx=6, ipady=2)

        # --- Card 3: Square-Wave Protocol + Live Waveform Preview ---
        c_proto_out, c_proto = self._make_card(
            left_col,
            "3. Square-Wave Current Protocol & Live Waveform Preview",
            "3-Phase sequence: Phase 0 High-Z (V_OCV) -> Phase 1 Load LOW (Rs/RC) -> Phase 2 Recovery (2-RC/DRT)",
            accent=p["accent_purple"],
        )
        c_proto_out.pack(fill="both", expand=True)

        grid_p = tk.Frame(c_proto, bg=p["bg_card"])
        grid_p.pack(fill="x")
        specs = [
            ("OCV Hold (s):", self.var_ocv_s, 0, 0),
            ("Pulse Width (s):", self.var_pulse_s, 0, 2),
            ("Relaxation (s):", self.var_relax_s, 1, 0),
            ("Sample Rate (Hz):", self.var_rate_hz, 1, 2),
        ]
        for lbl, var, r, c in specs:
            ttk.Label(grid_p, text=lbl).grid(row=r, column=c, sticky="w", padx=(0, 6), pady=3)
            self._make_entry(grid_p, var, width=8).grid(row=r, column=c + 1, sticky="w", padx=(0, 16), pady=3, ipady=2)

        self.proto_canvas = tk.Canvas(
            c_proto, bg=p["bg_input"], height=165, highlightthickness=1, highlightbackground=p["border_subtle"]
        )
        self.proto_canvas.pack(fill="both", expand=True, pady=(8, 6))
        self.proto_canvas.bind("<Configure>", lambda _e: self._draw_protocol_canvas())

        ttk.Label(c_proto, textvariable=self.var_budget_hint, style="Muted.TLabel").pack(anchor="w")

        # --- Right Column Top: Execution & Progress ---
        c_run_out, c_run = self._make_card(
            right_col,
            "4. Run Pulse Measurement or Offline Demo",
            "Automatically extracts 1-RC, 2-RC, FFT EIS, DRT & Energetics and opens Results",
            accent=p["accent_green"],
        )
        c_run_out.pack(fill="x", pady=(0, 9))

        self.btn_run_pulse = self._make_btn(
            c_run,
            "▶  SEND SQUARE-WAVE PULSE & EXTRACT PARAMETERS",
            self.on_run_pulse,
            bg=p["accent_green"],
            hover_bg=p["accent_green_deep"],
            fg=p["fg_on_green"],
            font=("Segoe UI", 11, "bold"),
            padx=16,
            pady=12,
        )
        self.btn_run_pulse.pack(fill="x", pady=(0, 9))

        row_alt = tk.Frame(c_run, bg=p["bg_card"])
        row_alt.pack(fill="x", pady=(0, 8))
        self.btn_sim = self._make_btn(
            row_alt,
            "Simulate Pulse (No Hardware Needed)",
            self.on_run_simulation,
            bg=p["accent_blue_deep"],
            hover_bg=p["accent_blue_hover"],
            fg=p["fg_on_accent"],
        )
        self.btn_sim.pack(side="left", padx=(0, 8), fill="x", expand=True)
        self.btn_csv = self._make_btn(
            row_alt,
            "Analyze Existing CSV...",
            self.on_analyze_csv,
            bg=p["bg_card_alt"],
            hover_bg=p["border_subtle"],
        )
        self.btn_csv.pack(side="left", fill="x", expand=True)

        ttk.Checkbutton(
            c_run,
            text="Auto-switch to '2. Results & Interpretation' tab on completion",
            variable=self.var_auto_switch,
        ).pack(anchor="w", pady=(0, 8))

        ttk.Label(c_run, textvariable=self.var_phase_status, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        self.progress = ttk.Progressbar(
            c_run,
            variable=self.var_progress,
            maximum=100,
            mode="determinate",
            style="Blue.Horizontal.TProgressbar",
        )
        self.progress.pack(fill="x")

        # --- Right Column Bottom: Live Console Log ---
        c_log_out, c_log = self._make_card(
            right_col,
            "5. Live Telemetry & Extraction Log",
            "Real-time serial handshake, sample counts, and fitted circuit output",
            accent=p["accent_amber"],
        )
        c_log_out.pack(fill="both", expand=True)

        self.txt_log = scrolledtext.ScrolledText(
            c_log,
            bg=p["bg_input"],
            fg=p["fg_secondary"],
            insertbackground=p["fg_primary"],
            relief="flat",
            font=("Consolas", 9),
            wrap="word",
            height=13,
            highlightthickness=1,
            highlightbackground=p["border_subtle"],
        )
        self.txt_log.pack(fill="both", expand=True)
        self.txt_log.configure(state="disabled")

    def _draw_protocol_canvas(self) -> None:
        c = self.proto_canvas
        if c is None:
            return
        p = self._p
        w = max(c.winfo_width(), 440)
        h = max(c.winfo_height(), 155)
        c.delete("all")

        try:
            ocv_s = max(0.1, float(self.var_ocv_s.get()))
            pulse_s = max(0.1, float(self.var_pulse_s.get()))
            relax_s = max(0.1, float(self.var_relax_s.get()))
        except ValueError:
            ocv_s, pulse_s, relax_s = 2.0, 1.0, 5.0
        try:
            r_ref = max(1.0, float(self.var_r_ref.get()))
        except ValueError:
            r_ref = 470.0

        total_s = ocv_s + pulse_s + relax_s
        i_est_ma = (3.1 / r_ref) * 1000.0
        pad_l, pad_r = 48, 16
        plot_w = max(120, w - pad_l - pad_r)

        def x_at(t: float) -> float:
            return pad_l + (t / total_s) * plot_w

        x0, x1, x2, x3 = x_at(0.0), x_at(ocv_s), x_at(ocv_s + pulse_s), x_at(total_s)

        i_top, i_bot = 22, int(h * 0.43)
        v_top, v_bot = int(h * 0.56), h - 22

        c.create_rectangle(x0, i_top - 4, x1, v_bot, fill=p["phase_bg0"], outline="")
        c.create_rectangle(x1, i_top - 4, x2, v_bot, fill=p["phase_bg1"], outline="")
        c.create_rectangle(x2, i_top - 4, x3, v_bot, fill=p["phase_bg2"], outline="")

        for xv in (x1, x2):
            c.create_line(xv, i_top - 4, xv, v_bot, fill=p["border_subtle"], dash=(3, 3))

        c.create_text(8, (i_top + i_bot) // 2, text="I(t)\nLoad", fill=p["accent_green"], font=("Consolas", 8, "bold"), anchor="w")
        c.create_text(8, (v_top + v_bot) // 2, text="V(t)\nBat", fill=p["accent_blue"], font=("Consolas", 8, "bold"), anchor="w")

        i_y0 = i_bot - 4
        i_y1 = i_top + 6
        c.create_line(x0, i_y0, x1, i_y0, x1, i_y1, x2, i_y1, x2, i_y0, x3, i_y0, fill=p["accent_green"], width=2.5)
        c.create_text((x1 + x2) / 2, i_y1 - 8, text=f"~{i_est_ma:.1f} mA", fill=p["accent_green"], font=("Consolas", 8, "bold"))

        v_hi = v_top + 6
        v_0plus = v_top + int((v_bot - v_top) * 0.36)
        v_low = v_bot - 6
        pts: List[float] = [x0, v_hi, x1, v_hi, x1, v_0plus]
        steps_p = 18
        for k in range(1, steps_p + 1):
            frac = k / steps_p
            xk = x1 + frac * (x2 - x1)
            yk = v_low - (v_low - v_0plus) * math.exp(-3.2 * frac)
            pts.extend([xk, yk])
        v_rec_jump = v_low - (v_low - v_hi) * 0.30
        pts.extend([x2, v_rec_jump])
        steps_r = 28
        for k in range(1, steps_r + 1):
            frac = k / steps_r
            xk = x2 + frac * (x3 - x2)
            yk = v_hi + (v_rec_jump - v_hi) * math.exp(-3.0 * frac)
            pts.extend([xk, yk])
        c.create_line(*pts, fill=p["accent_blue"], width=2.3, smooth=False)

        c.create_text((x0 + x1) / 2, 10, text=f"Phase 0: High-Z ({ocv_s:g}s)", fill=p["fg_muted"], font=("Segoe UI", 8, "bold"))
        c.create_text((x1 + x2) / 2, 10, text=f"Pulse ({pulse_s:g}s)", fill=p["accent_green"], font=("Segoe UI", 8, "bold"))
        c.create_text((x2 + x3) / 2, 10, text=f"Phase 2: Relax ({relax_s:g}s)", fill=p["accent_purple"], font=("Segoe UI", 8, "bold"))

        c.create_text(x1 + 4, (v_hi + v_0plus) / 2, text="R_s drop", fill=p["accent_amber"], font=("Consolas", 8, "bold"), anchor="w")
        c.create_text((x2 + x3) / 2, v_bot - 8, text="2-RC Recovery -> R_ct, C_dl, DRT", fill=p["fg_muted"], font=("Segoe UI", 8))

        c.create_text(x0, h - 8, text="0s", fill=p["fg_muted"], font=("Consolas", 8))
        c.create_text(x1, h - 8, text=f"{ocv_s:g}s", fill=p["fg_muted"], font=("Consolas", 8))
        c.create_text(x2, h - 8, text=f"{ocv_s + pulse_s:g}s", fill=p["fg_muted"], font=("Consolas", 8))
        c.create_text(x3 - 4, h - 8, text=f"{total_s:g}s", fill=p["fg_muted"], font=("Consolas", 8), anchor="e")

    # ------------------------------------------------------------------
    # Tab 2: Results & Interpretation
    # ------------------------------------------------------------------
    def _build_results_tab(self) -> None:
        p = self._p
        container = tk.Frame(self.tab_results, bg=p["bg_app"], pady=10)
        container.pack(fill="both", expand=True)

        top_out, top_bar = self._make_card(
            container,
            "Run History & Export Controls",
            "Browse saved tests in data/runs/ or open full-resolution files directly",
            accent=p["accent_blue"],
        )
        top_out.pack(fill="x", pady=(0, 8))

        row_top = tk.Frame(top_bar, bg=p["bg_card"])
        row_top.pack(fill="x")
        ttk.Label(row_top, text="Saved Run:").pack(side="left")
        self.cmb_runs = ttk.Combobox(row_top, textvariable=self.var_run_select, state="readonly", width=34)
        self.cmb_runs.pack(side="left", padx=8)
        self.cmb_runs.bind("<<ComboboxSelected>>", lambda _e: self.on_select_run())

        self._make_btn(row_top, "Refresh", lambda: self.refresh_runs_list(select_latest=False)).pack(side="left", padx=(0, 8))
        self._make_btn(
            row_top, "Open Full-Res Plot", self.on_open_plot, bg=p["accent_blue_deep"], hover_bg=p["accent_blue_hover"], fg=p["fg_on_accent"]
        ).pack(side="left", padx=(0, 6))
        self._make_btn(row_top, "Open Run Folder", self.on_open_folder).pack(side="left", padx=(0, 6))
        self._make_btn(row_top, "Open JSON", self.on_open_json).pack(side="left", padx=(0, 6))
        self._make_btn(row_top, "Analyze CSV...", self.on_analyze_csv).pack(side="right")

        ttk.Label(top_bar, textvariable=self.var_run_meta, style="Muted.TLabel").pack(anchor="w", pady=(6, 0))

        # Plain-English Diagnostic Summary Banner
        diag_outer = tk.Frame(container, bg=p["border_diag"], padx=1, pady=1)
        diag_outer.pack(fill="x", pady=(0, 8))
        diag_inner = tk.Frame(diag_outer, bg=p["bg_diag"], padx=12, pady=8)
        diag_inner.pack(fill="x")
        tk.Label(
            diag_inner, text="DIAGNOSTIC SUMMARY:", bg=p["bg_diag"], fg=p["accent_blue"], font=("Segoe UI", 9, "bold")
        ).pack(side="left", padx=(0, 8))
        tk.Label(
            diag_inner,
            textvariable=self.var_diag_summary,
            bg=p["bg_diag"],
            fg=p["fg_primary"],
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        # Self-Explanatory Metric Cards Grid (2 rows x 4 columns)
        metrics_frame = tk.Frame(container, bg=p["bg_app"])
        metrics_frame.pack(fill="x", pady=(0, 8))
        for col_idx in range(4):
            metrics_frame.columnconfigure(col_idx, weight=1, uniform="mcol")

        self.metric_vars: Dict[str, Tuple[tk.StringVar, tk.StringVar]] = {}
        card_defs = [
            ("v_ocv", "OPEN-CIRCUIT VOLTAGE (V_OCV)", "Resting potential -> State of Charge (SoC)", p["accent_blue"]),
            ("i_pulse", "MEAN PULSE CURRENT (I_pulse)", "Controlled square-wave draw via R_ref", p["accent_green"]),
            ("r_s", "OHMIC RESISTANCE (R_s)", "Instant drop -> Core temperature & contacts", p["accent_amber"]),
            ("r_ct", "CHARGE-TRANSFER (R_ct)", "Kinetic arc -> Electrode aging & SoH", p["accent_red"]),
            ("c_dl", "DOUBLE-LAYER CAP (C_dl)", "Surface area & electrolyte pore wetting", p["accent_purple"]),
            ("two_rc", "2-RC RELAXATION (τ₁ / τ₂)", "Fast SEI surface vs. slow ion diffusion", p["accent_blue"]),
            ("eis", "EIS NYQUIST FIT (R₀ / R₁)", "Harmonic FFT Z(f) & peak phase freq", p["accent_green"]),
            ("energy", "PULSE CHARGE & POWER", "Delivered mC / mJ & peak matched P_max", p["accent_amber"]),
        ]
        for idx, (key, title, explain, accent_clr) in enumerate(card_defs):
            r, c = divmod(idx, 4)
            outer = tk.Frame(metrics_frame, bg=p["border_subtle"], padx=1, pady=1)
            outer.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
            top_strip = tk.Frame(outer, bg=accent_clr, height=2)
            top_strip.pack(fill="x")
            box = tk.Frame(outer, bg=p["bg_input"], padx=10, pady=7)
            box.pack(fill="both", expand=True)
            v_main = tk.StringVar(value="--")
            v_sub = tk.StringVar(value="--")
            self.metric_vars[key] = (v_main, v_sub)
            ttk.Label(box, text=title, style="MetricTitle.TLabel").pack(anchor="w")
            ttk.Label(box, textvariable=v_main, style="MetricVal.TLabel").pack(anchor="w", pady=(2, 0))
            ttk.Label(box, textvariable=v_sub, style="MetricSub.TLabel").pack(anchor="w", pady=(1, 2))
            ttk.Label(box, text=explain, style="MetricExplain.TLabel").pack(anchor="w")

        # Embedded Plot Preview Card
        plot_out, plot_card = self._make_card(
            container,
            "4-Panel Diagnostic Plot Preview",
            "Panel 1: V(t) & R_s/RC Fit | Panel 2: 2-RC Relaxation | Panel 3: Nyquist & Bode EIS | Panel 4: DRT Fingerprint (click to enlarge)",
            accent=p["accent_purple"],
        )
        plot_out.pack(fill="both", expand=True)

        self.lbl_plot = tk.Label(
            plot_card,
            text="Run a pulse measurement or simulation to display the 4-panel voltage, 2-RC fit, EIS Nyquist, and DRT plots.",
            bg=p["bg_input"],
            fg=p["fg_muted"],
            font=("Segoe UI", 10),
            cursor="hand2",
        )
        self.lbl_plot.pack(fill="both", expand=True)
        self.lbl_plot.bind("<Button-1>", lambda _e: self.on_open_plot())
        self.lbl_plot.bind("<Configure>", lambda _e: self._render_plot_preview())

    # ------------------------------------------------------------------
    # Tab 3: Calibration & System (Unified Management Hub)
    # ------------------------------------------------------------------
    def _build_system_tab(self) -> None:
        p = self._p
        container = tk.Frame(self.tab_system, bg=p["bg_app"], pady=10)
        container.pack(fill="both", expand=True)
        container.rowconfigure(0, weight=0)
        container.rowconfigure(1, weight=1)
        container.columnconfigure(0, weight=1, uniform="syscol")
        container.columnconfigure(1, weight=1, uniform="syscol")

        # Top-Left: System Health & Firmware Manager
        sys_out, sys_card = self._make_card(
            container,
            "System Readiness, Environment & Firmware",
            "Check Python libraries, PlatformIO firmware build, USB drivers & COM ports in one place",
            accent=p["accent_blue"],
        )
        sys_out.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 9))

        info_grid = tk.Frame(sys_card, bg=p["bg_card"])
        info_grid.pack(fill="x", pady=(0, 8))
        health_rows = [
            ("Python Environment:", self.var_sys_python),
            ("EIS & ML Libraries:", self.var_sys_libs),
            ("ESP32 Firmware Binary:", self.var_sys_fw),
            ("USB Serial Ports:", self.var_sys_ports),
        ]
        for r_idx, (lbl, var) in enumerate(health_rows):
            tk.Label(info_grid, text=lbl, bg=p["bg_card"], fg=p["fg_muted"], font=("Segoe UI", 9, "bold")).grid(
                row=r_idx, column=0, sticky="w", padx=(0, 10), pady=2
            )
            tk.Label(info_grid, textvariable=var, bg=p["bg_card"], fg=p["fg_primary"], font=("Consolas", 9)).grid(
                row=r_idx, column=1, sticky="w", pady=2
            )

        btn_sys1 = tk.Frame(sys_card, bg=p["bg_card"])
        btn_sys1.pack(fill="x", pady=(2, 4))
        self._make_btn(btn_sys1, "Re-Check Health", self.refresh_system_health, bg=p["bg_card_alt"]).pack(
            side="left", padx=(0, 6)
        )
        self._make_btn(
            btn_sys1, "Build Firmware (PIO)", self.on_build_firmware, bg=p["accent_blue_deep"], fg=p["fg_on_accent"]
        ).pack(side="left", padx=(0, 6))
        self._make_btn(
            btn_sys1, "Flash ESP32", self.on_flash_firmware, bg=p["accent_green_deep"], hover_bg=p["accent_green"], fg=p["fg_on_accent"]
        ).pack(side="left", padx=(0, 6))
        self._make_btn(btn_sys1, "Run Setup / Driver Wizard", self.on_launch_wizard, bg=p["bg_card_alt"]).pack(side="right")

        # Top-Right: Temperature & SoH Calibration Pipeline
        cal_out, cal_card = self._make_card(
            container,
            "Temperature & SoH Calibration Pipeline (NVS + ML)",
            "Maps Ohmic R_s -> Internal Core Temp via 2nd-order polyfit & Scikit-Learn models",
            accent=p["accent_green"],
        )
        cal_out.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 9))

        cal_btns = tk.Frame(cal_card, bg=p["bg_card"])
        cal_btns.pack(fill="x", pady=(0, 8))
        self._make_btn(
            cal_btns,
            "Run Offline Sweep (20°C→55°C)",
            self.on_run_cal_verification,
            bg=p["accent_green"],
            hover_bg=p["accent_green_deep"],
            fg=p["fg_on_green"],
        ).pack(side="left", padx=(0, 6))
        self._make_btn(
            cal_btns,
            "Fit Real Runs (data/runs/)",
            self.on_fit_real_calibration,
            bg=p["accent_blue_deep"],
            fg=p["fg_on_accent"],
        ).pack(side="left", padx=(0, 6))
        self._make_btn(
            cal_btns,
            "Push CAL to ESP32 NVS",
            self.on_push_cal_to_esp32,
            bg=p["bg_card_alt"],
        ).pack(side="right")

        cal_box = tk.Frame(cal_card, bg=p["bg_input"], padx=10, pady=8, highlightthickness=1, highlightbackground=p["border_subtle"])
        cal_box.pack(fill="both", expand=True)
        tk.Label(
            cal_box, textvariable=self.var_cal_eq, bg=p["bg_input"], fg=p["accent_blue"], font=("Consolas", 9, "bold"), anchor="w"
        ).pack(fill="x")
        tk.Label(
            cal_box, textvariable=self.var_cal_scores, bg=p["bg_input"], fg=p["fg_secondary"], font=("Segoe UI", 9), anchor="w"
        ).pack(fill="x", pady=(3, 2))
        tk.Label(
            cal_box, textvariable=self.var_cal_cmd, bg=p["bg_input"], fg=p["accent_green"], font=("Consolas", 9), anchor="w"
        ).pack(fill="x")

        # Bottom Spanning Card: Calibration Sweep Plot Preview
        cplot_out, cplot_card = self._make_card(
            container,
            "Calibration Curve & Temperature Verification Plot (Click Image to Open Full Resolution)",
            "Left: T_core vs R_s 2nd-order polyfit (embedded in ESP32) | Right: Arrhenius R_ct & C_dl response vs Temp",
            accent=p["accent_purple"],
        )
        cplot_out.grid(row=1, column=0, columnspan=2, sticky="nsew")

        self.lbl_cal_plot = tk.Label(
            cplot_card,
            text="Click 'Run Offline Sweep (20°C→55°C)' or 'Fit Real Runs' above to generate calibration curves.",
            bg=p["bg_input"],
            fg=p["fg_muted"],
            font=("Segoe UI", 10),
            cursor="hand2",
        )
        self.lbl_cal_plot.pack(fill="both", expand=True)
        self.lbl_cal_plot.bind("<Button-1>", lambda _e: self.on_open_cal_plot())
        self.lbl_cal_plot.bind("<Configure>", lambda _e: self._render_cal_plot_preview())

    # ------------------------------------------------------------------
    # Tab 4: Visual Guide & Wiring
    # ------------------------------------------------------------------
    def _apply_protocol_preset(self, r_ref: str, ocv_s: str, pulse_s: str, relax_s: str, rate_hz: str, label: str) -> None:
        self.var_r_ref.set(r_ref)
        self.var_ocv_s.set(ocv_s)
        self.var_pulse_s.set(pulse_s)
        self.var_relax_s.set(relax_s)
        self.var_rate_hz.set(rate_hz)
        self.log(f"Applied preset '{label}': R_ref={r_ref} Ohm, OCV={ocv_s}s, Pulse={pulse_s}s, Relax={relax_s}s @ {rate_hz} Hz")
        self.notebook.select(self.tab_control)

    def _build_guide_tab(self) -> None:
        p = self._p
        container = tk.Frame(self.tab_guide, bg=p["bg_app"], pady=10)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1, uniform="gcol")
        container.columnconfigure(1, weight=1, uniform="gcol")
        container.rowconfigure(0, weight=1)

        left_col = tk.Frame(container, bg=p["bg_app"])
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        right_col = tk.Frame(container, bg=p["bg_app"])
        right_col.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        # Top-Left Card: Drawn 3-Wire Breadboard Schematic
        c_wire_out, c_wire = self._make_card(
            left_col,
            "Minimalist 3-Wire + 1-Resistor Breadboard Topology",
            "Only 1x ESP32 + 1x R_ref — connect ONLY cells with V_OCV <= 3.3 V directly",
            accent=p["accent_amber"],
        )
        c_wire_out.pack(fill="x", pady=(0, 9))

        self.wiring_canvas = tk.Canvas(
            c_wire, bg=p["bg_input"], height=168, highlightthickness=1, highlightbackground=p["border_subtle"]
        )
        self.wiring_canvas.pack(fill="x")
        self.wiring_canvas.bind("<Configure>", lambda _e: self._draw_wiring_diagram())
        self._draw_wiring_diagram()

        # Bottom-Left Card: Square-Wave Input Parameter Playbook + Presets
        c_in_out, c_in = self._make_card(
            left_col,
            "How to Choose Square-Wave Pulse Parameters",
            "Click any preset below to load validated settings straight into Tab 1",
            accent=p["accent_blue"],
        )
        c_in_out.pack(fill="both", expand=True)

        btn_bar = tk.Frame(c_in, bg=p["bg_card"])
        btn_bar.pack(fill="x", pady=(0, 8))
        presets = [
            ("CR2032 Coin (470Ω, 2/1/5s @1kHz)", "470", "2.0", "1.0", "5.0", "1000"),
            ("AA / AAA (100Ω, 2/1/5s @1kHz)", "100", "2.0", "1.0", "5.0", "1000"),
            ("Fast Check (470Ω, 1/0.5/2.5s)", "470", "1.0", "0.5", "2.5", "1000"),
            ("Deep Diffusion (470Ω, 2/3/10s @500Hz)", "470", "2.0", "3.0", "10.0", "500"),
        ]
        for lbl, rr, ocv, pls, rlx, rt in presets:
            self._make_btn(
                btn_bar,
                lbl,
                lambda a=rr, b=ocv, c=pls, d=rlx, e=rt, n=lbl: self._apply_protocol_preset(a, b, c, d, e, n),
                bg=p["bg_input"],
                hover_bg=p["bg_card_alt"],
                fg=p["accent_blue"],
                font=("Segoe UI", 8, "bold"),
                padx=8,
                pady=4,
            ).pack(side="left", padx=(0, 5), pady=2)

        txt_in = scrolledtext.ScrolledText(
            c_in,
            bg=p["bg_input"],
            fg=p["fg_secondary"],
            relief="flat",
            font=("Segoe UI", 9),
            wrap="word",
            highlightthickness=1,
            highlightbackground=p["border_subtle"],
            padx=8,
            pady=6,
        )
        txt_in.pack(fill="both", expand=True)
        txt_in.insert(
            "end",
            (
                "WHY A SQUARE-WAVE CURRENT LOAD PULSE?\n"
                "GPIO 25 toggles between High-Z (open) and 0 V (GND sink) through R_ref. This draws a crisp "
                "square current step from the cell itself—simultaneously exciting many harmonic frequencies "
                "(Fourier theory) so one 8s test yields both time-domain RC fits and Nyquist EIS.\n\n"
                "1) Reference Resistor R_ref (Ohms):\n"
                "   Sets pulse current I_pulse ~= V_OCV / (R_ref + R_int) and drop dV = I_pulse * R_int.\n"
                "   • Target I_pulse = 5–25 mA (max 40 mA GPIO limit) and dV >= 30 mV.\n"
                "   • CR2032/CR2025 (3.0 V): 220–470 Ω (1 kΩ+ if old/weak). AA/AAA (1.5 V): 100–150 Ω.\n\n"
                "2) High-Z OCV Hold (Phase 0, default 2.0 s):\n"
                "   Measures resting V_OCV before load. Use 1–2 s if rested, 3–5 s right after discharge.\n\n"
                "3) Pulse Width (Phase 1, default 1.0 s):\n"
                "   Must span >= 3*tau to 5*tau of the cell's RC curve so R_ct & C_dl converge:\n"
                "   • 0.5 s = fast R_s check | 1.0 s = standard 1-RC + EIS (0.5–200 Hz) | 2–3 s = slow Warburg diffusion.\n\n"
                "4) Relaxation Hold (Phase 2, default 5.0 s):\n"
                "   Zero-current voltage rebound used for 2-RC and DRT fitting (>= 3 * tau_slow).\n\n"
                "5) Sample Rate (Hz, default 1000 Hz) & 10,000-Sample RAM Limit:\n"
                "   First 5 ms of pulse edge uses an automatic 40 kHz burst (200 pts) in RAM for R_s.\n"
                "   Keep (OCV + Pulse + Relax) * Rate + 200 <= 10,000 (max 9.8 s @ 1 kHz, 19.6 s @ 500 Hz)."
            ),
        )
        txt_in.configure(state="disabled")

        # Right Card: Structured Physical Interpretation Cards
        c_out_outer, c_out = self._make_card(
            right_col,
            "What Each Extracted Result Indicates (Presentation Key)",
            "Plain-English summary of every physical and electrochemical metric on Tab 2",
            accent=p["accent_green"],
        )
        c_out_outer.pack(fill="both", expand=True)

        interp_sections = [
            (
                "OPEN-CIRCUIT & ENERGETICS",
                p["accent_blue"],
                "• V_OCV (V): Resting equilibrium potential -> Directly indicates State of Charge (SoC).\n"
                "• V_min / dV (mV): Terminal sag under load -> Checks voltage cutoff margin.\n"
                "• I_pulse (mA) / Q (mC) / E (mJ): Actual square-wave current & charge/energy extracted.\n"
                "• P_max (mW): Peak theoretical matched-load power V_OCV^2 / (4 * R_s).",
            ),
            (
                "1-RC RANDLES EQUIVALENT CIRCUIT",
                p["accent_amber"],
                "• R_s (Ohms): Instantaneous vertical step at t=0+ -> Electrolyte ionic & contact resistance.\n"
                "  Because ionic conductivity tracks Arrhenius kinetics, R_s is the PRIMARY indicator of CORE TEMPERATURE.\n"
                "• R_ct (Ohms): Exponential RC polarization -> Charge-transfer barrier -> Indicates AGING / SoH & SEI growth.\n"
                "• C_dl (mF): Double-layer capacitance -> Accessible porous electrode surface area & pore wetting.\n"
                "• tau = R_ct * C_dl (s) & Warburg Slope: Interfacial equilibration speed & solid/pore ion diffusion.",
            ),
            (
                "2-RC RELAXATION, FFT EIS & DRT FINGERPRINT",
                p["accent_purple"],
                "• 2-RC tau1_fast (1–50 ms): Rapid surface-film / SEI & particle-contact charge redistribution.\n"
                "• 2-RC tau2_slow (0.1–5 s): Slower Faradaic reaction & concentration gradient relaxation.\n"
                "• EIS R0 / R1 & Phase: Z(f) = -FFT(dV)/FFT(I) across ~100 harmonics without an external FRA.\n"
                "• DRT Peaks (tau): Model-free Tikhonov time-constant spectrum separating overlapping internal layers.",
            ),
            (
                "BATTERY SAFETY QUICK CHECK",
                p["accent_red"],
                "• Safe direct (<= 3.3V): CR2032/CR2025 (220–470 Ω), AA/AAA Alkaline or NiMH (100–150 Ω).\n"
                "• NEVER direct (> 3.3V): 18650 / Li-Po (3.7–4.2V) or 9V blocks — requires MOSFET + voltage divider.",
            ),
        ]

        for sec_title, sec_clr, sec_body in interp_sections:
            box_out = tk.Frame(c_out, bg=p["border_subtle"], padx=1, pady=1)
            box_out.pack(fill="x", pady=(0, 8))
            bar = tk.Frame(box_out, bg=sec_clr, height=2)
            bar.pack(fill="x")
            box = tk.Frame(box_out, bg=p["bg_input"], padx=10, pady=8)
            box.pack(fill="x")
            tk.Label(box, text=sec_title, bg=p["bg_input"], fg=sec_clr, font=("Segoe UI", 9, "bold")).pack(anchor="w")
            tk.Label(
                box,
                text=sec_body,
                bg=p["bg_input"],
                fg=p["fg_secondary"],
                font=("Segoe UI", 9),
                justify="left",
                anchor="w",
                wraplength=540,
            ).pack(anchor="w", pady=(3, 0))

    def _draw_wiring_diagram(self) -> None:
        c = self.wiring_canvas
        if c is None:
            return
        p = self._p
        w = max(c.winfo_width(), 500)
        h = max(c.winfo_height(), 165)
        c.delete("all")

        ex1, ey1, ex2, ey2 = 16, 18, 165, h - 18
        c.create_rectangle(ex1, ey1, ex2, ey2, fill=p["wire_esp"], outline=p["accent_blue"], width=2)
        c.create_text((ex1 + ex2) // 2, ey1 + 14, text="ESP32 Dev Module", fill=p["fg_primary"], font=("Segoe UI", 9, "bold"))

        y_g25 = ey1 + 42
        y_g34 = ey1 + 80
        y_gnd = ey1 + 116
        for py, label, clr in [(y_g25, "GPIO 25 (Pulse)", p["accent_green"]), (y_g34, "GPIO 34 (ADC1)", p["accent_amber"]), (y_gnd, "GND (Ref)", p["fg_muted"])]:
            c.create_oval(ex2 - 5, py - 4, ex2 + 5, py + 4, fill=clr, outline="")
            c.create_text(ex2 - 12, py, text=label, fill=clr, font=("Consolas", 8, "bold"), anchor="e")

        rx1 = int(w * 0.38)
        rx2 = rx1 + 78
        ry_mid = y_g25
        c.create_line(ex2 + 5, y_g25, rx1, ry_mid, fill=p["accent_green"], width=2.5)
        c.create_rectangle(rx1, ry_mid - 13, rx2, ry_mid + 13, fill=p["wire_res"], outline=p["accent_purple"], width=2)
        c.create_text((rx1 + rx2) // 2, ry_mid, text="R_ref (Ω)", fill=p["accent_purple"], font=("Consolas", 9, "bold"))

        jx = int(w * 0.66)
        c.create_line(rx2, ry_mid, jx, ry_mid, fill=p["accent_green"], width=2.5)
        c.create_line(ex2 + 5, y_g34, jx, y_g34, jx, ry_mid, fill=p["accent_amber"], width=2.5)
        c.create_oval(jx - 5, ry_mid - 5, jx + 5, ry_mid + 5, fill=p["accent_amber"], outline=p["node_outline"])
        c.create_text(jx, ry_mid - 15, text="Node (+): Bat(+) + GPIO34", fill=p["accent_amber"], font=("Segoe UI", 8, "bold"))

        bx1, by1, bx2, by2 = int(w * 0.75), 24, w - 18, h - 22
        c.create_rectangle(bx1, by1, bx2, by2, fill=p["wire_bat"], outline=p["accent_green"], width=2)
        c.create_text((bx1 + bx2) // 2, by1 + 18, text="Battery (DUT)", fill=p["fg_primary"], font=("Segoe UI", 9, "bold"))
        c.create_text((bx1 + bx2) // 2, by1 + 36, text="<= 3.3 V Direct", fill=p["accent_green"], font=("Consolas", 8, "bold"))
        c.create_text(bx1 + 12, y_g25, text="(+)", fill=p["accent_green"], font=("Consolas", 9, "bold"))
        c.create_text(bx1 + 12, y_gnd, text="(-)", fill=p["fg_muted"], font=("Consolas", 9, "bold"))

        c.create_line(jx, ry_mid, bx1, y_g25, fill=p["accent_green"], width=2.5)
        c.create_line(ex2 + 5, y_gnd, bx1, y_gnd, fill=p["fg_muted"], width=2.5)

    # ------------------------------------------------------------------
    # Logging & Thread-Safe UI Queue
    # ------------------------------------------------------------------
    def log(self, msg: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.ui_queue.put(("log", f"[{ts}] {msg}"))

    def _append_log(self, line: str) -> None:
        self.log_history.append(line)
        if len(self.log_history) > 500:
            self.log_history = self.log_history[-500:]
        self.txt_log.configure(state="normal")
        self.txt_log.insert("end", line + "\n")
        self.txt_log.see("end")
        self.txt_log.configure(state="disabled")

    def _set_busy(self, busy: bool, badge_text: str = "● BUSY", badge_key: str = "accent_amber") -> None:
        p = self._p
        self.is_busy = busy
        state = "disabled" if busy else "normal"
        self.btn_run_pulse.configure(state=state)
        self.btn_sim.configure(state=state)
        self.btn_csv.configure(state=state)
        if busy:
            clr = p.get(badge_key, badge_key)
            self.lbl_conn_badge.configure(text=badge_text, fg=clr)
        else:
            self.lbl_conn_badge.configure(text="● READY", fg=p["accent_green"])

    def _poll_ui_queue(self) -> None:
        try:
            while True:
                kind, payload = self.ui_queue.get_nowait()
                if kind == "log":
                    self._append_log(str(payload))
                elif kind == "status":
                    msg, pct = payload
                    self.var_phase_status.set(msg)
                    if pct is not None:
                        self.var_progress.set(float(pct))
                elif kind == "ocv":
                    self.var_ocv_live.set(str(payload))
                elif kind == "done_run":
                    self._on_run_completed(payload)
                elif kind == "done_cal":
                    self._set_busy(False)
                    self.var_phase_status.set("Calibration complete.")
                    self._apply_calibration_summary(payload["summary"], payload["plot_path"])
                elif kind == "error":
                    self._set_busy(False)
                    self.var_phase_status.set(f"Error: {payload}")
                    self.lbl_conn_badge.configure(text="● ERROR", fg=self._p["accent_red"])
                    messagebox.showerror("Operation Failed", str(payload))
                elif kind == "flash_done":
                    self._set_busy(False)
                    self.var_phase_status.set(str(payload))
                    self.refresh_system_health()
        except queue.Empty:
            pass
        self.root.after(80, self._poll_ui_queue)

    # ------------------------------------------------------------------
    # Input Parsing & Validation
    # ------------------------------------------------------------------
    def _parse_inputs(self) -> Tuple[float, Optional[float], Optional[float], float, float, float, int]:
        try:
            r_ref = float(self.var_r_ref.get().strip())
        except ValueError as exc:
            raise ValueError("Reference resistor R_ref must be a valid number (Ohms).") from exc
        if r_ref <= 0:
            raise ValueError("Reference resistor R_ref must be greater than 0 Ohms.")

        temp_str = self.var_temp_c.get().strip()
        temp_c = float(temp_str) if temp_str else None

        soc_str = self.var_soc_pct.get().strip()
        soc_pct = float(soc_str) if soc_str else None

        ocv_s = float(self.var_ocv_s.get().strip())
        pulse_s = float(self.var_pulse_s.get().strip())
        relax_s = float(self.var_relax_s.get().strip())
        rate_hz = int(float(self.var_rate_hz.get().strip()))
        if min(ocv_s, pulse_s, relax_s) <= 0 or rate_hz <= 0:
            raise ValueError("Protocol durations and sample rate must all be positive numbers.")

        return r_ref, temp_c, soc_pct, ocv_s, pulse_s, relax_s, rate_hz

    def _resolve_selected_port(self) -> str:
        sel = self.var_port.get()
        val = self.port_map.get(sel, "AUTO")
        if val == "AUTO":
            detected = auto_detect_esp32_port()
            if not detected:
                raise RuntimeError(
                    "No ESP32 serial port detected automatically. Connect the ESP32 via USB, click 'Scan', "
                    "or select the COM port manually."
                )
            return detected
        return val

    # ------------------------------------------------------------------
    # Hardware Actions
    # ------------------------------------------------------------------
    def scan_ports(self, silent: bool = False) -> None:
        ports = list(serial.tools.list_ports.comports())
        auto_port = auto_detect_esp32_port()
        self.port_map = {"AUTO (Auto-Detect ESP32)": "AUTO"}
        display_items = ["AUTO (Auto-Detect ESP32)"]
        for p in ports:
            label = f"{p.device} - {p.description}"
            self.port_map[label] = p.device
            display_items.append(label)

        self.cmb_port["values"] = display_items
        if self.var_port.get() not in self.port_map:
            self.var_port.set(display_items[0])

        if not silent:
            if auto_port:
                self.log(f"Found {len(ports)} serial port(s). Auto-detect candidate: {auto_port}")
            else:
                self.log(f"Found {len(ports)} serial port(s). No USB-UART bridge auto-matched; choose manually if needed.")

    def on_check_ocv(self) -> None:
        if self.is_busy:
            return
        self._set_busy(True, "● PROBING OCV", "accent_blue")
        self.ui_queue.put(("status", ("Probing ESP32 PING & live OCV...", 15)))
        threading.Thread(target=self._worker_check_ocv, daemon=True).start()

    def _worker_check_ocv(self) -> None:
        try:
            port = self._resolve_selected_port()
            baud = int(self.var_baud.get().strip())
            self.log(f"Opening {port} @ {baud} baud for PING/OCV check...")
            with serial.Serial(port, baud, timeout=2.0) as ser:
                time.sleep(0.15)
                ser.reset_input_buffer()
                ser.write(b"PING\n")
                ping_resp = ""
                for _ in range(10):
                    line = ser.readline().decode("utf-8", errors="ignore").strip()
                    if line:
                        self.log(f"ESP32: {line}")
                        if line.startswith("# READY"):
                            ping_resp = line
                            break
                ser.write(b"OCV\n")
                ocv_mv: Optional[float] = None
                for _ in range(10):
                    line = ser.readline().decode("utf-8", errors="ignore").strip()
                    if line.startswith("OCV_MV:"):
                        ocv_mv = float(line.split(":", 1)[1].strip())
                        break
            if ocv_mv is not None:
                badge = f"OCV: {ocv_mv / 1000.0:.3f} V ({ocv_mv:.0f} mV)"
                self.ui_queue.put(("ocv", badge))
                self.log(f"Live High-Z Open-Circuit Voltage = {ocv_mv:.1f} mV ({ocv_mv / 1000.0:.3f} V) on {port}")
            elif ping_resp:
                self.ui_queue.put(("ocv", f"Ready on {port}"))
            else:
                self.ui_queue.put(("ocv", f"No firmware reply on {port}"))
                self.log("No # READY reply. Verify ESP32 firmware is flashed.")
            self.ui_queue.put(("status", ("OCV probe finished.", 0)))
            self.ui_queue.put(("flash_done", "OCV probe finished."))
        except Exception as exc:
            self.ui_queue.put(("error", str(exc)))

    def on_build_firmware(self) -> None:
        if self.is_busy:
            return
        self._set_busy(True, "● BUILDING FW", "accent_blue")
        self.ui_queue.put(("status", ("Compiling ESP32 firmware with PlatformIO...", 25)))
        threading.Thread(
            target=self._run_pio_task, args=(["run", "-d", str(PROJECT_ROOT / "firmware")], "ESP32 firmware compiled cleanly."), daemon=True
        ).start()

    def on_flash_firmware(self) -> None:
        if self.is_busy:
            return
        if not messagebox.askyesno(
            "Flash ESP32 Firmware",
            "Build and upload firmware/src/main.cpp to the connected ESP32 via PlatformIO?",
        ):
            return
        self._set_busy(True, "● FLASHING", "accent_amber")
        self.ui_queue.put(("status", ("Building & flashing ESP32 firmware with PlatformIO...", 25)))
        args = ["run", "-d", str(PROJECT_ROOT / "firmware"), "-t", "upload"]
        sel = self.port_map.get(self.var_port.get(), "AUTO")
        if sel != "AUTO":
            args.extend(["--upload-port", sel])
        threading.Thread(target=self._run_pio_task, args=(args, "ESP32 firmware flashed successfully."), daemon=True).start()

    def _run_pio_task(self, pio_args: List[str], success_msg: str) -> None:
        try:
            pio_exe = PROJECT_ROOT / ".venv" / "Scripts" / "pio.exe"
            cmd = [str(pio_exe) if pio_exe.exists() else "pio", *pio_args]
            self.log("Running: " + " ".join(cmd))
            proc = subprocess.Popen(
                cmd,
                cwd=str(PROJECT_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            assert proc.stdout is not None
            for line in proc.stdout:
                clean = line.rstrip()
                if clean:
                    self.log(clean)
            rc = proc.wait()
            if rc != 0:
                raise RuntimeError(f"PlatformIO exited with code {rc}. Check USB cable / BOOT button.")
            self.log(success_msg)
            self.ui_queue.put(("status", (success_msg, 100)))
            self.ui_queue.put(("flash_done", success_msg))
        except Exception as exc:
            self.ui_queue.put(("error", str(exc)))

    # ------------------------------------------------------------------
    # System Health, Setup Wizard & Calibration Hub
    # ------------------------------------------------------------------
    def refresh_system_health(self) -> None:
        py_ver = f"Python {sys.version.split()[0]} ({Path(sys.executable).parent.parent.name})"
        self.var_sys_python.set(py_ver)

        required_mods = ("pyvisa", "serial", "scipy", "numpy", "matplotlib", "pandas", "sklearn", "impedance")
        missing = [m for m in required_mods if __import__("importlib").util.find_spec(m) is None]
        pio_ok = (PROJECT_ROOT / ".venv" / "Scripts" / "pio.exe").exists()
        if not missing and pio_ok:
            self.var_sys_libs.set("ALL OK (SciPy, impedance.py, scikit-learn, PySerial, PIO)")
        else:
            bits = []
            if missing:
                bits.append(f"Missing: {', '.join(missing)}")
            if not pio_ok:
                bits.append("PIO exe missing")
            self.var_sys_libs.set("; ".join(bits))

        fw_bin = PROJECT_ROOT / "firmware" / ".pio" / "build" / "esp32dev" / "firmware.bin"
        if fw_bin.exists():
            kb = fw_bin.stat().st_size / 1024.0
            self.var_sys_fw.set(f"Built & Ready ({kb:.1f} KB)")
        else:
            self.var_sys_fw.set("Not built yet (click 'Build Firmware')")

        ports = list(serial.tools.list_ports.comports())
        auto_p = auto_detect_esp32_port()
        if auto_p:
            self.var_sys_ports.set(f"{len(ports)} port(s) — ESP32 candidate: {auto_p}")
        elif ports:
            self.var_sys_ports.set(f"{len(ports)} COM port(s): {', '.join(p.device for p in ports)}")
        else:
            self.var_sys_ports.set("No ESP32 USB board detected")

    def on_launch_wizard(self) -> None:
        wiz = PROJECT_ROOT / "Easy_Setup_Wizard.bat"
        if not wiz.exists():
            messagebox.showerror("Missing Wizard", f"Could not find {wiz}")
            return
        subprocess.Popen(["cmd.exe", "/c", str(wiz)], cwd=str(PROJECT_ROOT))

    def on_run_cal_verification(self) -> None:
        if self.is_busy:
            return
        self._set_busy(True, "● VERIFYING CAL", "accent_blue")
        self.ui_queue.put(("status", ("Running 20°C -> 55°C synthetic temperature sweep & ML fit...", 35)))
        threading.Thread(target=self._worker_cal_verification, daemon=True).start()

    def _worker_cal_verification(self) -> None:
        try:
            cwd_orig = os.getcwd()
            os.chdir(str(PROJECT_ROOT))
            try:
                run_verification_suite()
            finally:
                os.chdir(cwd_orig)
            summary_path = VERIF_DIR / "calibration_summary.json"
            plot_path = VERIF_DIR / "temperature_calibration_sweep.png"
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.log("Completed 20°C -> 55°C calibration verification sweep.")
            self.ui_queue.put(("done_cal", {"summary": summary, "plot_path": plot_path}))
        except Exception as exc:
            self.ui_queue.put(("error", str(exc)))

    def on_fit_real_calibration(self) -> None:
        if self.is_busy:
            return
        if not RUNS_DIR.exists():
            messagebox.showinfo("No Recorded Runs", "No measurements found in data/runs/ yet.")
            return
        self._set_busy(True, "● FITTING CAL", "accent_green")
        self.ui_queue.put(("status", ("Fitting temperature calibration on recorded runs...", 40)))
        threading.Thread(target=self._worker_fit_real_cal, daemon=True).start()

    def _worker_fit_real_cal(self) -> None:
        try:
            rows = []
            for p_file in sorted(RUNS_DIR.glob("*/*_params.json")):
                try:
                    d = json.loads(p_file.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if d.get("temperature_c") is not None and d.get("r_s_ohm") is not None:
                    rec = {
                        "r_s_ohm": float(d["r_s_ohm"]),
                        "r_ct_ohm": float(d.get("r_ct_ohm", 0.0)),
                        "c_dl_farad": float(d.get("c_dl_farad", 0.0)),
                        "tau_sec": float(d.get("tau_sec", 0.0)),
                        "reference_temp_c": float(d["temperature_c"]),
                    }
                    if d.get("soc_pct") is not None:
                        rec["reference_soh_pct"] = float(d["soc_pct"])
                    rows.append(rec)

            distinct_temps = {round(r["reference_temp_c"], 2) for r in rows}
            if len(rows) < 3 or len(distinct_temps) < 3:
                raise RuntimeError(
                    f"Need at least 3 runs at >= 3 distinct temperatures (with Temp °C entered) in data/runs/. "
                    f"Currently found {len(rows)} labeled run(s) across {len(distinct_temps)} temperature(s).\n\n"
                    "Use 'Run Offline Sweep (20°C→55°C)' to preview calibration right now."
                )

            sweep_df = pd.DataFrame(rows)
            summary, plot_path = fit_calibration_and_ml(sweep_df, output_dir=CAL_DIR)
            self.log(f"Fitted real-run calibration on {len(rows)} measurements -> {CAL_DIR}")
            self.ui_queue.put(("done_cal", {"summary": summary, "plot_path": plot_path}))
        except Exception as exc:
            self.ui_queue.put(("error", str(exc)))

    def on_push_cal_to_esp32(self) -> None:
        if self.is_busy:
            return
        if not self.latest_cal_coeffs:
            messagebox.showinfo(
                "No Calibration Fit",
                "Run 'Run Offline Sweep' or 'Fit Real Runs' first to compute calibration coefficients.",
            )
            return
        self._set_busy(True, "● WRITING CAL", "accent_amber")
        threading.Thread(target=self._worker_push_cal, daemon=True).start()

    def _worker_push_cal(self) -> None:
        try:
            assert self.latest_cal_coeffs is not None
            c2, c1, c0 = self.latest_cal_coeffs
            port = self._resolve_selected_port()
            baud = int(self.var_baud.get().strip())
            cmd = f"CAL {c2:.6f} {c1:.6f} {c0:.6f}\n"
            with serial.Serial(port, baud, timeout=2.0) as ser:
                time.sleep(0.15)
                ser.reset_input_buffer()
                ser.write(cmd.encode("utf-8"))
                reply = ser.readline().decode("utf-8", errors="ignore").strip()
            self.log(f"Sent to {port}: {cmd.strip()} -> {reply or '(written)'}")
            self.ui_queue.put(("flash_done", f"Calibration coefficients saved to ESP32 NVS on {port}."))
        except Exception as exc:
            self.ui_queue.put(("error", str(exc)))

    def _load_existing_calibration(self) -> None:
        for base in (CAL_DIR, VERIF_DIR):
            summary_path = base / "calibration_summary.json"
            plot_path = base / "temperature_calibration_sweep.png"
            if summary_path.exists():
                try:
                    summary = json.loads(summary_path.read_text(encoding="utf-8"))
                    self._apply_calibration_summary(summary, plot_path if plot_path.exists() else None)
                    return
                except Exception:
                    pass

    def _apply_calibration_summary(self, summary: Dict[str, Any], plot_path: Optional[Path]) -> None:
        poly = summary.get("esp32_polynomial_calibration", {})
        c2, c1, c0 = float(poly.get("c2", 0.0)), float(poly.get("c1", 0.0)), float(poly.get("c0", 0.0))
        self.latest_cal_coeffs = (c2, c1, c0)
        self.var_cal_eq.set(f"Temp(°C) = {c2:.5f}·Rs² + ({c1:.4f})·Rs + {c0:.2f}")

        ml_t = summary.get("multivariate_ml_temperature", {})
        scores = f"Poly R² = {poly.get('r2_score', '--')} (MAE = {poly.get('mae_deg_c', '--')} °C)  |  ML Ridge R² = {ml_t.get('r2_score', '--')}"
        if "multivariate_ml_soh" in summary:
            scores += f"  |  ML SoH R² = {summary['multivariate_ml_soh'].get('r2_score', '--')}"
        self.var_cal_scores.set(scores)
        self.var_cal_cmd.set(f"ESP32 Serial Command: {poly.get('esp32_serial_command', f'CAL {c2:.6f} {c1:.6f} {c0:.6f}')}")

        if plot_path and plot_path.exists():
            self.current_cal_plot_path = plot_path
            self._cal_pil_image = Image.open(plot_path)
            self._render_cal_plot_preview()

    def _render_cal_plot_preview(self) -> None:
        if self._cal_pil_image is None:
            return
        w = max(self.lbl_cal_plot.winfo_width(), 600)
        h = max(self.lbl_cal_plot.winfo_height(), 280)
        img_w, img_h = self._cal_pil_image.size
        scale = min(w / img_w, h / img_h)
        new_size = (max(1, int(img_w * scale)), max(1, int(img_h * scale)))
        resized = self._cal_pil_image.resize(new_size, Image.Resampling.LANCZOS)
        self._cal_tk_image = ImageTk.PhotoImage(resized)
        self.lbl_cal_plot.configure(image=self._cal_tk_image, text="")

    def on_open_cal_plot(self) -> None:
        if self.current_cal_plot_path and self.current_cal_plot_path.exists():
            os.startfile(str(self.current_cal_plot_path))  # type: ignore[attr-defined]
        else:
            messagebox.showinfo("No Calibration Plot", "Run calibration verification first to generate the plot.")

    # ------------------------------------------------------------------
    # Pulse Execution, Simulation & CSV Analysis
    # ------------------------------------------------------------------
    def on_run_pulse(self) -> None:
        if self.is_busy:
            return
        try:
            params = self._parse_inputs()
        except ValueError as exc:
            messagebox.showwarning("Invalid Input", str(exc))
            return

        r_ref, _, _, ocv_s, pulse_s, relax_s, rate_hz = params
        est_samples = int(round((ocv_s + pulse_s + relax_s) * rate_hz)) + 200
        if est_samples > 10000:
            messagebox.showwarning(
                "ESP32 RAM Buffer Exceeded",
                f"Estimated sample count ({est_samples:,}) exceeds ESP32's 10,000-sample RAM limit.\n\n"
                "Please shorten durations or lower Sample Rate (e.g., 500 Hz) so total samples stay <= 10,000.",
            )
            return

        if self.var_save_cfg.get():
            save_r_ref_to_config(r_ref)

        self._set_busy(True, "● PULSING", "accent_amber")
        self.ui_queue.put(("status", ("Connecting to ESP32...", 5)))
        threading.Thread(target=self._worker_run_pulse, args=params, daemon=True).start()

    def _worker_run_pulse(
        self,
        r_ref: float,
        temp_c: Optional[float],
        soc_pct: Optional[float],
        ocv_s: float,
        pulse_s: float,
        relax_s: float,
        rate_hz: int,
    ) -> None:
        try:
            port = self._resolve_selected_port()
            baud = int(self.var_baud.get().strip())
            ocv_ms = int(round(ocv_s * 1000))
            pulse_ms = int(round(pulse_s * 1000))
            relax_ms = int(round(relax_s * 1000))
            period_us = max(100, int(round(1_000_000 / rate_hz)))
            total_s = ocv_s + pulse_s + relax_s

            self.log(
                f"Starting ESP32 pulse on {port} (R_ref={r_ref:.2f} Ohm, "
                f"OCV={ocv_s:.1f}s -> Pulse={pulse_s:.1f}s -> Relax={relax_s:.1f}s @ {rate_hz} Hz)"
            )

            stop_timer = threading.Event()

            def _progress_ticker() -> None:
                t0 = time.monotonic()
                while not stop_timer.is_set():
                    elapsed = time.monotonic() - t0
                    if elapsed < ocv_s:
                        phase_msg = f"Phase 0/2: Measuring High-Z OCV ({elapsed:.1f}/{ocv_s:.1f}s)..."
                    elif elapsed < ocv_s + pulse_s:
                        phase_msg = f"Phase 1/2: Drawing Square Current Pulse via R_ref={r_ref:.1f}Ω ({elapsed - ocv_s:.1f}/{pulse_s:.1f}s)..."
                    elif elapsed < total_s:
                        phase_msg = f"Phase 2/2: Recording Relaxation Recovery ({elapsed - ocv_s - pulse_s:.1f}/{relax_s:.1f}s)..."
                    else:
                        phase_msg = "Streaming telemetry from ESP32..."
                    pct = min(82.0, 10.0 + (elapsed / max(total_s, 0.1)) * 72.0)
                    self.ui_queue.put(("status", (phase_msg, pct)))
                    time.sleep(0.15)

            ticker = threading.Thread(target=_progress_ticker, daemon=True)
            ticker.start()
            try:
                df, hw_meta = trigger_and_acquire_esp32(
                    port=port,
                    baud_rate=baud,
                    ocv_ms=ocv_ms,
                    pulse_ms=pulse_ms,
                    relax_ms=relax_ms,
                    sample_period_us=period_us,
                    r_ref_ohm=r_ref,
                )
            finally:
                stop_timer.set()
                ticker.join(timeout=0.5)

            self.log(f"Acquired {len(df)} samples from ESP32. Running 1-RC / 2-RC / EIS / DRT extraction...")
            self.ui_queue.put(("status", ("Extracting Randles, 2-RC, EIS & DRT parameters...", 88)))

            extra_meta: Dict[str, Any] = {
                "source": "esp32_gui",
                "port": port,
                "r_ref_ohm": r_ref,
                **hw_meta,
            }
            if temp_c is not None:
                extra_meta["temperature_c"] = temp_c
            if soc_pct is not None:
                extra_meta["soc_pct"] = soc_pct

            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            run_dir = RUNS_DIR / f"{stamp}_r{int(round(r_ref))}"
            params_obj, curves = extract_randles_parameters(df, r_ref_ohm=r_ref, fit_eis=True)
            saved = save_all_run_outputs(params_obj, curves, run_dir=run_dir, stem="pulse", extra_meta=extra_meta)

            self.log(
                f"Done! V_OCV={params_obj.v_ocv_v:.4f}V, R_s={params_obj.r_s_ohm:.3f}Ω, "
                f"R_ct={params_obj.r_ct_ohm:.3f}Ω, C_dl={params_obj.c_dl_farad * 1000:.3f}mF"
            )
            self.ui_queue.put(("status", (f"Measurement complete -> {run_dir.name}", 100)))
            self.ui_queue.put(("done_run", {"run_dir": run_dir, "params": params_obj, "saved": saved, "extra": extra_meta}))
        except Exception as exc:
            self.ui_queue.put(("error", str(exc)))

    def on_run_simulation(self) -> None:
        if self.is_busy:
            return
        try:
            r_ref, temp_c, soc_pct, *_ = self._parse_inputs()
        except ValueError as exc:
            messagebox.showwarning("Invalid Input", str(exc))
            return

        self._set_busy(True, "● SIMULATING", "accent_blue")
        self.ui_queue.put(("status", ("Generating synthetic battery pulse & running extraction...", 35)))
        threading.Thread(target=self._worker_run_simulation, args=(r_ref, temp_c, soc_pct), daemon=True).start()

    def _worker_run_simulation(self, r_ref: float, temp_c: Optional[float], soc_pct: Optional[float]) -> None:
        try:
            df = generate_synthetic_pulse_df(r_ref_ohm=r_ref)
            self.log(f"Generated synthetic Randles pulse ({len(df)} samples) with R_ref={r_ref:.2f} Ohm.")
            self.ui_queue.put(("status", ("Extracting 1-RC, 2-RC, EIS & DRT parameters...", 75)))

            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            run_dir = RUNS_DIR / f"{stamp}_sim_r{int(round(r_ref))}"
            extra_meta: Dict[str, Any] = {"source": "gui_simulation", "r_ref_ohm": r_ref}
            if temp_c is not None:
                extra_meta["temperature_c"] = temp_c
            if soc_pct is not None:
                extra_meta["soc_pct"] = soc_pct

            params_obj, curves = extract_randles_parameters(df, r_ref_ohm=r_ref, fit_eis=True)
            saved = save_all_run_outputs(params_obj, curves, run_dir=run_dir, stem="pulse", extra_meta=extra_meta)

            self.log(
                f"Simulation saved to {run_dir}. R_s={params_obj.r_s_ohm:.3f}Ω, R_ct={params_obj.r_ct_ohm:.3f}Ω"
            )
            self.ui_queue.put(("status", (f"Simulation complete -> {run_dir.name}", 100)))
            self.ui_queue.put(("done_run", {"run_dir": run_dir, "params": params_obj, "saved": saved, "extra": extra_meta}))
        except Exception as exc:
            self.ui_queue.put(("error", str(exc)))

    def on_analyze_csv(self) -> None:
        if self.is_busy:
            return
        try:
            r_ref, temp_c, soc_pct, *_ = self._parse_inputs()
        except ValueError as exc:
            messagebox.showwarning("Invalid Input", str(exc))
            return

        csv_path = filedialog.askopenfilename(
            title="Select Battery Pulse CSV",
            initialdir=str(RUNS_DIR if RUNS_DIR.exists() else PROJECT_ROOT),
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not csv_path:
            return

        self._set_busy(True, "● ANALYZING CSV", "accent_blue")
        self.ui_queue.put(("status", (f"Analyzing {Path(csv_path).name}...", 40)))
        threading.Thread(
            target=self._worker_analyze_csv, args=(Path(csv_path), r_ref, temp_c, soc_pct), daemon=True
        ).start()

    def _worker_analyze_csv(
        self, csv_path: Path, r_ref: float, temp_c: Optional[float], soc_pct: Optional[float]
    ) -> None:
        try:
            df = pd.read_csv(csv_path, comment="#")
            self.log(f"Loaded CSV '{csv_path.name}' ({len(df)} rows). Re-extracting with R_ref={r_ref:.2f} Ohm...")
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            run_dir = RUNS_DIR / f"{stamp}_csv_r{int(round(r_ref))}"
            extra_meta: Dict[str, Any] = {"source": f"csv:{csv_path.name}", "r_ref_ohm": r_ref}
            if temp_c is not None:
                extra_meta["temperature_c"] = temp_c
            if soc_pct is not None:
                extra_meta["soc_pct"] = soc_pct

            params_obj, curves = extract_randles_parameters(df, r_ref_ohm=r_ref, fit_eis=True)
            saved = save_all_run_outputs(params_obj, curves, run_dir=run_dir, stem="pulse", extra_meta=extra_meta)
            self.log(f"CSV analysis saved -> {run_dir}")
            self.ui_queue.put(("status", (f"Analysis complete -> {run_dir.name}", 100)))
            self.ui_queue.put(("done_run", {"run_dir": run_dir, "params": params_obj, "saved": saved, "extra": extra_meta}))
        except Exception as exc:
            self.ui_queue.put(("error", str(exc)))

    # ------------------------------------------------------------------
    # Results Loading, Display & Navigation
    # ------------------------------------------------------------------
    def _on_run_completed(self, result: Dict[str, Any]) -> None:
        self._set_busy(False)
        run_dir: Path = result["run_dir"]
        self.refresh_runs_list(select_run_dir=run_dir)
        self._load_run_into_results(run_dir)
        if self.var_auto_switch.get():
            self.notebook.select(self.tab_results)

    def refresh_runs_list(self, select_latest: bool = False, select_run_dir: Optional[Path] = None) -> None:
        self.run_map.clear()
        if not RUNS_DIR.exists():
            self.cmb_runs["values"] = []
            return

        dirs = sorted(
            [p for p in RUNS_DIR.iterdir() if p.is_dir() and any(p.glob("*_params.json"))],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        labels: List[str] = []
        for d in dirs:
            labels.append(d.name)
            self.run_map[d.name] = d

        self.cmb_runs["values"] = labels
        if not labels:
            self.var_run_select.set("")
            return

        if select_run_dir and select_run_dir.name in self.run_map:
            self.var_run_select.set(select_run_dir.name)
            self._load_run_into_results(select_run_dir)
        elif select_latest or self.var_run_select.get() not in self.run_map:
            self.var_run_select.set(labels[0])
            self._load_run_into_results(self.run_map[labels[0]])

    def on_select_run(self) -> None:
        name = self.var_run_select.get()
        if name in self.run_map:
            self._load_run_into_results(self.run_map[name])

    def _load_run_into_results(self, run_dir: Path) -> None:
        json_files = sorted(run_dir.glob("*_params.json"))
        plot_files = sorted(run_dir.glob("*_plot.png"))
        if not json_files:
            return

        json_path = json_files[0]
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as exc:
            self.log(f"Could not read {json_path.name}: {exc}")
            return

        self.current_run_dir = run_dir
        self.current_json_path = json_path
        self.current_plot_path = plot_files[0] if plot_files else None

        def _f(key: str, default: float = 0.0) -> float:
            val = data.get(key)
            return float(val) if val is not None else default

        v_ocv = _f("v_ocv_v")
        v_min = _f("v_min_pulse_v")
        dv_mv = _f("max_voltage_drop_mv")
        i_ma = _f("i_pulse_mean_ma")
        r_ref = _f("r_ref_ohm")
        r_s = _f("r_s_ohm")
        r_ct = _f("r_ct_ohm")
        r_dc = _f("r_dc_total_ohm")
        c_dl = _f("c_dl_farad")
        r2 = _f("r_squared_2rc_relax")

        self.metric_vars["v_ocv"][0].set(f"{v_ocv:.4f} V")
        self.metric_vars["v_ocv"][1].set(f"Min: {v_min:.4f} V  |  ΔV: {dv_mv:.1f} mV")

        self.metric_vars["i_pulse"][0].set(f"{i_ma:.2f} mA")
        self.metric_vars["i_pulse"][1].set(f"R_ref used: {r_ref:.2f} Ω")

        self.metric_vars["r_s"][0].set(f"{r_s:.3f} Ω")
        self.metric_vars["r_s"][1].set(f"R_DC Total: {r_dc:.3f} Ω")

        self.metric_vars["r_ct"][0].set(f"{r_ct:.3f} Ω")
        self.metric_vars["r_ct"][1].set(f"Relax R_ct: {_f('r_ct_relax_ohm'):.3f} Ω")

        self.metric_vars["c_dl"][0].set(f"{c_dl * 1000.0:.3f} mF")
        self.metric_vars["c_dl"][1].set(f"τ = {_f('tau_sec'):.4f} s  |  Relax τ: {_f('tau_relax_sec'):.4f} s")

        self.metric_vars["two_rc"][0].set(f"{_f('tau1_fast_sec') * 1000:.1f} ms / {_f('tau2_slow_sec'):.3f} s")
        self.metric_vars["two_rc"][1].set(
            f"R1={_f('r1_fast_ohm'):.2f}Ω  R2={_f('r2_slow_ohm'):.2f}Ω  R²={r2:.4f}"
        )

        eis_r0 = data.get("eis_r0_ohm")
        eis_r1 = data.get("eis_r1_ohm")
        if eis_r0 is not None and eis_r1 is not None:
            self.metric_vars["eis"][0].set(f"{float(eis_r0):.2f} / {float(eis_r1):.2f} Ω")
            self.metric_vars["eis"][1].set(
                f"Min Phase: {_f('eis_min_phase_deg'):.1f}° @ {_f('eis_peak_phase_freq_hz'):.2f} Hz"
            )
        else:
            self.metric_vars["eis"][0].set("N/A")
            self.metric_vars["eis"][1].set(f"Harmonics: {int(_f('eis_harmonic_count'))}")

        self.metric_vars["energy"][0].set(f"{_f('pulse_charge_mc'):.2f} mC")
        self.metric_vars["energy"][1].set(
            f"E: {_f('pulse_energy_mj'):.2f} mJ  |  P_max: {_f('max_theoretical_power_mw'):.1f} mW"
        )

        self.var_diag_summary.set(
            f"Cell rested at {v_ocv:.3f} V  |  {i_ma:.1f} mA square pulse caused {dv_mv:.1f} mV drop  |  "
            f"Total R_DC = {r_dc:.2f} Ω ({r_s:.2f} Ω Ohmic + {r_ct:.2f} Ω Kinetic)  |  2-RC fit R² = {r2:.4f}"
        )

        src = data.get("source", "measurement")
        temp = data.get("temperature_c")
        extra_bits = [f"Folder: {run_dir.name}", f"Source: {src}"]
        if temp is not None:
            extra_bits.append(f"Temp: {temp} °C")
        drt1 = data.get("drt_peak1_tau_sec")
        drt2 = data.get("drt_peak2_tau_sec")
        if drt1 is not None and drt2 is not None:
            extra_bits.append(f"DRT Peaks: {float(drt1):.4f}s, {float(drt2):.4f}s")
        self.var_run_meta.set("  |  ".join(extra_bits))

        if self.current_plot_path and self.current_plot_path.exists():
            self._pil_image = Image.open(self.current_plot_path)
            self._render_plot_preview()
        else:
            self._pil_image = None
            self.lbl_plot.configure(image="", text="No *_plot.png found in this run folder.")

    def _render_plot_preview(self) -> None:
        if self._pil_image is None:
            return
        w = max(self.lbl_plot.winfo_width(), 600)
        h = max(self.lbl_plot.winfo_height(), 300)
        img_w, img_h = self._pil_image.size
        scale = min(w / img_w, h / img_h)
        new_size = (max(1, int(img_w * scale)), max(1, int(img_h * scale)))
        resized = self._pil_image.resize(new_size, Image.Resampling.LANCZOS)
        self._tk_image = ImageTk.PhotoImage(resized)
        self.lbl_plot.configure(image=self._tk_image, text="")

    def on_open_plot(self) -> None:
        if self.current_plot_path and self.current_plot_path.exists():
            os.startfile(str(self.current_plot_path))  # type: ignore[attr-defined]
        else:
            messagebox.showinfo("No Plot", "No diagnostic plot PNG is available for the selected run.")

    def on_open_folder(self) -> None:
        target = self.current_run_dir if self.current_run_dir and self.current_run_dir.exists() else RUNS_DIR
        target.mkdir(parents=True, exist_ok=True)
        os.startfile(str(target))  # type: ignore[attr-defined]

    def on_open_json(self) -> None:
        if self.current_json_path and self.current_json_path.exists():
            os.startfile(str(self.current_json_path))  # type: ignore[attr-defined]
        else:
            messagebox.showinfo("No JSON", "No parameter JSON file is available for the selected run.")


def main() -> None:
    parser = argparse.ArgumentParser(description="ESP32 Battery Pulse & EIS Parameterization Desktop GUI")
    parser.add_argument(
        "--syntax-check",
        action="store_true",
        help="Instantiate the GUI headlessly to verify widgets, config, and run history, then exit 0.",
    )
    args = parser.parse_args()

    root = tk.Tk()
    if args.syntax_check:
        root.withdraw()
    app = BatteryPulseGUI(root)
    if args.syntax_check:
        root.update_idletasks()
        assert len(app.metric_vars) == 8
        assert len(app.notebook.tabs()) == 4
        print("GUI_OK")
        root.destroy()
        sys.exit(0)
    root.mainloop()


if __name__ == "__main__":
    main()
