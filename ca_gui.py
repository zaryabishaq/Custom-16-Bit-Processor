#!/usr/bin/env python3
"""
Graphical front end for the Custom 16-bit Processor
=====================================================
Authors: Zaryab Ishaq and Rana Bilal

DARK THEME + ANIMATED EDITION
This file only ADDS a window. It imports ca_processor.py and uses its
assemble() and Simulator exactly as they are -- ca_processor.py is not changed.

New in this version
  * Dark colour theme for every widget (tabs, tables, editor, scrollbars ...)
  * Hover effects: buttons, tabs, table headings, table rows, register boxes,
    the source editor border
  * Animations: window fade-in, registers / PC / IR / flags flash when they
    change and fade back, the next-instruction row pulses, new trace rows
    flash, a pulsing status LED while Auto-step is running

Run:   python ca_gui.py        (needs only Python 3 with tkinter; graphs need
                                the PNG files in graphs/, already included)
"""
import math
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path

import ca_processor as ca

BASE = Path(__file__).resolve().parent

# name shown in the list, .asm file, expected memory values (same as ca_processor.main)
PROGRAMS = [
    ("Program 1 - sum and difference", "program1.asm", {200: 301, 201: 0xFFF3}),
    ("Program 2 - N x 7", "program2.asm", {250: 35}),
    ("Program 3 - count of 25", "program3.asm", {251: 2}),
    ("Program 3 (optimized)", "program3_optimized.asm", {251: 2}),
    ("SWAP demo", "swap_demo.asm", {200: 20, 201: 10}),
]
GRAPHS = [
    ("Total cycles per program", "bar_cycles_per_program.png"),
    ("Program 3: original vs optimized", "bar_optimized_vs_original.png"),
    ("Instruction mix of Program 3", "pie_instruction_mix_p3.png"),
    ("Cycles vs memory cost M", "line_cycles_vs_memory_cost.png"),
]

# ---------------------------------------------------------------------------
# Colour palette (dark)
# ---------------------------------------------------------------------------
BG       = "#0f1117"   # window background
PANEL    = "#171a23"   # tables / editor background
PANEL_ALT = "#1c2030"  # alternate table row
PANEL2   = "#1e2230"   # buttons, entry fields, register boxes
BORDER   = "#2a2f3f"
FG       = "#e6e8ef"
MUTED    = "#8a90a5"
ACCENT   = "#4cc2ff"
ACCENT_DIM = "#2a7fb0"
GOOD     = "#3ddc84"
WARN     = "#ffb454"
BAD      = "#ff5c6c"
HOVER_ROW = "#2b3550"
SELECT   = "#2f4f7f"
FLASH_BG = "#2f6fb5"   # register / new trace row flash colour
CUR_BRIGHT = "#8a6d1a"  # next-instruction row pulse (bright)
CUR_BASE   = "#4a3c10"  # next-instruction row (settled)


