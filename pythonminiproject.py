"""
Algorithm Visualizer  —  College Project
==========================================
6 sorting algorithms with live animation.
SQLite-backed Notes & Annotations system.
No external dependencies required.
Run: python algorithm_visualizer.py
"""

import tkinter as tk
from tkinter import ttk, messagebox
import random
import time
import threading
import sqlite3
import os
from datetime import datetime

# ══════════════════════════════════════════════════════════
#  COLOUR PALETTE
# ══════════════════════════════════════════════════════════
BG         = "#1C1F26"
SIDEBAR_BG = "#161920"
CARD       = "#22262F"
BORDER     = "#2E3340"
SEP        = "#252931"
TEAL       = "#2DD4BF"
ORANGE     = "#FB923C"
RED        = "#F87171"
GREEN      = "#4ADE80"
YELLOW     = "#FACC15"
TEXT_HI    = "#F1F5F9"
TEXT_MID   = "#94A3B8"
TEXT_LO    = "#475569"
BTN2       = "#2E3340"

BAR_DEFAULT = "#3A7CA5"
BAR_COMPARE = "#FB923C"
BAR_SWAP    = "#F87171"
BAR_SORTED  = "#4ADE80"
BAR_PIVOT   = "#FACC15"


# ══════════════════════════════════════════════════════════
#  DATABASE  (SQLite — built into Python, no install needed)
# ══════════════════════════════════════════════════════════
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "algo_notes.db")