def _mix(c0, c1, t):
    """Blend two '#rrggbb' colours; t=0 -> c0, t=1 -> c1."""
    a = [int(c0[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


# ---------------------------------------------------------------------------
# Logic layer (no widgets) -- wraps ca_processor so the window stays simple
# ---------------------------------------------------------------------------
class Session:
    def __init__(self):
        self.sim = None
        self.listing = []
        self.expected = {}

    def load(self, lines, memory_cost, expected=None):
        words, listing, data, _labels = ca.assemble(lines)
        self.sim = ca.Simulator(words, data, memory_cost=memory_cost)
        self.listing = listing
        self.expected = expected or {}

    @property
    def halted(self):
        return self.sim is None or self.sim.halted

    def step(self):
        """Execute one instruction. Returns the new trace entry or None."""
        if self.halted:
            return None
        before = len(self.sim.trace)
        self.sim.step()
        return self.sim.trace[before] if len(self.sim.trace) > before else None

    def run_all(self, limit=10000):
        n = 0
        while not self.halted and n < limit:
            self.step()
            n += 1
        if not self.halted:
            raise RuntimeError("Program did not halt (check the jump targets).")

    def checks(self):
        """List of (address, got, want, ok) for the expected memory values."""
        out = []
        for addr, want in self.expected.items():
            got = self.sim.memory[addr]
            out.append((addr, got, want, got == want))
        return out


def run_silent(filename, memory_cost):
    lines = ca.load_program(filename)
    words, _listing, data, _labels = ca.assemble(lines)
    sim = ca.Simulator(words, data, memory_cost=memory_cost)
    sim.run()
    return sim


# ---------------------------------------------------------------------------
# Window
# ---------------------------------------------------------------------------
class App(tk.Tk):
    MONO = ("Consolas", 10)

    def __init__(self):
        super().__init__()
        self.title("Custom 16-bit Processor - Assembler and Simulator")
        self.geometry("1280x800")
        self.minsize(1100, 700)
        self.configure(bg=BG)
        self.session = Session()
        self.prev_regs = [0] * 8
        self.auto_job = None
        self.graph_img = None
        self._graph_cache = {}
        self._graph_job = None
        self.perf_ready = False
        # animation bookkeeping
        self._jobs = {}          # key -> after() id of a running fade
        self._hov = {}           # tree -> {"iid":..., "tags":...}
        self._tag_n = 0
        self._led_phase = 0.0
        self.val_labels = []     # PC / IR / Z / N / state labels that flash

        self._style()
        self._header()
        self._controls()
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        self._build_sim_tab()
        self._build_trace_tab()
        self._build_perf_tab()
        self.tabs.bind("<<NotebookTabChanged>>", self._tab_changed)
        self.status = tk.StringVar(value="Choose a program and press Assemble.")
        ttk.Label(self, textvariable=self.status, style="Status.TLabel",
                  anchor="w", padding=(8, 4)).pack(fill="x", side="bottom")
        self.on_program_change()
        self._led_tick()
        self._fade_in()

    # -- generic animation helpers -------------------------------------------
    def fade(self, key, apply, c0, c1, steps=14, delay=28):
        """Animate apply(colour) from c0 to c1 (ease-out). A new fade with the
        same key replaces the old one."""
        old = self._jobs.pop(key, None)
        if old is not None:
            self.after_cancel(old)

        def tick(i):
            t = i / steps
            apply(_mix(c0, c1, 1 - (1 - t) ** 2))
            if i < steps:
                self._jobs[key] = self.after(delay, lambda: tick(i + 1))
            else:
                self._jobs.pop(key, None)
        tick(0)

    def cancel_fades(self):
        for job in self._jobs.values():
            self.after_cancel(job)
        self._jobs.clear()

    def _fade_in(self, step=0):
        """Window fades in when the program starts."""
        try:
            self.attributes("-alpha", min(1.0, step / 12))
        except tk.TclError:
            return
        if step < 12:
            self.after(25, lambda: self._fade_in(step + 1))

    # -- hover for table rows ------------------------------------------------
    def enable_hover(self, tree):
        tree.tag_configure("hover", background=HOVER_ROW)
        tree.tag_configure("odd", background=PANEL_ALT)
        tree.tag_configure("even", background=PANEL)
        self._hov[tree] = {"iid": None, "tags": ()}
        tree.bind("<Motion>", lambda e, t=tree: self._hover_move(t, e))
        tree.bind("<Leave>", lambda e, t=tree: self._hover_restore(t))

    def _hover_restore(self, tree):
        st = self._hov.get(tree)
        if st and st["iid"] is not None:
            if tree.exists(st["iid"]):
                tree.item(st["iid"], tags=st["tags"])
            st["iid"] = None

    def _hover_move(self, tree, event):
        st = self._hov[tree]
        iid = tree.identify_row(event.y)
        if iid == st["iid"]:
            return
        self._hover_restore(tree)
        if iid and "current" not in tree.item(iid, "tags"):
            st["iid"], st["tags"] = iid, tree.item(iid, "tags")
            tree.item(iid, tags=("hover",))

    @staticmethod
    def stripe(n):
        return "odd" if n % 2 else "even"

    # -- look ----------------------------------------------------------------
    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass

        # drop-down list of the comboboxes
        self.option_add("*TCombobox*Listbox.background", PANEL2)
        self.option_add("*TCombobox*Listbox.foreground", FG)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT_DIM)
        self.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

        st.configure(".", background=BG, foreground=FG, bordercolor=BORDER,
                     lightcolor=BORDER, darkcolor=BORDER, troughcolor=PANEL,
                     focuscolor=BG, font=("Segoe UI", 9))
        st.configure("TFrame", background=BG)
        st.configure("TLabel", background=BG, foreground=FG)
        st.configure("Title.TLabel", font=("Segoe UI", 16, "bold"), foreground=ACCENT)
        st.configure("Muted.TLabel", foreground=MUTED)
        st.configure("Good.TLabel", foreground=GOOD)
        st.configure("Big.TLabel", font=("Consolas", 11, "bold"), foreground=ACCENT)
        st.configure("Status.TLabel", background=PANEL, foreground=MUTED)
        st.configure("TLabelframe", background=BG, bordercolor=BORDER,
                     lightcolor=BORDER, darkcolor=BORDER)
        st.configure("TLabelframe.Label", background=BG, foreground=ACCENT,
                     font=("Segoe UI", 9, "bold"))

        # buttons (hover = 'active', click = 'pressed')
        st.configure("TButton", background=PANEL2, foreground=FG, bordercolor=BORDER,
                     padding=(10, 4), relief="flat", focusthickness=0)
        st.map("TButton",
               background=[("pressed", "#39425e"), ("active", "#2b3248")],
               bordercolor=[("active", ACCENT)],
               foreground=[("active", "#ffffff")])
        st.configure("Accent.TButton", background=ACCENT_DIM, foreground="#ffffff",
                     bordercolor=ACCENT_DIM, padding=(10, 4), font=("Segoe UI", 9, "bold"))
        st.map("Accent.TButton",
               background=[("pressed", "#1f6f9a"), ("active", ACCENT)],
               foreground=[("active", "#06121a")], bordercolor=[("active", "#ffffff")])
        st.configure("Danger.TButton", background="#8f3340", foreground="#ffffff",
                     bordercolor="#8f3340", padding=(10, 4))
        st.map("Danger.TButton",
               background=[("pressed", "#b83a4a"), ("active", "#d94a5c")],
               bordercolor=[("active", "#ffffff")])

        # tabs
        st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(2, 4, 0, 0))
        st.configure("TNotebook.Tab", background=PANEL, foreground=MUTED,
                     padding=(16, 7), borderwidth=0, font=("Segoe UI", 10, "bold"))
        st.map("TNotebook.Tab",
               background=[("selected", ACCENT_DIM), ("active", "#262b3b")],
               foreground=[("selected", "#ffffff"), ("active", FG)])

        # tables
        def fixed(option):      # works around the Tk 8.6.9 tag-colour bug
            return [e for e in st.map("Treeview", query_opt=option)
                    if e[:2] != ("!disabled", "!selected")]
        st.configure("Treeview", rowheight=22, font=self.MONO, background=PANEL,
                     fieldbackground=PANEL, foreground=FG, bordercolor=BORDER)
        st.map("Treeview",
               foreground=[("selected", "#ffffff")] + fixed("foreground"),
               background=[("selected", SELECT)] + fixed("background"))
        st.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"), background="#222740",
                     foreground=ACCENT, relief="flat", bordercolor=BORDER)
        st.map("Treeview.Heading", background=[("active", "#2f3654")],
               foreground=[("active", "#ffffff")])

        # entry-like widgets
        st.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2, foreground=FG,
                     arrowcolor=ACCENT, bordercolor=BORDER, selectbackground=PANEL2,
                     selectforeground=FG)
        st.map("TCombobox", fieldbackground=[("readonly", PANEL2)],
               foreground=[("readonly", FG)], background=[("active", "#2b3248")],
               bordercolor=[("active", ACCENT), ("focus", ACCENT)],
               selectbackground=[("readonly", PANEL2)], selectforeground=[("readonly", FG)])
        st.configure("TSpinbox", fieldbackground=PANEL2, background=PANEL2, foreground=FG,
                     arrowcolor=ACCENT, bordercolor=BORDER)
        st.map("TSpinbox", bordercolor=[("active", ACCENT), ("focus", ACCENT)],
               background=[("active", "#2b3248")])

        # scrollbars
        for orient in ("Vertical", "Horizontal"):
            st.configure(f"{orient}.TScrollbar", background="#2b3248", troughcolor=PANEL,
                         bordercolor=PANEL, arrowcolor=ACCENT, relief="flat")
            st.map(f"{orient}.TScrollbar", background=[("pressed", ACCENT), ("active", ACCENT_DIM)])

    def _header(self):
        f = ttk.Frame(self, padding=(10, 8, 10, 2))
        f.pack(fill="x")
        ttk.Label(f, text="Custom 16-bit Processor - Assembler and Simulator",
                  style="Title.TLabel").pack(anchor="w")
        ttk.Label(f, text="Zaryab Ishaq  |  Rana Bilal"
                          f"  |  K={ca.K}  M={ca.M_DEFAULT}  N={ca.N_LOOP}",
                  style="Muted.TLabel").pack(anchor="w")
        tk.Frame(self, height=2, bg=ACCENT_DIM).pack(fill="x", padx=10, pady=(4, 0))

    def _controls(self):
        f = ttk.Frame(self, padding=(10, 6))
        f.pack(fill="x")
        ttk.Label(f, text="Program:").pack(side="left")
        self.prog_var = tk.StringVar(value=PROGRAMS[0][0])
        box = ttk.Combobox(f, textvariable=self.prog_var, state="readonly", width=32,
                           values=[p[0] for p in PROGRAMS])
        box.pack(side="left", padx=(4, 12))
        box.bind("<<ComboboxSelected>>", lambda e: self.on_program_change())
        ttk.Label(f, text="Memory cost M:").pack(side="left")
        self.m_var = tk.IntVar(value=ca.M_DEFAULT)
        ttk.Spinbox(f, from_=1, to=5, width=3, textvariable=self.m_var).pack(side="left", padx=(4, 12))
        for text, cmd, style in [("Assemble", self.assemble_clicked, "Accent.TButton"),
                                 ("Step", self.step_clicked, "TButton"),
                                 ("Run", self.run_clicked, "Accent.TButton"),
                                 ("Auto-step", self.auto_clicked, "TButton"),
                                 ("Stop", self.stop_auto, "Danger.TButton"),
                                 ("Reset", self.assemble_clicked, "TButton")]:
            ttk.Button(f, text=text, command=cmd, style=style, cursor="hand2").pack(side="left", padx=2)
        ttk.Label(f, text="  Speed:").pack(side="left")
        self.speed = tk.Scale(f, from_=50, to=1000, orient="horizontal", length=120,
                              showvalue=False, bg=BG, fg=FG, troughcolor=PANEL2,
                              activebackground=ACCENT, highlightthickness=0, bd=0,
                              sliderrelief="flat", cursor="hand2")
        self.speed.set(300)
        self.speed.pack(side="left")
        ttk.Label(f, text="(ms per step)", style="Muted.TLabel").pack(side="left")

        # status LED (pulses green while Auto-step runs, red when halted)
        self.led_text = tk.StringVar(value="Ready")
        ttk.Label(f, textvariable=self.led_text, style="Muted.TLabel").pack(side="right")
        self.led = tk.Canvas(f, width=18, height=18, bg=BG, highlightthickness=0)
        self.led_dot = self.led.create_oval(3, 3, 15, 15, fill=ACCENT_DIM, outline="")
        self.led.pack(side="right", padx=(0, 4))

    def _led_tick(self):
        if self.auto_job is not None:
            self._led_phase += 0.35
            t = (math.sin(self._led_phase) + 1) / 2
            colour, text = _mix("#1d6b3f", GOOD, t), "Running"
        elif self.session.sim is not None and self.session.halted:
            colour, text = BAD, "Halted"
        else:
            colour, text = ACCENT_DIM, "Ready"
        self.led.itemconfigure(self.led_dot, fill=colour)
        self.led_text.set(text)
        self.after(50, self._led_tick)

    # -- small helpers to build styled widgets --------------------------------
    def _value_label(self, parent, var, row, col=1):
        lbl = tk.Label(parent, textvariable=var, font=("Consolas", 11), bg=BG, fg=FG, anchor="w")
        lbl.grid(row=row, column=col, sticky="w", padx=6)
        self.val_labels.append(lbl)
        return lbl

    def _set_value(self, key, lbl, var, text):
        """Update a value label; flash it if the text changed."""
        if var.get() != text:
            var.set(text)
            self.fade(("val", key), lambda c, l=lbl: l.configure(fg=c), WARN, FG)

    # -- Simulator tab -------------------------------------------------------
    def _build_sim_tab(self):
        tab = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(tab, text="  Simulator  ")
        tab.columnconfigure(0, weight=3)
        tab.columnconfigure(1, weight=3)
        tab.columnconfigure(2, weight=2)
        tab.rowconfigure(0, weight=1)

        # assembly source (editable)
        src = ttk.LabelFrame(tab, text=" Assembly source (editable) ", padding=4)
        src.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        src.rowconfigure(0, weight=1); src.columnconfigure(0, weight=1)
        self.source = tk.Text(src, font=self.MONO, width=34, undo=True, wrap="none",
                              bg=PANEL, fg=FG, insertbackground=ACCENT, selectbackground=SELECT,
                              relief="flat", highlightthickness=1, highlightbackground=BORDER,
                              highlightcolor=ACCENT, padx=6, pady=4)
        self.source.bind("<Enter>", lambda e: self.source.configure(highlightbackground=ACCENT_DIM))
        self.source.bind("<Leave>", lambda e: self.source.configure(highlightbackground=BORDER))
        sb = ttk.Scrollbar(src, command=self.source.yview)
        self.source.configure(yscrollcommand=sb.set)
        self.source.grid(row=0, column=0, sticky="nsew"); sb.grid(row=0, column=1, sticky="ns")

        # listing
        lst = ttk.LabelFrame(tab, text=" Machine code listing (next instruction highlighted) ", padding=4)
        lst.grid(row=0, column=1, sticky="nsew", padx=(0, 6))
        lst.rowconfigure(0, weight=1); lst.columnconfigure(0, weight=1)
        self.listing = ttk.Treeview(lst, columns=("addr", "code", "src"), show="headings", height=18)
        for c, t, w in [("addr", "Addr", 50), ("code", "Code", 60), ("src", "Source", 170)]:
            self.listing.heading(c, text=t); self.listing.column(c, width=w, anchor="w")
        self.enable_hover(self.listing)
        self.listing.tag_configure("current", background=CUR_BASE, foreground="#ffe9a8")
        sb2 = ttk.Scrollbar(lst, command=self.listing.yview)
        self.listing.configure(yscrollcommand=sb2.set)
        self.listing.grid(row=0, column=0, sticky="nsew"); sb2.grid(row=0, column=1, sticky="ns")

        # right column: CPU state + memory
        right = ttk.Frame(tab)
        right.grid(row=0, column=2, sticky="nsew")
        right.rowconfigure(1, weight=1); right.columnconfigure(0, weight=1)

        cpu = ttk.LabelFrame(right, text=" Processor state ", padding=6)
        cpu.grid(row=0, column=0, sticky="ew")
        self.reg_vars, self.reg_labels = [], []
        for i in range(8):
            ttk.Label(cpu, text=f"R{i}", style="Big.TLabel").grid(row=i, column=0, sticky="w")
            v = tk.StringVar(value="0      0x0000")
            lbl = tk.Label(cpu, textvariable=v, font=("Consolas", 11), width=18, anchor="w",
                           bg=PANEL2, fg=FG, relief="flat", highlightthickness=1,
                           highlightbackground=BORDER)
            lbl.grid(row=i, column=1, padx=6, pady=1, sticky="w")
            lbl.bind("<Enter>", lambda e, l=lbl: l.configure(highlightbackground=ACCENT))
            lbl.bind("<Leave>", lambda e, l=lbl: l.configure(highlightbackground=BORDER))
            self.reg_vars.append(v); self.reg_labels.append(lbl)
        self.pc_var, self.ir_var = tk.StringVar(), tk.StringVar()
        self.z_var, self.n_var = tk.StringVar(), tk.StringVar()
        self.stat_var = tk.StringVar()
        self.value_widgets = {}
        for r, (name, var) in enumerate([("PC", self.pc_var), ("IR", self.ir_var),
                                         ("Z flag", self.z_var), ("N flag", self.n_var)], start=8):
            ttk.Label(cpu, text=name, style="Big.TLabel").grid(row=r, column=0, sticky="w")
            self.value_widgets[name] = (self._value_label(cpu, var, r), var)
        self.stat_label = tk.Label(cpu, textvariable=self.stat_var, font=("Consolas", 10),
                                   bg=BG, fg=ACCENT, justify="left", anchor="w")
        self.stat_label.grid(row=12, column=0, columnspan=2, sticky="w", pady=(6, 0))

        mem = ttk.LabelFrame(right, text=" Data memory (non-zero, 128-255) ", padding=4)
        mem.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        mem.rowconfigure(0, weight=1); mem.columnconfigure(0, weight=1)
        self.memtree = ttk.Treeview(mem, columns=("a", "d", "h"), show="headings", height=6)
        for c, t, w in [("a", "Addr", 50), ("d", "Decimal", 70), ("h", "Hex", 70)]:
            self.memtree.heading(c, text=t); self.memtree.column(c, width=w, anchor="w")
        self.enable_hover(self.memtree)
        self.memtree.grid(row=0, column=0, sticky="nsew")
        self.check_var = tk.StringVar()
        ttk.Label(mem, textvariable=self.check_var, justify="left", style="Good.TLabel",
                  font=("Consolas", 9)).grid(row=1, column=0, sticky="w", pady=(4, 0))

    # -- Trace tab -----------------------------------------------------------
    def _build_trace_tab(self):
        tab = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(tab, text="  Execution trace  ")
        tab.rowconfigure(0, weight=1); tab.columnconfigure(0, weight=1)
        cols = ["step", "pc", "ir", "instr"] + [f"r{i}" for i in range(8)] + ["z", "n", "cyc"]
        self.trace = ttk.Treeview(tab, columns=cols, show="headings")
        heads = ["Step", "PC", "IR", "Instruction"] + [f"R{i}" for i in range(8)] + ["Z", "N", "Cycles"]
        widths = [50, 45, 60, 130] + [60] * 8 + [35, 35, 65]
        for c, h, w in zip(cols, heads, widths):
            self.trace.heading(c, text=h)
            self.trace.column(c, width=w, anchor="center" if c != "instr" else "w")
        self.enable_hover(self.trace)
        sb = ttk.Scrollbar(tab, command=self.trace.yview)
        self.trace.configure(yscrollcommand=sb.set)
        self.trace.grid(row=0, column=0, sticky="nsew"); sb.grid(row=0, column=1, sticky="ns")

    # -- Performance tab -----------------------------------------------------
    def _build_perf_tab(self):
        tab = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(tab, text="  Performance  ")
        tab.columnconfigure(0, weight=1); tab.columnconfigure(1, weight=1)
        tab.rowconfigure(1, weight=1)

        top = ttk.LabelFrame(tab, text=" Summary (default M) ", padding=4)
        top.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.summary = ttk.Treeview(top, columns=("p", "i", "c", "cpi", "m"), show="headings", height=6)
        for c, t, w in [("p", "Program", 170), ("i", "Instr", 55), ("c", "Cycles", 60),
                        ("cpi", "CPI", 55), ("m", "Mem acc", 70)]:
            self.summary.heading(c, text=t); self.summary.column(c, width=w, anchor="w" if c == "p" else "center")
        self.enable_hover(self.summary)
        self.summary.pack(fill="x")
        self.saving_var = tk.StringVar()
        ttk.Label(top, textvariable=self.saving_var, style="Good.TLabel").pack(anchor="w", pady=(4, 0))

        sweep = ttk.LabelFrame(tab, text=" Total cycles for M = 1 to 5 ", padding=4)
        sweep.grid(row=0, column=1, sticky="nsew")
        self.sweep = ttk.Treeview(sweep, columns=("p", "1", "2", "3", "4", "5"), show="headings", height=6)
        self.sweep.heading("p", text="Program"); self.sweep.column("p", width=170, anchor="w")
        for m in "12345":
            self.sweep.heading(m, text=f"M={m}"); self.sweep.column(m, width=55, anchor="center")
        self.enable_hover(self.sweep)
        self.sweep.pack(fill="x")

        gf = ttk.LabelFrame(tab, text=" Graphs ", padding=6)
        gf.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(6, 0))
        gf.columnconfigure(0, weight=1); gf.rowconfigure(1, weight=1)
        bar = ttk.Frame(gf); bar.grid(row=0, column=0, sticky="w")
        self.graph_var = tk.StringVar(value=GRAPHS[0][0])
        gbox = ttk.Combobox(bar, textvariable=self.graph_var, state="readonly", width=34,
                            values=[g[0] for g in GRAPHS])
        gbox.pack(side="left")
        gbox.bind("<<ComboboxSelected>>", lambda e: self.show_graph())
        ttk.Button(bar, text="Regenerate graphs", command=self.regen_graphs,
                   cursor="hand2").pack(side="left", padx=8)
        # A canvas does not ask for the image's size, so the graph can never push
        # outside the window; it is re-fitted whenever the area changes size.
        self.graph_canvas = tk.Canvas(gf, bg=PANEL, highlightthickness=0, width=100, height=100)
        self.graph_canvas.grid(row=1, column=0, sticky="nsew", pady=4)
        self.graph_canvas.bind("<Configure>", lambda e: self._schedule_graph())

    # -- actions -------------------------------------------------------------
    def current_program(self):
        name = self.prog_var.get()
        return next(p for p in PROGRAMS if p[0] == name)

    def on_program_change(self):
        self.stop_auto()
        _name, filename, _exp = self.current_program()
        try:
            text = (BASE / "programs" / filename).read_text(encoding="utf-8")
        except OSError as err:
            messagebox.showerror("File error", str(err)); return
        self.source.delete("1.0", "end")
        self.source.insert("1.0", text.replace("\r\n", "\n"))
        self.assemble_clicked()

    def assemble_clicked(self):
        self.stop_auto()
        _name, _file, expected = self.current_program()
        lines = self.source.get("1.0", "end").splitlines()
        try:
            self.session.load(lines, int(self.m_var.get()), expected)
        except Exception as err:        # assembler errors carry a line number
            messagebox.showerror("Assembler error", str(err))
            self.status.set(f"Assembler error: {err}")
            return
        self.prev_regs = [0] * 8
        # stop old animations and put every flashing widget back to rest colours
        self.cancel_fades()
        for lbl in self.reg_labels:
            lbl.configure(bg=PANEL2)
        for lbl in self.val_labels:
            lbl.configure(fg=FG)
        for var in (self.pc_var, self.ir_var, self.z_var, self.n_var):
            var.set("")
        for tree in (self.trace, self.listing):
            self._hover_restore(tree)
        self.trace.delete(*self.trace.get_children())
        self.listing.delete(*self.listing.get_children())
        for n, (addr, word, src) in enumerate(self.session.listing):
            self.listing.insert("", "end", iid=str(addr), values=(addr, f"{word:04X}", src),
                                tags=(self.stripe(n),))
        self.refresh()
        self.status.set(f"Assembled {len(self.session.listing)} instructions. "
                        f"Press Step or Run.")

    def step_clicked(self):
        if self.session.sim is None:
            return
        if self.session.halted:
            self.status.set("Program has halted. Press Reset to run it again.")
            return
        try:
            entry = self.session.step()
        except Exception as err:
            messagebox.showerror("Simulator error", str(err)); self.stop_auto(); return
        if entry:
            iid, stripe = self._add_trace(entry)
            self._flash_row(self.trace, iid, stripe)
        self.refresh()

    def run_clicked(self):
        if self.session.sim is None or self.session.halted:
            return
        self.stop_auto()
        try:
            start = len(self.session.sim.trace)
            self.session.run_all()
        except Exception as err:
            messagebox.showerror("Simulator error", str(err)); return
        last = None
        for entry in self.session.sim.trace[start:]:
            last = self._add_trace(entry)
        if last:
            self._flash_row(self.trace, *last)
        self.refresh()

    def auto_clicked(self):
        self.stop_auto()
        self._auto_tick()

    def _auto_tick(self):
        if self.session.sim is None or self.session.halted:
            self.auto_job = None; return
        self.step_clicked()
        if not self.session.halted:
            self.auto_job = self.after(int(self.speed.get()), self._auto_tick)
        else:
            self.auto_job = None

    def stop_auto(self):
        if self.auto_job is not None:
            self.after_cancel(self.auto_job)
            self.auto_job = None

    # -- display updates -----------------------------------------------------
    def _add_trace(self, e):
        vals = [e["step"], e["pc"], f"{e['ir']:04X}", e["text"]] + e["registers"] + \
               [e["z"], e["n"], e["cycles"]]
        stripe = self.stripe(len(self.trace.get_children()))
        self._hover_restore(self.trace)
        iid = self.trace.insert("", "end", values=vals, tags=(stripe,))
        self.trace.see(iid)
        return iid, stripe

    def _flash_row(self, tree, iid, stripe):
        """New trace row lights up and fades to its normal stripe colour."""
        self._tag_n += 1
        tag = f"flash{self._tag_n}"
        target = PANEL_ALT if stripe == "odd" else PANEL
        self._hover_restore(tree)
        tree.tag_configure(tag, background=FLASH_BG)
        tree.item(iid, tags=(tag,))
        self.fade(("row", tag), lambda c: tree.tag_configure(tag, background=c),
                  FLASH_BG, target, steps=18, delay=30)

    def refresh(self):
        sim = self.session.sim
        if sim is None:
            return
        for i, value in enumerate(sim.registers):
            self.reg_vars[i].set(f"{value:<6d} 0x{value:04X}")
            if value != self.prev_regs[i]:      # register changed: flash and fade out
                self.fade(("reg", i), lambda c, l=self.reg_labels[i]: l.configure(bg=c),
                          FLASH_BG, PANEL2, steps=18, delay=30)
        self.prev_regs = list(sim.registers)
        for key, text in (("PC", f"{sim.pc}"), ("IR", f"{sim.ir:04X}"),
                          ("Z flag", str(sim.flags["Z"])), ("N flag", str(sim.flags["N"]))):
            lbl, var = self.value_widgets[key]
            self._set_value(key, lbl, var, text)
        self.stat_var.set(f"Instructions: {sim.instruction_count}\n"
                          f"Cycles:       {sim.cycles}\n"
                          f"CPI:          {sim.cpi:.2f}\n"
                          f"Mem accesses: {sim.memory_accesses}\n"
                          f"State:        {'HALTED' if sim.halted else 'running'}")
        self.stat_label.configure(fg=WARN if sim.halted else ACCENT)
        # highlight the next instruction to execute (row pulses when it moves)
        self._hover_restore(self.listing)
        for n, iid in enumerate(self.listing.get_children()):
            self.listing.item(iid, tags=(self.stripe(n),))
        if not sim.halted and self.listing.exists(str(sim.pc)):
            self.listing.item(str(sim.pc), tags=("current",))
            self.listing.see(str(sim.pc))
            self.fade("cur", lambda c: self.listing.tag_configure("current", background=c),
                      CUR_BRIGHT, CUR_BASE, steps=16, delay=30)
        # data memory
        self._hover_restore(self.memtree)
        self.memtree.delete(*self.memtree.get_children())
        n = 0
        for addr in range(128, 256):
            if sim.memory[addr]:
                v = sim.memory[addr]
                self.memtree.insert("", "end", values=(addr, v, f"0x{v:04X}"),
                                    tags=(self.stripe(n),))
                n += 1
        if sim.halted:
            lines = []
            for addr, got, want, ok in self.session.checks():
                lines.append(f"Memory[{addr}] = {got} (0x{got:04X}), expected {want}  "
                             f"{'OK' if ok else 'MISMATCH'}")
            self.check_var.set("\n".join(lines))
            if lines:
                self.status.set("Halted. " + ("All checks passed." if all(c[3] for c in self.session.checks())
                                              else "A check FAILED (edited code or different M?)."))
        else:
            self.check_var.set("")

    # -- performance ---------------------------------------------------------
    def _tab_changed(self, _event=None):
        if self.tabs.index(self.tabs.select()) == 2:
            if not self.perf_ready:
                self.fill_performance()
            self.show_graph()

    def fill_performance(self):
        self.summary.delete(*self.summary.get_children())
        self.sweep.delete(*self.sweep.get_children())
        results = {}
        for n, (name, filename, _exp) in enumerate(PROGRAMS):
            try:
                sim = run_silent(filename, ca.M_DEFAULT)
            except Exception as err:
                messagebox.showerror("Error", f"{filename}: {err}"); return
            results[name] = sim
            self.summary.insert("", "end", values=(name, sim.instruction_count, sim.cycles,
                                                   f"{sim.cpi:.2f}", sim.memory_accesses),
                                tags=(self.stripe(n),))
        p3, p3o = results[PROGRAMS[2][0]], results[PROGRAMS[3][0]]
        self.saving_var.set(f"Optimized Program 3 saves {p3.instruction_count - p3o.instruction_count} "
                            f"instructions and {p3.cycles - p3o.cycles} cycles "
                            f"({p3.cycles} -> {p3o.cycles}).")
        self._results = results
        self._m_experiment = {}
        for n, (name, filename, _exp) in enumerate(PROGRAMS[:4]):
            series = [run_silent(filename, m).cycles for m in (1, 2, 3, 4, 5)]
            self._m_experiment[name] = series
            self.sweep.insert("", "end", values=[name] + series, tags=(self.stripe(n),))
        self.perf_ready = True

    def _schedule_graph(self):
        if self._graph_job is not None:
            self.after_cancel(self._graph_job)
        self._graph_job = self.after(60, self.show_graph)

    def show_graph(self):
        """Draw the chosen graph scaled to fit the available area (never cropped)."""
        self._graph_job = None
        c = self.graph_canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w < 30 or h < 30:            # tab not on screen yet; <Configure> will call again
            return
        c.delete("all")
        title = self.graph_var.get()
        fname = next(g[1] for g in GRAPHS if g[0] == title)
        path = BASE / "graphs" / fname
        if not path.exists():
            c.create_text(w // 2, h // 2, fill=MUTED,
                          text="Graph not found. Press 'Regenerate graphs'.")
            return
        src = self._graph_cache.get(path)
        if src is None:
            src = self._graph_cache[path] = tk.PhotoImage(file=str(path))
        iw, ih = src.width(), src.height()
        scale = min((w - 8) / iw, (h - 8) / ih, 1.0)
        try:                                        # smooth resize if Pillow is installed
            from PIL import Image, ImageTk
            resample = getattr(Image, "Resampling", Image).LANCZOS
            im = Image.open(path).resize((max(1, int(iw * scale)), max(1, int(ih * scale))), resample)
            photo = ImageTk.PhotoImage(im)
        except Exception:                           # plain tkinter: pick the closest fraction
            photo = src
            for a, b in [(1, 1), (2, 3), (1, 2), (2, 5), (1, 3), (2, 7), (1, 4), (1, 5), (1, 6), (1, 8)]:
                if a / b <= scale:
                    photo = src.zoom(a) if a > 1 else src
                    photo = photo.subsample(b) if b > 1 else photo
                    break
        self.graph_img = photo                      # keep a reference
        c.create_image(w // 2, h // 2, image=photo)

    def regen_graphs(self):
        if not self.perf_ready:
            self.fill_performance()
        names = {"Program 1": PROGRAMS[0][0], "Program 2": PROGRAMS[1][0], "Program 3": PROGRAMS[2][0],
                 "Program 3 (optimized)": PROGRAMS[3][0]}
        results = {k: self._results[v] for k, v in names.items()}
        m_exp = {k: self._m_experiment[v] for k, v in names.items()}
        ca.make_graphs(results, m_exp, BASE / "graphs")
        self._graph_cache.clear()
        self.show_graph()
        self.status.set("Graphs regenerated in the graphs/ folder.")


if __name__ == "__main__":
    App().mainloop()