class NotesDB:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        self._create_tables()

    def _create_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS runs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                algorithm   TEXT    NOT NULL,
                array_size  INTEGER NOT NULL,
                comparisons INTEGER NOT NULL,
                swaps       INTEGER NOT NULL,
                elapsed_ms  INTEGER NOT NULL,
                ran_at      TEXT    NOT NULL
            );
            CREATE TABLE IF NOT EXISTS notes (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id      INTEGER REFERENCES runs(id) ON DELETE SET NULL,
                algorithm   TEXT    NOT NULL,
                array_size  INTEGER NOT NULL,
                comparisons INTEGER NOT NULL,
                swaps       INTEGER NOT NULL,
                elapsed_ms  INTEGER NOT NULL,
                note_text   TEXT    NOT NULL,
                created_at  TEXT    NOT NULL
            );
        """)
        self.conn.commit()
        # Migration: old schema used elapsed_s — rename to elapsed_ms if needed
        for table in ("runs", "notes"):
            cols = [r[1] for r in self.conn.execute(
                f"PRAGMA table_info({table})").fetchall()]
            if "elapsed_s" in cols and "elapsed_ms" not in cols:
                self.conn.execute(
                    f"ALTER TABLE {table} RENAME COLUMN elapsed_s TO elapsed_ms")
        self.conn.commit()

    def save_run(self, algorithm, array_size, comparisons, swaps, elapsed_ms):
        cur = self.conn.execute(
            "INSERT INTO runs (algorithm, array_size, comparisons, swaps, elapsed_ms, ran_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (algorithm, array_size, comparisons, swaps, elapsed_ms,
             datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        self.conn.commit()
        return cur.lastrowid

    def save_note(self, run_id, algorithm, array_size, comparisons, swaps, elapsed_ms, text):
        self.conn.execute(
            "INSERT INTO notes "
            "(run_id, algorithm, array_size, comparisons, swaps, elapsed_ms, note_text, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (run_id, algorithm, array_size, comparisons, swaps, elapsed_ms, text,
             datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        )
        self.conn.commit()

    def get_notes(self, search=""):
        q = "%" + search + "%"
        return self.conn.execute(
            "SELECT id, algorithm, array_size, comparisons, swaps, elapsed_ms, "
            "       note_text, created_at "
            "FROM   notes "
            "WHERE  note_text LIKE ? OR algorithm LIKE ? "
            "ORDER  BY id DESC",
            (q, q)
        ).fetchall()

    def delete_note(self, note_id):
        self.conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        self.conn.commit()

    def update_note(self, note_id, new_text):
        self.conn.execute("UPDATE notes SET note_text = ? WHERE id = ?",
                          (new_text, note_id))
        self.conn.commit()

    def close(self):
        self.conn.close()


# ══════════════════════════════════════════════════════════
#  COMPLEXITY REFERENCE
# ══════════════════════════════════════════════════════════
COMPLEXITY = {
    "Bubble Sort": {
        "best": "O(n)", "avg": "O(n²)", "worst": "O(n²)",
        "space": "O(1)", "stable": "Yes",
        "desc": "Repeatedly swaps adjacent elements that are out of order. Simple to understand but slow on large inputs.",
    },
    "Selection Sort": {
        "best": "O(n²)", "avg": "O(n²)", "worst": "O(n²)",
        "space": "O(1)", "stable": "No",
        "desc": "Finds the minimum on each pass and places it at the front. Makes the fewest swaps of all O(n²) algorithms.",
    },
    "Insertion Sort": {
        "best": "O(n)", "avg": "O(n²)", "worst": "O(n²)",
        "space": "O(1)", "stable": "Yes",
        "desc": "Builds a sorted array one item at a time. Very efficient on nearly-sorted or small arrays.",
    },
    "Merge Sort": {
        "best": "O(n log n)", "avg": "O(n log n)", "worst": "O(n log n)",
        "space": "O(n)", "stable": "Yes",
        "desc": "Divide-and-conquer: splits array in half, recursively sorts both halves, then merges. Guaranteed O(n log n).",
    },
    "Quick Sort": {
        "best": "O(n log n)", "avg": "O(n log n)", "worst": "O(n²)",
        "space": "O(log n)", "stable": "No",
        "desc": "Picks a pivot, partitions elements around it, recursively sorts each partition. Fastest in practice.",
    },
    "Heap Sort": {
        "best": "O(n log n)", "avg": "O(n log n)", "worst": "O(n log n)",
        "space": "O(1)", "stable": "No",
        "desc": "Converts array into a max-heap then repeatedly extracts the maximum. In-place, guaranteed O(n log n).",
    },
}

ALGO_NAMES = list(COMPLEXITY.keys())


# ══════════════════════════════════════════════════════════
#  SORT ENGINE
#  Time is measured as pure algorithm work only —
#  animation sleep time is explicitly excluded.
# ══════════════════════════════════════════════════════════
class SortEngine:
    def __init__(self, array, callback, delay_fn):
        self.array        = array
        self.callback     = callback   # (array, highlights, phase, comps, swaps, algo_ms)
        self.delay_fn     = delay_fn   # () -> float  animation delay in ms
        self.comparisons  = 0
        self.swaps        = 0
        self._stop        = False
        self._algo_ns     = 0          # nanoseconds of pure algorithm work

    def stop(self):
        self._stop = True

    def _sleep(self):
        """Animate pause — NOT counted in algorithm time."""
        ms = self.delay_fn()
        time.sleep(ms / 1000.0)
        return self._stop

    def _emit(self, hl=None, phase=""):
        self.callback(list(self.array), hl or {}, phase,
                      self.comparisons, self.swaps,
                      self._algo_ns // 1_000_000)   # pass ms to UI

    # ── comparison/swap helpers that track work time ───────
    def _cmp(self, a, b):
        t = time.perf_counter_ns()
        result = a > b
        self._algo_ns += time.perf_counter_ns() - t
        self.comparisons += 1
        return result

    def _swap(self, arr, i, j):
        t = time.perf_counter_ns()
        arr[i], arr[j] = arr[j], arr[i]
        self._algo_ns += time.perf_counter_ns() - t
        self.swaps += 1

    # ── Bubble Sort ─────────────────────────────────────────
    def bubble_sort(self):
        a = self.array; n = len(a)
        for i in range(n):
            for j in range(n - i - 1):
                if self._stop: return
                self._emit({j: BAR_COMPARE, j+1: BAR_COMPARE},
                           f"Pass {i+1}: comparing index {j} and {j+1}")
                if self._sleep(): return
                if self._cmp(a[j], a[j+1]):
                    self._swap(a, j, j+1)
                    self._emit({j: BAR_SWAP, j+1: BAR_SWAP},
                               f"Swapped a[{j}] and a[{j+1}]")
                    if self._sleep(): return
            self._emit({k: BAR_SORTED for k in range(n-i-1, n)},
                       f"Pass {i+1} done — {i+1} element(s) in final position")
        self._emit({k: BAR_SORTED for k in range(n)}, "Sorted!")

    # ── Selection Sort ──────────────────────────────────────
    def selection_sort(self):
        a = self.array; n = len(a)
        for i in range(n):
            min_i = i
            for j in range(i+1, n):
                if self._stop: return
                self._emit({j: BAR_COMPARE, min_i: BAR_PIVOT},
                           f"Scanning from index {i} — current minimum at {min_i}")
                if self._sleep(): return
                t = time.perf_counter_ns()
                less = a[j] < a[min_i]
                self._algo_ns += time.perf_counter_ns() - t
                self.comparisons += 1
                if less: min_i = j
            if min_i != i:
                self._swap(a, i, min_i)
            self._emit({k: BAR_SORTED for k in range(i+1)},
                       f"Placed minimum at index {i} — {i+1} element(s) sorted")
            if self._sleep(): return
        self._emit({k: BAR_SORTED for k in range(n)}, "Sorted!")

    # ── Insertion Sort ──────────────────────────────────────
    def insertion_sort(self):
        a = self.array; n = len(a)
        for i in range(1, n):
            t0 = time.perf_counter_ns()
            key = a[i]
            self._algo_ns += time.perf_counter_ns() - t0
            j = i - 1
            self._emit({i: BAR_PIVOT},
                       f"Inserting key={key} from index {i} into sorted left side")
            if self._sleep(): return
            while j >= 0:
                if self._stop: return
                t = time.perf_counter_ns()
                greater = a[j] > key
                self._algo_ns += time.perf_counter_ns() - t
                self.comparisons += 1
                if not greater: break
                t = time.perf_counter_ns()
                a[j+1] = a[j]
                self._algo_ns += time.perf_counter_ns() - t
                self.swaps += 1
                self._emit({j: BAR_COMPARE, j+1: BAR_SWAP},
                           f"Shifting a[{j}]={a[j+1]} right to make room for key={key}")
                if self._sleep(): return
                j -= 1
            t = time.perf_counter_ns()
            a[j+1] = key
            self._algo_ns += time.perf_counter_ns() - t
            self._emit({k: BAR_SORTED for k in range(i+1)},
                       f"Key {key} placed at index {j+1}")
        self._emit({k: BAR_SORTED for k in range(n)}, "Sorted!")

    # ── Merge Sort ──────────────────────────────────────────
    def merge_sort(self):
        def merge(l, m, r):
            t = time.perf_counter_ns()
            left  = self.array[l:m+1]
            right = self.array[m+1:r+1]
            self._algo_ns += time.perf_counter_ns() - t
            i = j = 0; k = l
            while i < len(left) and j < len(right):
                if self._stop: return
                self._emit({k: BAR_COMPARE},
                           f"Merging [{l}..{m}] and [{m+1}..{r}]")
                if self._sleep(): return
                t = time.perf_counter_ns()
                go_left = left[i] <= right[j]
                self._algo_ns += time.perf_counter_ns() - t
                self.comparisons += 1
                t = time.perf_counter_ns()
                if go_left:
                    self.array[k] = left[i]; i += 1
                else:
                    self.array[k] = right[j]; j += 1
                self._algo_ns += time.perf_counter_ns() - t
                self.swaps += 1
                self._emit({k: BAR_SWAP}, f"Writing value at position {k}")
                k += 1
                if self._sleep(): return
            while i < len(left):
                t = time.perf_counter_ns()
                self.array[k] = left[i]; i += 1; k += 1
                self._algo_ns += time.perf_counter_ns() - t
                self._emit({k-1: BAR_SWAP}, "Copying remaining left elements")
                if self._sleep(): return
            while j < len(right):
                t = time.perf_counter_ns()
                self.array[k] = right[j]; j += 1; k += 1
                self._algo_ns += time.perf_counter_ns() - t
                self._emit({k-1: BAR_SWAP}, "Copying remaining right elements")
                if self._sleep(): return

        def ms(l, r):
            if l < r and not self._stop:
                t = time.perf_counter_ns()
                m = (l + r) // 2
                self._algo_ns += time.perf_counter_ns() - t
                self._emit({m: BAR_PIVOT}, f"Splitting array at midpoint {m}")
                if self._sleep(): return
                ms(l, m); ms(m+1, r); merge(l, m, r)

        ms(0, len(self.array)-1)
        if not self._stop:
            self._emit({k: BAR_SORTED for k in range(len(self.array))}, "Sorted!")

    # ── Quick Sort ──────────────────────────────────────────
    def quick_sort(self):
        def partition(lo, hi):
            t = time.perf_counter_ns()
            pivot = self.array[hi]; i = lo - 1
            self._algo_ns += time.perf_counter_ns() - t
            self._emit({hi: BAR_PIVOT}, f"Pivot = {pivot} at index {hi}")
            if self._sleep(): return lo - 1
            for j in range(lo, hi):
                if self._stop: return lo - 1
                self._emit({j: BAR_COMPARE, hi: BAR_PIVOT},
                           f"Comparing a[{j}]={self.array[j]} with pivot {pivot}")
                if self._sleep(): return lo - 1
                t = time.perf_counter_ns()
                lte = self.array[j] <= pivot
                self._algo_ns += time.perf_counter_ns() - t
                self.comparisons += 1
                if lte:
                    i += 1
                    self._swap(self.array, i, j)
                    self._emit({i: BAR_SWAP, j: BAR_SWAP, hi: BAR_PIVOT},
                               "Element ≤ pivot, moved left")
                    if self._sleep(): return lo - 1
            self._swap(self.array, i+1, hi)
            self._emit({i+1: BAR_SORTED},
                       f"Pivot {pivot} placed at final position {i+1}")
            if self._sleep(): return lo - 1
            return i + 1

        def qs(lo, hi):
            if lo < hi and not self._stop:
                pi = partition(lo, hi)
                qs(lo, pi-1); qs(pi+1, hi)

        qs(0, len(self.array)-1)
        if not self._stop:
            self._emit({k: BAR_SORTED for k in range(len(self.array))}, "Sorted!")

    # ── Heap Sort ───────────────────────────────────────────
    def heap_sort(self):
        a = self.array; n = len(a)

        def heapify(size, i):
            t = time.perf_counter_ns()
            largest = i; l = 2*i+1; r = 2*i+2
            self._algo_ns += time.perf_counter_ns() - t
            if l < size:
                self._emit({i: BAR_PIVOT, l: BAR_COMPARE},
                           f"Heapify: compare parent[{i}] with left child[{l}]")
                if self._sleep(): return
                t = time.perf_counter_ns()
                if a[l] > a[largest]: largest = l
                self._algo_ns += time.perf_counter_ns() - t
                self.comparisons += 1
            if r < size:
                self._emit({largest: BAR_PIVOT, r: BAR_COMPARE},
                           f"Heapify: compare with right child[{r}]")
                if self._sleep(): return
                t = time.perf_counter_ns()
                if a[r] > a[largest]: largest = r
                self._algo_ns += time.perf_counter_ns() - t
                self.comparisons += 1
            if largest != i:
                self._swap(a, i, largest)
                self._emit({i: BAR_SWAP, largest: BAR_SWAP},
                           f"Heapify: swap a[{i}] and a[{largest}]")
                if self._sleep(): return
                heapify(size, largest)

        self._emit({}, "Phase 1 — Building max-heap from unsorted array")
        for i in range(n//2-1, -1, -1):
            heapify(n, i)
            if self._stop: return

        self._emit({}, "Phase 2 — Extracting maximum element one by one")
        for i in range(n-1, 0, -1):
            self._swap(a, i, 0)
            self._emit({k: BAR_SORTED for k in range(i, n)},
                       f"Extracted max — heap size now {i}")
            if self._sleep(): return
            heapify(i, 0)
            if self._stop: return
        self._emit({k: BAR_SORTED for k in range(n)}, "Sorted!")


# ══════════════════════════════════════════════════════════
#  MAIN APPLICATION
# ══════════════════════════════════════════════════════════
class AlgoViz(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Algorithm Visualizer")
        self.geometry("1300x800")
        self.minsize(960, 620)
        self.configure(bg=BG)
        self.resizable(True, True)

        # DB
        self._db          = NotesDB()
        self._last_run_id = None

        # State
        self._array      = []
        self._highlights = {}
        self._engine     = None
        self._thread     = None
        self._running    = False
        self._paused     = False
        self._saved_spd  = 50.0
        self._algo_ms    = 0    # pure algorithm time for last completed run

        # Tk vars
        self._algo      = tk.StringVar(value="Bubble Sort")
        self._speed     = tk.DoubleVar(value=50.0)
        self._n_bars    = tk.IntVar(value=15)
        self._comp_var  = tk.StringVar(value="0")
        self._swap_var  = tk.StringVar(value="0")
        self._time_var  = tk.StringVar(value="—")
        self._phase_var = tk.StringVar(value="Press  Start  to begin")
        self._status    = tk.StringVar(value="IDLE")

        self._configure_styles()
        self._build_ui()
        self._generate_array()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._algo.trace_add("write", lambda *_: self._update_info_panel())

    # ── Styles ────────────────────────────────────────────
    def _configure_styles(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("Clean.TCombobox",
                    fieldbackground=CARD, background=CARD,
                    foreground=TEXT_HI, arrowcolor=TEAL,
                    selectbackground=CARD, selectforeground=TEXT_HI,
                    bordercolor=BORDER, relief="flat", padding=8)
        s.map("Clean.TCombobox",
              fieldbackground=[("readonly", CARD)],
              foreground=[("readonly", TEXT_HI)],
              bordercolor=[("focus", TEAL)])
        s.configure("Clean.Horizontal.TScale",
                    background=SIDEBAR_BG, troughcolor=BORDER,
                    sliderlength=14, sliderrelief="flat", troughrelief="flat")
        s.configure("Thin.Vertical.TScrollbar",
                    background=BORDER, troughcolor=SIDEBAR_BG,
                    bordercolor=SIDEBAR_BG, arrowcolor=TEXT_LO,
                    relief="flat", width=6)
        s.configure("Tab.TNotebook", background=BG, borderwidth=0, tabmargins=0)
        s.configure("Tab.TNotebook.Tab",
                    background=CARD, foreground=TEXT_LO,
                    font=("Segoe UI", 9, "bold"),
                    padding=(18, 8), borderwidth=0)
        s.map("Tab.TNotebook.Tab",
              background=[("selected", BG)],
              foreground=[("selected", TEAL)])

    # ── Top-level layout ──────────────────────────────────
    def _build_ui(self):
        # Top bar
        topbar = tk.Frame(self, bg=CARD, height=52)
        topbar.pack(fill="x", side="top")
        topbar.pack_propagate(False)

        tk.Label(topbar, text="Algorithm Visualizer",
                 bg=CARD, fg=TEXT_HI,
                 font=("Segoe UI", 14, "bold")).pack(side="left", padx=20, pady=12)
        tk.Frame(topbar, bg=BORDER, width=1).pack(side="left", fill="y", pady=10)
        tk.Label(topbar, text="Sorting Algorithms  ·  Visual Learning Tool",
                 bg=CARD, fg=TEXT_LO,
                 font=("Segoe UI", 9)).pack(side="left", padx=16)

        self._status_lbl = tk.Label(topbar, textvariable=self._status,
                                    bg=CARD, fg=TEXT_LO,
                                    font=("Segoe UI", 9, "bold"))
        self._status_lbl.pack(side="right", padx=20)

        # Body
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)

        sidebar_outer = tk.Frame(body, bg=SIDEBAR_BG, width=262)
        sidebar_outer.pack(side="left", fill="y")
        sidebar_outer.pack_propagate(False)
        self._build_sidebar(sidebar_outer)

        tk.Frame(body, bg=BORDER, width=1).pack(side="left", fill="y")

        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True)
        self._build_right(right)

    # ── Scrollable Sidebar ────────────────────────────────
    def _build_sidebar(self, outer):
        sb_cv = tk.Canvas(outer, bg=SIDEBAR_BG, highlightthickness=0, bd=0)
        vsb   = ttk.Scrollbar(outer, orient="vertical",
                              command=sb_cv.yview,
                              style="Thin.Vertical.TScrollbar")
        sb_cv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        sb_cv.pack(side="left", fill="both", expand=True)

        inner  = tk.Frame(sb_cv, bg=SIDEBAR_BG)
        win_id = sb_cv.create_window((0, 0), window=inner, anchor="nw")

        sb_cv.bind("<Configure>",
                   lambda e: sb_cv.itemconfig(win_id, width=e.width))
        inner.bind("<Configure>",
                   lambda e: sb_cv.configure(scrollregion=sb_cv.bbox("all")))
        inner.bind_all("<MouseWheel>",
                       lambda e: sb_cv.yview_scroll(int(-1*(e.delta/120)), "units"))

        self._fill_sidebar(inner)

    def _fill_sidebar(self, p):
        PAD = dict(padx=16)

        def sec(txt):
            tk.Frame(p, bg=SEP, height=1).pack(fill="x", padx=10, pady=(14, 0))
            tk.Label(p, text=txt, bg=SIDEBAR_BG, fg=TEAL,
                     font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(5, 3), **PAD)

        tk.Label(p, text="", bg=SIDEBAR_BG).pack(pady=3)

        # Algorithm
        sec("ALGORITHM")
        cb = ttk.Combobox(p, textvariable=self._algo, values=ALGO_NAMES,
                          state="readonly", style="Clean.TCombobox", width=26)
        cb.pack(fill="x", padx=12, pady=(2, 8))

        # Controls
        sec("CONTROLS")

        def btn(txt, cmd, fg=TEXT_HI, bg=BTN2, attr=None):
            b = tk.Button(p, text=txt, command=cmd,
                          bg=bg, fg=fg,
                          activebackground=BORDER, activeforeground=TEXT_HI,
                          font=("Segoe UI", 10), relief="flat",
                          cursor="hand2", pady=8, bd=0, anchor="w", padx=14)
            b.pack(fill="x", padx=12, pady=3)
            if attr: setattr(self, attr, b)

        btn("▶   Start Sorting",      self._start,
            fg=SIDEBAR_BG, bg=TEAL, attr="_btn_start")
        btn("⏸   Pause / Resume",     self._toggle_pause, attr="_btn_pause")
        btn("⟳   Generate New Array", self._generate_array)
        btn("■   Stop",               self._stop, fg=RED)
        self._btn_pause.config(state="disabled")

        # Speed
        sec("ANIMATION SPEED")
        row = tk.Frame(p, bg=SIDEBAR_BG)
        row.pack(fill="x", padx=16)
        tk.Label(row, text="Slow", bg=SIDEBAR_BG, fg=TEXT_LO,
                 font=("Segoe UI", 8)).pack(side="left")
        tk.Label(row, text="Fast", bg=SIDEBAR_BG, fg=TEXT_LO,
                 font=("Segoe UI", 8)).pack(side="right")
        ttk.Scale(p, from_=1, to=100, orient="horizontal",
                  variable=self._speed,
                  style="Clean.Horizontal.TScale").pack(fill="x", padx=12, pady=(0, 8))

        # Array size — max 30
        sec("ARRAY SIZE")
        self._size_lbl = tk.Label(p, text="15 elements",
                                  bg=SIDEBAR_BG, fg=TEXT_MID,
                                  font=("Segoe UI", 9))
        self._size_lbl.pack(anchor="w", **PAD)

        def on_size(val):
            self._size_lbl.config(text=f"{int(float(val))} elements")

        ttk.Scale(p, from_=5, to=30, orient="horizontal",
                  variable=self._n_bars, command=on_size,
                  style="Clean.Horizontal.TScale").pack(fill="x", padx=12, pady=(2, 8))

        # Stats
        sec("LIVE STATISTICS")

        def stat(lbl, var, color):
            f = tk.Frame(p, bg=SIDEBAR_BG)
            f.pack(fill="x", padx=16, pady=3)
            tk.Label(f, text=lbl, bg=SIDEBAR_BG, fg=TEXT_MID,
                     font=("Segoe UI", 9)).pack(side="left")
            tk.Label(f, textvariable=var, bg=SIDEBAR_BG, fg=color,
                     font=("Segoe UI", 11, "bold")).pack(side="right")

        stat("Comparisons",        self._comp_var, TEAL)
        stat("Swaps",              self._swap_var, ORANGE)
        stat("Algorithm time",     self._time_var, GREEN)

        # Current step
        sec("CURRENT STEP")
        tk.Label(p, textvariable=self._phase_var,
                 bg=SIDEBAR_BG, fg=TEXT_MID,
                 font=("Segoe UI", 9),
                 wraplength=228, justify="left").pack(anchor="w", **PAD, pady=(0, 6))

        # Legend
        sec("COLOUR LEGEND")
        for color, lbl in [
            (BAR_DEFAULT, "Default bar"),
            (BAR_COMPARE, "Being compared"),
            (BAR_SWAP,    "Being swapped"),
            (BAR_SORTED,  "Confirmed sorted"),
            (BAR_PIVOT,   "Pivot / key element"),
        ]:
            f = tk.Frame(p, bg=SIDEBAR_BG)
            f.pack(fill="x", padx=16, pady=3)
            tk.Frame(f, bg=color, width=13, height=13).pack(side="left", padx=(0, 10))
            tk.Label(f, text=lbl, bg=SIDEBAR_BG, fg=TEXT_MID,
                     font=("Segoe UI", 9)).pack(side="left")

        # Complexity
        sec("COMPLEXITY")
        self._info_frame = tk.Frame(p, bg=SIDEBAR_BG)
        self._info_frame.pack(fill="x", **PAD, pady=(0, 8))
        self._update_info_panel()

        tk.Label(p, text="", bg=SIDEBAR_BG).pack(pady=8)

    def _update_info_panel(self):
        for w in self._info_frame.winfo_children():
            w.destroy()
        info = COMPLEXITY.get(self._algo.get(), {})
        if not info: return
        for lbl_txt, val, color in [
            ("Best case",  info["best"],   GREEN),
            ("Average",    info["avg"],    ORANGE),
            ("Worst case", info["worst"],  RED),
            ("Space",      info["space"],  TEAL),
            ("Stable",     info["stable"], TEXT_MID),
        ]:
            f = tk.Frame(self._info_frame, bg=SIDEBAR_BG)
            f.pack(fill="x", pady=2)
            tk.Label(f, text=lbl_txt, bg=SIDEBAR_BG, fg=TEXT_LO,
                     font=("Segoe UI", 8)).pack(side="left")
            tk.Label(f, text=val, bg=SIDEBAR_BG, fg=color,
                     font=("Segoe UI", 9, "bold")).pack(side="right")
        tk.Frame(self._info_frame, bg=SEP, height=1).pack(fill="x", pady=(8, 4))
        tk.Label(self._info_frame, text=info.get("desc", ""),
                 bg=SIDEBAR_BG, fg=TEXT_LO, font=("Segoe UI", 8),
                 wraplength=228, justify="left").pack(anchor="w")

    # ── Right side with tabs ──────────────────────────────
    def _build_right(self, parent):
        nb = ttk.Notebook(parent, style="Tab.TNotebook")
        nb.pack(fill="both", expand=True)

        viz_frame   = tk.Frame(nb, bg=BG)
        notes_frame = tk.Frame(nb, bg=BG)
        nb.add(viz_frame,   text="  Visualizer  ")
        nb.add(notes_frame, text="  Notes & Annotations  ")

        self._notebook = nb
        self._build_viz_tab(viz_frame)
        self._build_notes_tab(notes_frame)

    # ── Visualizer tab ────────────────────────────────────
    def _build_viz_tab(self, parent):
        strip = tk.Frame(parent, bg=CARD, height=44)
        strip.pack(fill="x")
        strip.pack_propagate(False)

        tk.Label(strip, textvariable=self._algo, bg=CARD, fg=TEXT_HI,
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=20, pady=10)
        tk.Frame(strip, bg=BORDER, width=1).pack(side="left", fill="y", pady=8)
        self._strip_hint = tk.Label(strip,
                                    text="Select an algorithm and press Start",
                                    bg=CARD, fg=TEXT_LO, font=("Segoe UI", 9))
        self._strip_hint.pack(side="left", padx=14)

        for var, suffix, color in [(self._comp_var, " cmp", TEAL),
                                   (self._swap_var, " swp", ORANGE)]:
            f = tk.Frame(strip, bg=BORDER, padx=10, pady=4)
            f.pack(side="right", padx=8, pady=8)
            tk.Label(f, textvariable=var, bg=BORDER, fg=color,
                     font=("Segoe UI", 10, "bold")).pack(side="left")
            tk.Label(f, text=suffix, bg=BORDER, fg=TEXT_LO,
                     font=("Segoe UI", 8)).pack(side="left")

        self._canvas = tk.Canvas(parent, bg=BG, highlightthickness=0, bd=0)
        self._canvas.pack(fill="both", expand=True, padx=16, pady=(10, 4))
        self._canvas.bind("<Configure>", lambda e: self._draw_bars())

        statusbar = tk.Frame(parent, bg=CARD, height=32)
        statusbar.pack(fill="x", side="bottom")
        statusbar.pack_propagate(False)
        tk.Label(statusbar, textvariable=self._phase_var,
                 bg=CARD, fg=TEXT_MID, font=("Segoe UI", 9)).pack(side="left", padx=16, pady=6)
        tk.Label(statusbar, textvariable=self._time_var,
                 bg=CARD, fg=GREEN,
                 font=("Segoe UI", 9, "bold")).pack(side="right", padx=16)

    # ── Notes tab ─────────────────────────────────────────
    def _build_notes_tab(self, parent):
        # Compose area
        compose = tk.Frame(parent, bg=CARD)
        compose.pack(fill="x", padx=16, pady=(14, 0))

        hdr = tk.Frame(compose, bg=CARD)
        hdr.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(hdr, text="Add a Note", bg=CARD, fg=TEXT_HI,
                 font=("Segoe UI", 11, "bold")).pack(side="left")
        self._note_run_lbl = tk.Label(hdr, text="(complete a sort run first)",
                                      bg=CARD, fg=TEXT_LO, font=("Segoe UI", 8))
        self._note_run_lbl.pack(side="left", padx=10)

        txt_frame = tk.Frame(compose, bg=BORDER, padx=1, pady=1)
        txt_frame.pack(fill="x", padx=14, pady=(0, 8))
        self._note_input = tk.Text(txt_frame, height=4,
                                   bg=BG, fg=TEXT_HI,
                                   insertbackground=TEAL,
                                   font=("Segoe UI", 10),
                                   relief="flat", wrap="word",
                                   padx=10, pady=8)
        self._note_input.pack(fill="x")
        PLACEHOLDER = "Write your observation here…"
        self._note_input.insert("1.0", PLACEHOLDER)
        self._note_input.config(fg=TEXT_LO)

        def on_focus_in(e):
            if self._note_input.get("1.0", "end-1c") == PLACEHOLDER:
                self._note_input.delete("1.0", "end")
                self._note_input.config(fg=TEXT_HI)

        def on_focus_out(e):
            if not self._note_input.get("1.0", "end-1c").strip():
                self._note_input.insert("1.0", PLACEHOLDER)
                self._note_input.config(fg=TEXT_LO)

        self._note_input.bind("<FocusIn>",  on_focus_in)
        self._note_input.bind("<FocusOut>", on_focus_out)

        btn_row = tk.Frame(compose, bg=CARD)
        btn_row.pack(fill="x", padx=14, pady=(0, 12))

        tk.Button(btn_row, text="💾  Save Note",
                  command=self._save_note,
                  bg=TEAL, fg=SIDEBAR_BG,
                  font=("Segoe UI", 10, "bold"),
                  relief="flat", cursor="hand2",
                  padx=16, pady=6, bd=0).pack(side="left")

        tk.Button(btn_row, text="Clear",
                  command=lambda: (self._note_input.delete("1.0", "end"),
                                   self._note_input.config(fg=TEXT_HI)),
                  bg=BTN2, fg=TEXT_MID,
                  font=("Segoe UI", 9), relief="flat",
                  cursor="hand2", padx=12, pady=6, bd=0).pack(side="left", padx=8)

        # Search + list header
        search_row = tk.Frame(parent, bg=BG)
        search_row.pack(fill="x", padx=16, pady=(10, 4))

        tk.Label(search_row, text="Saved Notes", bg=BG, fg=TEXT_HI,
                 font=("Segoe UI", 11, "bold")).pack(side="left")

        self._search_var = tk.StringVar()
        self._search_var.trace_add("write", lambda *_: self._refresh_notes())

        sef = tk.Frame(search_row, bg=BORDER, padx=1, pady=1)
        sef.pack(side="right")
        tk.Entry(sef, textvariable=self._search_var,
                 bg=CARD, fg=TEXT_HI, insertbackground=TEAL,
                 font=("Segoe UI", 9), relief="flat",
                 width=24).pack(padx=8, pady=4)
        tk.Label(search_row, text="Search:", bg=BG, fg=TEXT_LO,
                 font=("Segoe UI", 9)).pack(side="right", padx=(0, 6))

        tk.Frame(parent, bg=BORDER, height=1).pack(fill="x", padx=16)

        # Scrollable notes list
        list_outer = tk.Frame(parent, bg=BG)
        list_outer.pack(fill="both", expand=True, padx=16, pady=(8, 12))

        list_cv = tk.Canvas(list_outer, bg=BG, highlightthickness=0, bd=0)
        list_sb = ttk.Scrollbar(list_outer, orient="vertical",
                                command=list_cv.yview,
                                style="Thin.Vertical.TScrollbar")
        list_cv.configure(yscrollcommand=list_sb.set)
        list_sb.pack(side="right", fill="y")
        list_cv.pack(side="left", fill="both", expand=True)

        self._notes_inner = tk.Frame(list_cv, bg=BG)
        win = list_cv.create_window((0, 0), window=self._notes_inner, anchor="nw")

        list_cv.bind("<Configure>",
                     lambda e: list_cv.itemconfig(win, width=e.width))
        self._notes_inner.bind("<Configure>",
                               lambda e: list_cv.configure(
                                   scrollregion=list_cv.bbox("all")))
        list_cv.bind_all("<MouseWheel>",
                         lambda e: list_cv.yview_scroll(
                             int(-1*(e.delta/120)), "units"))

        self._refresh_notes()

    # ── Notes logic ───────────────────────────────────────
    def _save_note(self):
        PLACEHOLDER = "Write your observation here…"
        text = self._note_input.get("1.0", "end-1c").strip()
        if not text or text == PLACEHOLDER:
            messagebox.showwarning("Empty note",
                                   "Please write something before saving.",
                                   parent=self)
            return

        algo  = self._algo.get()
        n     = len(self._array)
        comps = int(self._comp_var.get().replace(",", "") or 0)
        swaps = int(self._swap_var.get().replace(",", "") or 0)
        ms    = self._algo_ms

        self._db.save_note(
            run_id=self._last_run_id,
            algorithm=algo,
            array_size=n,
            comparisons=comps,
            swaps=swaps,
            elapsed_ms=ms,
            text=text
        )

        self._note_input.delete("1.0", "end")
        self._note_input.insert("1.0", PLACEHOLDER)
        self._note_input.config(fg=TEXT_LO)
        self._refresh_notes()
        self._notebook.select(1)

    def _refresh_notes(self):
        for w in self._notes_inner.winfo_children():
            w.destroy()
        search = self._search_var.get() if hasattr(self, "_search_var") else ""
        rows = self._db.get_notes(search)
        if not rows:
            tk.Label(self._notes_inner,
                     text="No notes yet — run a sort and add an annotation.",
                     bg=BG, fg=TEXT_LO,
                     font=("Segoe UI", 10)).pack(pady=30)
            return
        for row in rows:
            self._render_note_card(*row)

    def _render_note_card(self, note_id, algorithm, arr_size,
                          comps, swaps, elapsed_ms, note_text, created_at):
        card = tk.Frame(self._notes_inner, bg=CARD,
                        highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", pady=5)

        hdr = tk.Frame(card, bg=CARD)
        hdr.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(hdr, text=algorithm, bg=CARD, fg=TEAL,
                 font=("Segoe UI", 10, "bold")).pack(side="left")
        meta = f"n={arr_size}   {comps:,} comparisons   {swaps:,} swaps   {elapsed_ms} ms"
        tk.Label(hdr, text=meta, bg=CARD, fg=TEXT_LO,
                 font=("Segoe UI", 8)).pack(side="left", padx=10)
        tk.Label(hdr, text=created_at, bg=CARD, fg=TEXT_LO,
                 font=("Segoe UI", 8)).pack(side="right")

        tk.Frame(card, bg=BORDER, height=1).pack(fill="x", padx=14)

        body_frame = tk.Frame(card, bg=CARD)
        body_frame.pack(fill="x", padx=14, pady=(6, 6))
        note_lbl = tk.Label(body_frame, text=note_text,
                            bg=CARD, fg=TEXT_MID,
                            font=("Segoe UI", 9),
                            wraplength=700, justify="left", anchor="w")
        note_lbl.pack(fill="x", side="left", expand=True)

        btn_frame = tk.Frame(card, bg=CARD)
        btn_frame.pack(fill="x", padx=14, pady=(0, 10))

        def edit_note(nid=note_id, lbl=note_lbl, old=note_text):
            win = tk.Toplevel(self)
            win.title("Edit Note")
            win.geometry("540x240")
            win.configure(bg=BG)
            win.resizable(False, False)
            tk.Label(win, text="Edit Annotation", bg=BG, fg=TEXT_HI,
                     font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=20, pady=(16, 6))
            frame = tk.Frame(win, bg=BORDER, padx=1, pady=1)
            frame.pack(fill="x", padx=20)
            txt = tk.Text(frame, height=5, bg=CARD, fg=TEXT_HI,
                          insertbackground=TEAL,
                          font=("Segoe UI", 10), relief="flat",
                          wrap="word", padx=10, pady=8)
            txt.pack(fill="x")
            txt.insert("1.0", old)

            def do_save():
                new_text = txt.get("1.0", "end-1c").strip()
                if not new_text: return
                self._db.update_note(nid, new_text)
                lbl.config(text=new_text)
                win.destroy()

            tk.Button(win, text="Save Changes", command=do_save,
                      bg=TEAL, fg=SIDEBAR_BG,
                      font=("Segoe UI", 10, "bold"),
                      relief="flat", cursor="hand2",
                      padx=14, pady=6).pack(anchor="w", padx=20, pady=10)

        def delete_note(nid=note_id, c=card):
            if messagebox.askyesno("Delete note",
                                   "Delete this note permanently?",
                                   parent=self):
                self._db.delete_note(nid)
                c.destroy()

        tk.Button(btn_frame, text="✏  Edit",
                  command=edit_note,
                  bg=BTN2, fg=TEXT_MID,
                  font=("Segoe UI", 8), relief="flat",
                  cursor="hand2", padx=10, pady=4, bd=0).pack(side="left", padx=(0, 6))
        tk.Button(btn_frame, text="🗑  Delete",
                  command=delete_note,
                  bg=BTN2, fg=RED,
                  font=("Segoe UI", 8), relief="flat",
                  cursor="hand2", padx=10, pady=4, bd=0).pack(side="left")

    # ── Array Generation ──────────────────────────────────
    def _generate_array(self):
        if self._running: return
        n = self._n_bars.get()
        self._array      = [random.randint(4, 100) for _ in range(n)]
        self._highlights = {}
        self._algo_ms    = 0
        self._comp_var.set("0")
        self._swap_var.set("0")
        self._phase_var.set("New array ready — press Start to sort")
        self._time_var.set("—")
        self._set_status("IDLE", TEXT_LO)
        self._draw_bars()

    # ── Drawing ───────────────────────────────────────────
    def _draw_bars(self, array=None, highlights=None):
        if array is None:      array = self._array
        if highlights is None: highlights = self._highlights

        c = self._canvas
        c.delete("all")
        W = c.winfo_width()
        H = c.winfo_height()
        if W < 20 or H < 20 or not array:
            return

        n       = len(array)
        max_val = max(array) if array else 1

        ML = 42; MR = 14; MT = 14; MB = 36
        pw = W - ML - MR
        ph = H - MT - MB
        if pw < 10 or ph < 10: return

        gap   = max(2, int(pw * 0.01))
        bar_w = max(4.0, (pw - gap * (n - 1)) / n)

        # Grid lines
        for pct, lbl in [(0.25, "25"), (0.50, "50"), (0.75, "75"), (1.00, "100")]:
            y = MT + ph * (1 - pct)
            c.create_line(ML - 4, y, ML + pw, y,
                          fill=BORDER, dash=(4, 8), width=1)
            c.create_text(ML - 7, y, text=lbl, anchor="e",
                          fill=TEXT_LO, font=("Segoe UI", 7))

        # Axes
        c.create_line(ML, MT, ML, MT + ph + 2, fill=BORDER, width=1)
        c.create_line(ML, MT + ph, ML + pw, MT + ph, fill=BORDER, width=1)

        # Bars
        for i, val in enumerate(array):
            x0    = ML + i * (bar_w + gap)
            x1    = x0 + bar_w
            bar_h = max(4, (val / max_val) * ph)
            y0    = MT + ph - bar_h
            y1    = MT + ph
            color = highlights.get(i, BAR_DEFAULT)

            if color != BAR_DEFAULT:
                c.create_rectangle(x0-1, y0-1, x1+1, y1,
                                   fill="", outline=color, width=1)
            c.create_rectangle(x0, y0, x1, y1, fill=color, outline="", width=0)

            # Top stripe
            sh = max(2, int(bar_h * 0.07))
            c.create_rectangle(x0, y0, x1, y0 + sh,
                               fill=self._lighter(color, 45),
                               outline="", width=0)

            # Value label (always shown — max 30 bars so always fits)
            c.create_text((x0+x1)/2, y0 - 8, text=str(val),
                          fill=TEXT_MID, font=("Segoe UI", 8, "bold"))

            # Index label
            c.create_text((x0+x1)/2, MT + ph + 16, text=str(i),
                          fill=TEXT_LO, font=("Segoe UI", 7))

        c.create_text(ML + pw, MT + ph + 26, text=f"n = {n}",
                      anchor="e", fill=TEXT_LO, font=("Segoe UI", 8))

    @staticmethod
    def _lighter(hex_color, amount=45):
        try:
            r = min(255, int(hex_color[1:3], 16) + amount)
            g = min(255, int(hex_color[3:5], 16) + amount)
            b = min(255, int(hex_color[5:7], 16) + amount)
            return f"#{r:02x}{g:02x}{b:02x}"
        except Exception:
            return hex_color

    # ── Sort Control ──────────────────────────────────────
    def _delay_fn(self):
        s = self._speed.get()
        return max(2.0, 500.0 - (s / 100.0) * 498.0)

    def _start(self):
        if self._running: return
        if not self._array: self._generate_array()
        arr = list(self._array)
        self._running  = True
        self._paused   = False
        self._algo_ms  = 0
        self._comp_var.set("0")
        self._swap_var.set("0")
        self._time_var.set("0 ms")
        self._set_status("RUNNING", TEAL)
        self._btn_start.config(state="disabled")
        self._btn_pause.config(state="normal")
        self._strip_hint.config(text="Sorting in progress…")

        def callback(array, highlights, phase, comps, swaps, algo_ms):
            self._array      = array
            self._highlights = highlights
            self._algo_ms    = algo_ms
            self._comp_var.set(f"{comps:,}")
            self._swap_var.set(f"{swaps:,}")
            self._phase_var.set(phase)
            self._time_var.set(f"{algo_ms} ms")
            self.after(0, lambda: self._draw_bars(array, highlights))

        algo_map = {
            "Bubble Sort":    "bubble_sort",
            "Selection Sort": "selection_sort",
            "Insertion Sort": "insertion_sort",
            "Merge Sort":     "merge_sort",
            "Quick Sort":     "quick_sort",
            "Heap Sort":      "heap_sort",
        }
        engine = SortEngine(arr, callback, self._delay_fn)
        self._engine = engine
        method = getattr(engine, algo_map[self._algo.get()])

        def run():
            method()
            self._running = False
            self.after(0, self._on_done)

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def _on_done(self):
        self._btn_start.config(state="normal")
        self._btn_pause.config(state="disabled", text="⏸   Pause / Resume")
        final_ms = self._algo_ms

        if self._engine and self._engine._stop:
            self._set_status("STOPPED", RED)
            self._strip_hint.config(text="Stopped by user")
        else:
            # Save run to DB
            self._last_run_id = self._db.save_run(
                algorithm   = self._algo.get(),
                array_size  = len(self._array),
                comparisons = int(self._comp_var.get().replace(",", "") or 0),
                swaps       = int(self._swap_var.get().replace(",", "") or 0),
                elapsed_ms  = final_ms
            )
            self._note_run_lbl.config(
                text=f"Attached to: {self._algo.get()}  ·  n={len(self._array)}  ·  {final_ms} ms")

            self._set_status("SORTED ✓", GREEN)
            self._phase_var.set(
                f"Done!   {self._comp_var.get()} comparisons   ·   "
                f"{self._swap_var.get()} swaps   ·   {final_ms} ms")
            self._strip_hint.config(
                text="Complete — switch to Notes tab to annotate this run")
            self._time_var.set(f"{final_ms} ms")

    def _toggle_pause(self):
        if not self._running: return
        if not self._paused:
            self._saved_spd = self._speed.get()
            self._speed.set(0.01)
            self._paused = True
            self._btn_pause.config(text="▶   Resume")
            self._phase_var.set("Paused — press Resume to continue")
            self._set_status("PAUSED", YELLOW)
        else:
            self._speed.set(self._saved_spd)
            self._paused = False
            self._btn_pause.config(text="⏸   Pause / Resume")
            self._set_status("RUNNING", TEAL)

    def _stop(self):
        if self._engine: self._engine.stop()
        self._running = False
        self._paused  = False
        self._btn_start.config(state="normal")
        self._btn_pause.config(state="disabled", text="⏸   Pause / Resume")
        self._phase_var.set("Stopped — generate a new array or pick a different algorithm")
        self._set_status("STOPPED", RED)

    def _set_status(self, text, color):
        self._status.set(text)
        self._status_lbl.config(fg=color)

    def _on_close(self):
        self._stop()
        self._db.close()
        self.destroy()


# ══════════════════════════════════════════════════════════
if __name__ == "__main__":
    app = AlgoViz()
    app.mainloop()