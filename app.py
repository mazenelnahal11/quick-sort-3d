"""app.py -- Quick Sort Visualizer, CO 209 course project.

The sections follow the design in the report. The 3D renderer lives alongside
this file in bars_3d.py.

    1. Lomuto quicksort, then the step recorder (quicksort_core.py)
    2. input parsing and the test cases        (input_parser.py)
    3. the 3D sorting animation               (bars_3d.py)
    4. the recursion tree                      (tree_view.py)
    5. the text panels                         (panels.py)
    6. the controls                            (controls.py)
    7. the application shell and the player    (app.py)

Standard library only (tkinter), so it runs with:   py app.py

Playback model
    The app records the sort as a list of Step objects. The player moves
    through the saved steps, so stepping back restores the recorded state.
"""

import tkinter as tk
from dataclasses import dataclass, field
from typing import List, Optional

from bars_3d import Bars3DView, COLORS


# ==========================================================================
# 1a. Lomuto quicksort
# ==========================================================================

def choose_pivot_index(array, low, high, strategy):
    """Return the index of the pivot for the inclusive range [low, high]."""
    if strategy == "first":
        return low
    mid = (low + high) // 2
    if strategy == "middle":
        return mid
    if strategy == "median3":
        a, b, c = array[low], array[mid], array[high]
        if (a <= b <= c) or (c <= b <= a):
            return mid
        if (b <= a <= c) or (c <= a <= b):
            return low
    return high


def quicksort(array, pivot_strategy="last", *, on_event=None):
    """Sort a list in place, return it, and optionally call on_event(event, *details)."""
    emit = on_event if on_event is not None else lambda *_args: None

    def swap(a, b):
        if a == b:
            return False
        array[a], array[b] = array[b], array[a]
        return True

    def partition(low, high):
        selected = choose_pivot_index(array, low, high, pivot_strategy)
        pivot = array[selected]
        emit("select-pivot", selected)
        if swap(selected, high):
            emit("move-pivot", selected)

        i = low - 1
        emit("init-i", i)
        for j in range(low, high):
            goes_left = array[j] <= pivot
            emit("compare", i, j, goes_left)
            if goes_left:
                i += 1
                swapped = swap(i, j)
                emit("swap" if swapped else "keep", i, j)

        pivot_index = i + 1
        moved = swap(pivot_index, high)
        emit("place-pivot", i, pivot_index, moved)
        return pivot_index

    def sort(low, high, side=None):
        if low > high:
            return
        emit("call", low, high, side)
        if low == high:
            emit("singleton")
        else:
            pivot_index = partition(low, high)
            sort(low, pivot_index - 1, "left")
            sort(pivot_index + 1, high, "right")
        emit("return")

    sort(0, len(array) - 1)
    return array


# ==========================================================================
# 1b. The step recorder
# ==========================================================================

# Pseudocode shown in the interface. Step.code_line uses 1-based line numbers.
PSEUDOCODE = [
    "QUICKSORT(A, low, high):",
    "    if low >= high: return",
    "    pivot_index = CHOOSE_PIVOT(low, high)",
    "    pivot = A[pivot_index]",
    "    move pivot to A[high]",
    "    i = low - 1",
    "    for j = low to high - 1:",
    "        if A[j] <= pivot:",
    "            i = i + 1",
    "            swap A[i] with A[j]",
    "    swap A[i + 1] with A[high]",
    "    QUICKSORT(A, low, i)",
    "    QUICKSORT(A, i + 2, high)",
    "    return",
]

PIVOT_NAMES = {
    "last": "last element",
    "first": "first element",
    "middle": "middle element",
    "median3": "median of three",
}


@dataclass
class Step:
    """One recorded instant of the algorithm."""

    index: int              # position in the sequence, 0-based
    kind: str               # call / select-pivot / compare / swap / ...
    desc: str               # one sentence for the description bar
    array: List[int]        # snapshot of the whole array at that moment
    low: Optional[int] = None          # bounds of the active subarray
    high: Optional[int] = None
    i: Optional[int] = None            # boundary of the "<=" block
    j: Optional[int] = None            # scan pointer
    pivot_index: Optional[int] = None
    pivot_value: Optional[int] = None
    compare_index: Optional[int] = None
    swap_indices: List[int] = field(default_factory=list)
    sorted_indices: List[int] = field(default_factory=list)
    depth: int = 0
    node_id: Optional[int] = None
    stack: List[dict] = field(default_factory=list)
    comparisons: int = 0
    swaps: int = 0
    code_line: int = 1


@dataclass
class TreeNode:
    """One quicksort(low, high) call, as a node of the recursion tree."""

    id: int
    low: int
    high: int
    depth: int
    parent_id: Optional[int]
    children: List[int] = field(default_factory=list)
    start_step: int = 0
    end_step: int = 0
    pivot_index: Optional[int] = None


@dataclass
class Trace:
    """Everything one run produced."""

    values: List[int]
    array: List[int]
    steps: List[Step]
    nodes: List[TreeNode]
    comparisons: int
    swaps: int
    max_depth: int
    pivot_strategy: str


def build_trace(values, pivot_strategy="last"):
    """Sort a copy of values and record snapshots for playback."""
    original = list(values)
    array = original.copy()
    if pivot_strategy not in PIVOT_NAMES:
        pivot_strategy = "last"

    steps: List[Step] = []
    nodes: List[TreeNode] = []
    stack: List[TreeNode] = []
    placed = set()
    comparisons = swaps = 0

    def record(kind, desc, code_line, *, pivot_index=None, **details):
        top = stack[-1] if stack else None
        steps.append(Step(
            index=len(steps),
            kind=kind,
            desc=desc,
            array=array.copy(),
            low=top.low if top else None,
            high=top.high if top else None,
            pivot_index=pivot_index,
            pivot_value=array[pivot_index] if pivot_index is not None else None,
            sorted_indices=sorted(placed),
            depth=top.depth if top else 0,
            node_id=top.id if top else None,
            stack=[{"id": f.id, "low": f.low, "high": f.high, "depth": f.depth} for f in stack],
            comparisons=comparisons,
            swaps=swaps,
            code_line=code_line,
            **details,
        ))

    def on_event(kind, *details):
        nonlocal comparisons, swaps
        if kind == "call":
            low, high, side = details
            parent = stack[-1] if stack else None
            node = TreeNode(
                id=len(nodes) + 1,
                low=low,
                high=high,
                depth=len(stack),
                parent_id=parent.id if parent else None,
                start_step=len(steps),
            )
            nodes.append(node)
            if parent:
                parent.children.append(node.id)
            stack.append(node)
            size = high - low + 1
            elements = "element" if size == 1 else "elements"
            call_line = {"left": 12, "right": 13}.get(side, 1)
            record("call", f"quicksort({low}, {high}) starts on {size} {elements}.", call_line)
            return

        node = stack[-1]
        low, high = node.low, node.high
        if kind == "singleton":
            placed.add(low)
            record("sorted", f"The single element A[{low}] = {array[low]} is in its final position.", 2)
        elif kind == "select-pivot":
            selected, = details
            record(
                kind, f"Choose pivot A[{selected}] = {array[selected]} ({PIVOT_NAMES[pivot_strategy]}).",
                3, pivot_index=selected,
            )
        elif kind == "move-pivot":
            selected, = details
            swaps += 1
            record(
                kind, f"Move the pivot to the end of the range by swapping A[{selected}] and A[{high}].",
                5, pivot_index=high, swap_indices=[selected, high],
            )
        elif kind == "init-i":
            i, = details
            record(kind, f"i = {i}, the boundary of the block at or below the pivot.", 6, i=i, pivot_index=high)
        elif kind == "compare":
            i, j, goes_left = details
            comparisons += 1
            result = "It belongs on the left (<= pivot)." if goes_left else "It stays on the right (> pivot)."
            record(
                kind, f"Compare A[{j}] = {array[j]} with pivot {array[high]}. {result}",
                8, i=i, j=j, pivot_index=high, compare_index=j,
            )
        elif kind == "swap":
            i, j = details
            swaps += 1
            record(
                kind, f"Swap A[{i}] and A[{j}] to extend the block at or below the pivot.",
                10, i=i, j=j, pivot_index=high, swap_indices=[i, j],
            )
        elif kind == "keep":
            i, j = details
            record(kind, f"A[{j}] is already in the left block. Advance i to {i}.", 9, i=i, j=j, pivot_index=high)
        elif kind == "place-pivot":
            i, final_pos, moved = details
            if moved:
                swaps += 1
                record(
                    kind, f"Swap A[{final_pos}] and A[{high}] to put the pivot in its final position.",
                    11, i=i, j=high, pivot_index=final_pos, swap_indices=[final_pos, high],
                )
            else:
                record(kind, f"The pivot is already in its final position at A[{final_pos}].",
                       11, i=i, pivot_index=final_pos)
            placed.add(final_pos)
            node.pivot_index = final_pos
            record(
                "sorted", f"Pivot {array[final_pos]} is final at index {final_pos}. Within this range, "
                "values on its left are <= the pivot and values on its right are > the pivot.",
                11, i=i, pivot_index=final_pos,
            )
        elif kind == "return":
            if node.pivot_index is not None:
                record(kind, f"quicksort({low}, {high}) returns with A[{low}..{high}] sorted.", 14)
            node.end_step = len(steps) - 1
            stack.pop()

    quicksort(array, pivot_strategy, on_event=on_event)
    if array:
        record("done", f"Finished with {comparisons} comparisons and {swaps} swaps for {len(array)} elements.", 1)
    else:
        record("done", "The array is empty.", 2)

    return Trace(
        values=original,
        array=array,
        steps=steps,
        nodes=nodes,
        comparisons=comparisons,
        swaps=swaps,
        max_depth=max((node.depth for node in nodes), default=0),
        pivot_strategy=pivot_strategy,
    )


# ==========================================================================
# 2. Input parsing and the test-case presets
# ==========================================================================

MIN_VALUE = -999
MAX_VALUE = 999
MAX_LENGTH = 60


def parse_array(text):
    """Parse the text of the input field.

    Returns (values, error). `values` is a list of ints and `error` is None,
    or `values` is None and `error` is a message to show next to the field.
    An empty field is a legal (edge case) input: it means the empty array.
    """
    raw = (text or "").strip()
    if raw == "":
        return [], None

    tokens = raw.replace(";", " ").replace(",", " ").split()
    values = []
    for token in tokens:
        try:
            value = int(token)
        except ValueError:
            return None, ('"%s" is not a whole number. '
                          "Use integers separated by commas or spaces." % token)
        if value < MIN_VALUE or value > MAX_VALUE:
            return None, ("%d is outside the supported range (%d to %d)."
                          % (value, MIN_VALUE, MAX_VALUE))
        values.append(value)

    if len(values) > MAX_LENGTH:
        return None, ("That is %d values. The visualizer supports up to %d "
                      "so the bars stay readable." % (len(values), MAX_LENGTH))

    return values, None


def random_array(size, top=99, rng=None):
    """Random array of `size` integers in 1..top."""
    import random
    generator = rng or random
    return [generator.randint(1, top) for _ in range(size)]


# Test cases offered in the "Test case" menu.
PRESETS = {
    "Random, 12 values": lambda: random_array(12),
    "Random, 20 values": lambda: random_array(20),
    "Already sorted": lambda: [11, 22, 33, 44, 55, 66, 77, 88],
    "Reverse sorted (worst case)": lambda: [88, 77, 66, 55, 44, 33, 22, 11],
    "Many duplicates": lambda: [42, 17, 42, 8, 42, 17, 63, 8, 42],
    "One element": lambda: [42],
    "Two elements": lambda: [9, 4],
    "Empty array": lambda: [],
    "Negative values": lambda: [12, -7, 25, 0, -18, 6, -7, 31],
}


# ==========================================================================
# 3. The 3D animation lives in bars_3d.py
# ==========================================================================


# ==========================================================================
# 4. The recursion tree
# ==========================================================================

TREE_FONT = "Segoe UI"

NODE_W = 58
NODE_H = 22
COL_GAP = 12
ROW_H = 44
PAD = 10


class TreeView:
    def __init__(self, canvas):
        self.canvas = canvas
        self.by_id = {}
        self.trace = None

    def set_trace(self, trace):
        self.trace = trace
        self.by_id = {node.id: node for node in (trace.nodes if trace else [])}
        self.canvas.yview_moveto(0)

    def draw(self, step_index, active_id):
        canvas = self.canvas
        canvas.delete("all")

        width = canvas.winfo_width()
        height = canvas.winfo_height()
        if width < 50 or height < 40:
            return

        nodes = self.trace.nodes if self.trace else []
        visible = [n for n in nodes if n.start_step <= step_index]
        visible_ids = {n.id for n in visible}
        roots = [n.id for n in nodes if n.parent_id is None and n.start_step <= step_index]

        positions = self._layout(roots, visible_ids)
        if not positions:
            canvas.configure(scrollregion=(0, 0, 0, 0))
            return

        max_x = max(p["x"] for p in positions.values())
        max_depth = max(p["y"] for p in positions.values())

        content_w = (max_x + 1) * (NODE_W + COL_GAP) + PAD * 2
        content_h = (max_depth + 1) * ROW_H + PAD * 2 + 8

        # scale down only when the tree is wider than the panel
        scale = min(1.0, (width - 4) / float(content_w))
        canvas.configure(scrollregion=(0, 0, content_w * scale, content_h * scale))

        # edges first, so the boxes sit on top of them
        for node in visible:
            if node.parent_id is None:
                continue
            p = positions.get(node.id)
            pp = positions.get(node.parent_id)
            if not p or not pp:
                continue
            x1 = (PAD + p["x"] * (NODE_W + COL_GAP) + NODE_W / 2.0) * scale
            y1 = (PAD + p["y"] * ROW_H) * scale
            x2 = (PAD + pp["x"] * (NODE_W + COL_GAP) + NODE_W / 2.0) * scale
            y2 = (PAD + pp["y"] * ROW_H + NODE_H) * scale
            mid = (y1 + y2) / 2.0
            canvas.create_line(x2, y2, x2, mid, x1, mid, x1, y1, fill="#cbd5e1")

        for node in visible:
            p = positions.get(node.id)
            if not p:
                continue
            x = (PAD + p["x"] * (NODE_W + COL_GAP)) * scale
            y = (PAD + p["y"] * ROW_H) * scale
            w = NODE_W * scale
            h = NODE_H * scale
            finished = step_index > node.end_step
            is_active = node.id == active_id

            if is_active:
                fill, outline, ink = "#dbeafe", "#2563eb", "#1d4ed8"
            elif finished:
                fill, outline, ink = "#f1f5f9", "#d7e0ea", "#7b8ca3"
            else:
                fill, outline, ink = "#ffffff", "#94a3b8", "#334155"

            canvas.create_rectangle(x, y, x + w, y + h, fill=fill, outline=outline,
                                    width=2 if is_active else 1)
            canvas.create_text(x + w / 2.0, y + h / 2.0,
                               text="[%d..%d]" % (node.low, node.high),
                               fill=ink, font=(TREE_FONT, 7, "bold" if is_active else "normal"))

            if is_active and (y < canvas.canvasy(0) or y + h > canvas.canvasy(height)):
                canvas.yview_moveto(max(0.0, (y - (height - h) / 2) / (content_h * scale)))

    def _layout(self, roots, visible_ids):
        """Leaves left to right, every parent centred over its children."""
        positions = {}
        slot = [0]

        def walk(node_id, depth):
            node = self.by_id.get(node_id)
            if node is None or node_id not in visible_ids:
                return None
            child_xs = []
            for child_id in node.children:
                child_x = walk(child_id, depth + 1)
                if child_x is not None:
                    child_xs.append(child_x)
            if child_xs:
                x = (child_xs[0] + child_xs[-1]) / 2.0
            else:
                x = slot[0]
                slot[0] += 1
            positions[node_id] = {"x": x, "y": depth}
            return x

        for root_id in roots:
            walk(root_id, 0)
        return positions


# ==========================================================================
# 5. The text panels (counters, description, call stack, pseudocode)
# ==========================================================================

PANELS_FONT = "Segoe UI"
MONO = "Consolas"

INK = "#16233a"
INK_SOFT = "#4c5f78"
INK_FAINT = "#7b8ca3"


class Panels:
    def __init__(self, counters_frame, desc_parent, stack_frame, code_parent):
        self.comparisons = self._counter(counters_frame, "COMPARISONS", 0)
        self.swaps = self._counter(counters_frame, "SWAPS", 1)
        self.depth = self._counter(counters_frame, "RECURSION DEPTH", 2)
        self.step = self._counter(counters_frame, "STEP", 3)

        self.desc = tk.Label(
            desc_parent, text="Enter an array and press Sort to build the step sequence.",
            bg="#f7f9fc", fg=INK, font=(PANELS_FONT, 10), anchor="w", justify="left",
            wraplength=760, padx=10, pady=7, relief="flat",
            highlightbackground="#dbe3ec", highlightthickness=1,
        )
        self.desc.pack(fill="x", pady=(6, 10))

        self.stack = tk.Listbox(
            stack_frame, height=5, font=(MONO, 9), activestyle="none",
            bg="#fbfcfe", fg=INK, relief="flat",
            highlightbackground="#dbe3ec", highlightthickness=1,
            selectbackground="#e8effc", selectforeground="#1d4ed8",
        )
        self.stack.pack(fill="both", expand=True)

        self.code = tk.Text(
            code_parent, height=11, width=34, font=(MONO, 8), bg="#f8fafc",
            fg=INK_SOFT, relief="flat", highlightbackground="#dbe3ec",
            highlightthickness=1, wrap="none", padx=8, pady=6, cursor="arrow",
        )
        self.code.pack(fill="both", expand=True)
        self.code.tag_configure("active", background="#fff3d6", foreground="#7a4a00",
                                font=(MONO, 8, "bold"))
        self._fill_code()

    # ------------------------------------------------------------------
    def _counter(self, parent, label, column):
        block = tk.Frame(parent, bg="#ffffff")
        block.grid(row=0, column=column, sticky="w", padx=(0, 26))
        tk.Label(block, text=label, bg="#ffffff", fg=INK_FAINT,
                 font=(PANELS_FONT, 7, "bold")).pack(anchor="w")
        value = tk.Label(block, text="0", bg="#ffffff", fg=INK, font=(PANELS_FONT, 15, "bold"))
        value.pack(anchor="w")
        return value

    def _fill_code(self):
        self.code.configure(state="normal")
        self.code.delete("1.0", "end")
        for line in PSEUDOCODE:
            self.code.insert("end", line + "\n")
        self.code.configure(state="disabled")
        self._active_line = None

    # ------------------------------------------------------------------
    def update(self, step, index, total):
        self.comparisons.configure(text=str(step.comparisons) if step else "0")
        self.swaps.configure(text=str(step.swaps) if step else "0")
        self.depth.configure(text=str(step.depth) if step else "0")
        self.step.configure(text="%d / %d" % (index + 1, total))

        self.desc.configure(
            text=step.desc if step else "Enter an array and press Sort to build the step sequence."
        )

        # call stack: innermost frame first, highlighted
        self.stack.delete(0, "end")
        frames = list(reversed(step.stack)) if step else []
        if not frames:
            self.stack.insert("end", "  No active calls.")
        for position, frame in enumerate(frames):
            self.stack.insert("end", "  quicksort(%d, %d)      depth %d"
                              % (frame["low"], frame["high"], frame["depth"]))
            if position == 0:
                self.stack.itemconfig(0, background="#e8effc", foreground="#1d4ed8",
                                      selectbackground="#e8effc", selectforeground="#1d4ed8")

        # pseudocode: highlight the line that is executing
        line = step.code_line if step else None
        if line != self._active_line:
            self.code.configure(state="normal")
            self.code.tag_remove("active", "1.0", "end")
            if line is not None:
                self.code.tag_add("active", "%d.0" % line, "%d.end" % line)
                self.code.see("%d.0" % line)
            self.code.configure(state="disabled")
            self._active_line = line


# ==========================================================================
# 6. The input row and the playback controls
# ==========================================================================

CTRL_FONT = "Segoe UI"
CTRL_MONO = "Consolas"

CTRL_INK = "#16233a"
CTRL_INK_SOFT = "#4c5f78"
CTRL_INK_FAINT = "#7b8ca3"
LINE = "#c3d0e0"
ACCENT = "#2563eb"
PRESET_PLACEHOLDER = "Test cases..."

PIVOT_CHOICES = [
    ("Last element", "last"),
    ("First element", "first"),
    ("Middle element", "middle"),
    ("Median of three", "median3"),
]


def _button(parent, text, command, primary=False, width=None):
    style = {
        "font": (CTRL_FONT, 9, "bold" if primary else "normal"),
        "relief": "flat", "bd": 0, "padx": 12, "pady": 6, "cursor": "hand2",
        "activebackground": "#dbe7fb" if not primary else "#1d4ed8",
    }
    if primary:
        style.update(bg=ACCENT, fg="#ffffff", activeforeground="#ffffff")
    else:
        style.update(bg="#ffffff", fg=CTRL_INK, highlightbackground=LINE, highlightthickness=1)
    if width:
        style["width"] = width
    return tk.Button(parent, text=text, command=command, **style)


class Controls:
    """Builds and wires the two control rows."""

    def __init__(self, setup_frame, playback_frame, handlers):
        self.handlers = handlers

        # ---------------- setup row: runtime array entry ----------------
        left = tk.Frame(setup_frame, bg="#ffffff")
        left.pack(side="left", fill="both", expand=True)

        tk.Label(left, text="ARRAY TO SORT (ENTERED AT RUNTIME)", bg="#ffffff",
                 fg=CTRL_INK_FAINT, font=(CTRL_FONT, 7, "bold")).pack(anchor="w")

        entry_row = tk.Frame(left, bg="#ffffff")
        entry_row.pack(fill="x", pady=(4, 0))

        self.entry = tk.Entry(entry_row, font=(CTRL_MONO, 11), bg="#fbfcfe", fg=CTRL_INK,
                              relief="flat", highlightbackground=LINE,
                              highlightcolor=ACCENT, highlightthickness=1)
        self.entry.pack(side="left", fill="x", expand=True, ipady=5)
        self.entry.bind("<Return>", lambda event: self.submit())

        self.sort_button = _button(entry_row, "Sort", self.submit, primary=True)
        self.sort_button.pack(side="left", padx=(8, 0))

        self.hint = tk.Label(
            left, text="Whole numbers separated by commas or spaces. "
                       "Up to 60 values, each between -999 and 999. Press Enter to sort.",
            bg="#ffffff", fg=CTRL_INK_FAINT, font=(CTRL_FONT, 8), anchor="w", justify="left",
        )
        self.hint.pack(anchor="w", pady=(5, 0))

        self.error = tk.Label(left, text="", bg="#fdeaea", fg="#a52121", font=(CTRL_FONT, 9),
                              anchor="w", justify="left", padx=8, pady=4)
        self._error_visible = False

        # ---------------- setup row: presets and pivot strategy ---------
        right = tk.Frame(setup_frame, bg="#ffffff")
        right.pack(side="right", fill="y", padx=(16, 0))

        preset_box = tk.Frame(right, bg="#ffffff")
        preset_box.pack(side="left", padx=(0, 10))
        tk.Label(preset_box, text="TEST CASE", bg="#ffffff", fg=CTRL_INK_FAINT,
                 font=(CTRL_FONT, 7, "bold")).pack(anchor="w")
        self.preset_var = tk.StringVar(value=PRESET_PLACEHOLDER)
        self.preset = tk.OptionMenu(preset_box, self.preset_var, PRESET_PLACEHOLDER, *PRESETS)
        self._style_menu(self.preset, width=22)
        self.preset.pack(fill="x", pady=(3, 0))
        self.preset_var.trace_add("write", self._on_preset)

        pivot_box = tk.Frame(right, bg="#ffffff")
        pivot_box.pack(side="left", padx=(0, 10))
        tk.Label(pivot_box, text="PIVOT STRATEGY", bg="#ffffff", fg=CTRL_INK_FAINT,
                 font=(CTRL_FONT, 7, "bold")).pack(anchor="w")
        self.pivot_var = tk.StringVar(value=PIVOT_CHOICES[0][0])
        self.pivot = tk.OptionMenu(pivot_box, self.pivot_var,
                                   *[name for name, _ in PIVOT_CHOICES])
        self._style_menu(self.pivot, width=18)
        self.pivot.pack(fill="x", pady=(3, 0))
        self.pivot_var.trace_add("write", self._on_pivot)

        random_box = tk.Frame(right, bg="#ffffff")
        random_box.pack(side="left")
        tk.Label(random_box, text=" ", bg="#ffffff", font=(CTRL_FONT, 7)).pack(anchor="w")
        self.random_button = _button(random_box, "Random array", self.on_random)
        self.random_button.pack(fill="x", pady=(3, 0))

        # ---------------- playback row ----------------------------------
        self.play_button = _button(playback_frame, "\u25b6 Play", self.handlers["on_play_pause"],
                                   primary=True, width=10)
        self.play_button.pack(side="left")

        self.prev_button = _button(playback_frame, "\u25c0 Step back", self.handlers["on_prev"])
        self.prev_button.pack(side="left", padx=(8, 0))

        self.next_button = _button(playback_frame, "Step forward \u25b6", self.handlers["on_next"])
        self.next_button.pack(side="left", padx=(8, 0))

        self.reset_button = _button(playback_frame, "\u27f2 Reset", self.handlers["on_reset"])
        self.reset_button.pack(side="left", padx=(8, 0))

        self.end_button = _button(playback_frame, "\u23ed End", self.handlers["on_end"])
        self.end_button.pack(side="left", padx=(8, 0))

        speed_box = tk.Frame(playback_frame, bg="#ffffff")
        speed_box.pack(side="right")
        tk.Label(speed_box, text="SPEED", bg="#ffffff", fg=CTRL_INK_FAINT,
                 font=(CTRL_FONT, 7, "bold")).pack(side="left", padx=(0, 6))
        self.speed = tk.Scale(speed_box, from_=1, to=10, orient="horizontal",
                              showvalue=False, length=130, bg="#ffffff",
                              troughcolor="#e2e8f0", highlightthickness=0, bd=0,
                              command=self._on_speed)
        self.speed.set(5)
        self.speed.pack(side="left")
        self.speed_out = tk.Label(speed_box, text="5x", bg="#ffffff", fg=CTRL_INK_SOFT,
                                  font=(CTRL_FONT, 9, "bold"), width=3)
        self.speed_out.pack(side="left", padx=(4, 0))

    # ------------------------------------------------------------------
    def _style_menu(self, menu, width=20):
        menu.configure(font=(CTRL_FONT, 9), bg="#fbfcfe", fg=CTRL_INK, relief="flat",
                       highlightbackground=LINE, highlightthickness=1,
                       activebackground="#eef4ff", anchor="w", padx=6, pady=4,
                       width=width)
        menu["menu"].configure(font=(CTRL_FONT, 9))

    # ---------------- callbacks ----------------------------------------
    def submit(self):
        values, error = parse_array(self.entry.get())
        if error:
            self.show_error(error)
            return
        self.show_error(None)
        self.handlers["on_sort"](values, self.pivot_strategy())

    def on_random(self):
        self.set_input(random_array(12))
        self.preset_var.set(PRESET_PLACEHOLDER)
        self.submit()

    def _on_preset(self, *_args):
        name = self.preset_var.get()
        if name in PRESETS:
            self.set_input(PRESETS[name]())
            self.submit()

    def _on_pivot(self, *_args):
        # re-run the current array with the new strategy
        self.submit()

    def _on_speed(self, value):
        self.speed_out.configure(text="%sx" % int(float(value)))
        self.handlers["on_speed"](int(float(value)))

    # ---------------- helpers ------------------------------------------
    def pivot_strategy(self):
        name = self.pivot_var.get()
        for label, key in PIVOT_CHOICES:
            if label == name:
                return key
        return "last"

    def set_input(self, values):
        self.entry.delete(0, "end")
        self.entry.insert(0, ", ".join(str(v) for v in values))

    def set_playing(self, playing):
        self.play_button.configure(text="\u275a\u275a Pause" if playing else "\u25b6 Play",
                                   bg="#b45309" if playing else ACCENT,
                                   activebackground="#92400e" if playing else "#1d4ed8")

    def show_error(self, message):
        if message:
            self.error.configure(text=message)
            if not self._error_visible:
                self.error.pack(fill="x", pady=(6, 0))
                self._error_visible = True
        elif self._error_visible:
            self.error.pack_forget()
            self._error_visible = False


# ==========================================================================
# 7. The application shell and the player
# ==========================================================================

APP_FONT = "Segoe UI"

BG = "#eef2f7"
CARD = "#ffffff"
APP_LINE = "#dbe3ec"
APP_INK = "#16233a"
APP_INK_SOFT = "#4c5f78"
APP_INK_FAINT = "#7b8ca3"

# Speed slider 1..10 -> milliseconds between automatic steps.
SPEED_DELAYS = [1400, 1000, 720, 520, 380, 260, 170, 110, 70, 40]


def card(parent):
    """A white panel with a thin border, like the cards in the web build."""
    return tk.Frame(parent, bg=CARD, highlightbackground=APP_LINE, highlightthickness=1)


def section_label(parent, text):
    return tk.Label(parent, text=text, bg=CARD, fg=APP_INK_FAINT, font=(APP_FONT, 8, "bold"),
                    anchor="w")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Quick Sort Visualizer - CO 209")
        self.geometry("1400x880")
        self.minsize(1200, 760)
        self.configure(bg=BG)

        self.trace = None
        self.index = 0
        self.playing = False
        self.speed = 5
        self._after_id = None

        self._build_layout()
        self._bind_keys()

        start = random_array(10)
        self.controls.set_input(start)
        self.load(start, "last")

    # ------------------------------------------------------------------
    # layout
    # ------------------------------------------------------------------
    def _build_layout(self):
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        # ---- header ---------------------------------------------------
        header = tk.Frame(self, bg=BG)
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 8))

        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left")
        tk.Label(title_box, text="Quick Sort Visualizer", bg=BG, fg=APP_INK,
                 font=(APP_FONT, 17, "bold")).pack(anchor="w")
        tk.Label(title_box, text="CO 209 - Algorithms Analysis & Design  |  "
                                "Interactive Algorithm Visualizer",
                 bg=BG, fg=APP_INK_SOFT, font=(APP_FONT, 9)).pack(anchor="w")

        chips = tk.Frame(header, bg=BG)
        chips.pack(side="right", pady=(6, 0))
        for text, bg, fg in (("Divide & Conquer", "#ffffff", APP_INK_SOFT),
                             ("Average O(n log n)", "#ffffff", APP_INK_SOFT),
                             ("Worst O(n^2)", "#fdf3e3", "#b45309")):
            tk.Label(chips, text=text, bg=bg, fg=fg, font=(APP_FONT, 8, "bold"),
                     padx=9, pady=3, highlightbackground=APP_LINE,
                     highlightthickness=1).pack(side="left", padx=(6, 0))

        # ---- setup card ----------------------------------------------
        setup = card(self)
        setup.grid(row=1, column=0, sticky="ew", padx=18)
        inner = tk.Frame(setup, bg=CARD, padx=16, pady=12)
        inner.pack(fill="both", expand=True)

        # ---- main area ------------------------------------------------
        main = tk.Frame(self, bg=BG)
        main.grid(row=2, column=0, sticky="nsew", padx=18, pady=12)
        main.grid_rowconfigure(0, weight=1)
        main.grid_columnconfigure(0, weight=1)

        stage = card(main)
        stage.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        stage.grid_columnconfigure(0, weight=1)
        stage.grid_rowconfigure(0, weight=1)
        stage_inner = tk.Frame(stage, bg=CARD, padx=16, pady=12)
        stage_inner.grid(row=0, column=0, sticky="nsew")
        stage_inner.grid_columnconfigure(0, weight=1)
        stage_inner.grid_rowconfigure(1, weight=1)

        counters = tk.Frame(stage_inner, bg=CARD)
        counters.grid(row=0, column=0, sticky="ew")
        legend = tk.Frame(counters, bg=CARD)
        legend.grid(row=0, column=4, sticky="e")
        counters.grid_columnconfigure(4, weight=1)
        for text, color in (("active range", COLORS["in_range"]),
                            ("pivot", COLORS["pivot"]),
                            ("comparing", COLORS["compare"]),
                            ("swapping", COLORS["swap"]),
                            ("sorted", COLORS["sorted"])):
            item = tk.Frame(legend, bg=CARD)
            item.pack(side="left", padx=(10, 0))
            tk.Frame(item, bg=color, width=10, height=10).pack(side="left", padx=(0, 4))
            tk.Label(item, text=text, bg=CARD, fg=APP_INK_SOFT, font=(APP_FONT, 8)).pack(side="left")

        self.bars_canvas = tk.Canvas(stage_inner, bg=CARD, height=330,
                                     highlightthickness=0)
        self.bars_canvas.grid(row=1, column=0, sticky="nsew", pady=(10, 0))

        desc_holder = tk.Frame(stage_inner, bg=CARD)
        desc_holder.grid(row=2, column=0, sticky="ew")

        play_holder = tk.Frame(stage_inner, bg=CARD)
        play_holder.grid(row=3, column=0, sticky="ew", pady=(0, 2))

        tk.Label(stage_inner,
                 text="Keyboard: Space play/pause  -  right arrow step forward  -  "
                      "left arrow step back  -  R reset",
                 bg=CARD, fg=APP_INK_FAINT, font=(APP_FONT, 8), anchor="w").grid(
            row=4, column=0, sticky="ew", pady=(8, 0))

        # ---- side column ---------------------------------------------
        side = tk.Frame(main, bg=BG)
        side.grid(row=0, column=1, sticky="ns")

        tree_card = card(side)
        tree_card.pack(fill="x")
        tree_inner = tk.Frame(tree_card, bg=CARD, padx=12, pady=10)
        tree_inner.pack(fill="both", expand=True)
        section_label(tree_inner, "RECURSION TREE").pack(anchor="w")
        tk.Label(tree_inner, text="One box per quicksort(low, high) call. Blue is running now.",
                 bg=CARD, fg=APP_INK_FAINT, font=(APP_FONT, 8), anchor="w",
                 justify="left", wraplength=330).pack(anchor="w", pady=(2, 6))
        tree_holder = tk.Frame(tree_inner, bg=CARD)
        tree_holder.pack(fill="both", expand=True)
        self.tree_canvas = tk.Canvas(tree_holder, bg="#fbfcfe", width=326, height=152,
                                     highlightbackground=APP_LINE, highlightthickness=1)
        tree_scroll = tk.Scrollbar(tree_holder, orient="vertical",
                                   command=self.tree_canvas.yview)
        self.tree_canvas.configure(yscrollcommand=tree_scroll.set)
        tree_scroll.pack(side="right", fill="y")
        self.tree_canvas.pack(side="left", fill="both", expand=True)
        self.tree_canvas.bind("<Configure>", lambda event: self.render())

        stack_card = card(side)
        stack_card.pack(fill="x", pady=(12, 0))
        stack_inner = tk.Frame(stack_card, bg=CARD, padx=12, pady=10)
        stack_inner.pack(fill="both", expand=True)
        section_label(stack_inner, "CALL STACK").pack(anchor="w", pady=(0, 6))

        code_card = card(side)
        code_card.pack(fill="both", expand=True, pady=(12, 0))
        code_inner = tk.Frame(code_card, bg=CARD, padx=12, pady=10)
        code_inner.pack(fill="both", expand=True)
        section_label(code_inner, "PSEUDOCODE").pack(anchor="w", pady=(0, 6))

        # ---- views, panels, controls ---------------------------------
        self.bars = Bars3DView(self.bars_canvas)
        self.tree = TreeView(self.tree_canvas)
        self.panels = Panels(counters, desc_holder, stack_inner, code_inner)

        self.controls = Controls(inner, play_holder, {
            "on_sort": self.load,
            "on_play_pause": self.toggle_play,
            "on_prev": self.on_prev,
            "on_next": self.on_next,
            "on_reset": self.on_reset,
            "on_end": self.on_end,
            "on_speed": self.set_speed,
        })

        # ---- footer ---------------------------------------------------
        self.status = tk.Label(self, text="Ready.", bg=BG, fg=APP_INK_FAINT,
                               font=(APP_FONT, 8), anchor="w")
        self.status.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 10))

    def _bind_keys(self):
        self.bind("<space>", self._on_key)
        self.bind("<Right>", self._on_key)
        self.bind("<Left>", self._on_key)
        self.bind("<r>", self._on_key)
        self.bind("<R>", self._on_key)

    def _on_key(self, event):
        # do not steal keys while the user is typing in the input field
        if isinstance(self.focus_get(), (tk.Entry, tk.Text)):
            return
        if event.keysym == "space":
            self.toggle_play()
        elif event.keysym == "Right":
            self.pause()
            self.step_by(1)
        elif event.keysym == "Left":
            self.pause()
            self.step_by(-1)
        elif event.keysym in ("r", "R"):
            self.pause()
            self.go_to(0)

    # ------------------------------------------------------------------
    # trace
    # ------------------------------------------------------------------
    def load(self, values, strategy="last"):
        """Build a fresh trace for `values` and jump to its first step."""
        self.pause()
        self.trace = build_trace(values, strategy)
        self.tree.set_trace(self.trace)
        self.index = 0
        if values:
            self.status.configure(
                text="%d steps recorded  -  %d comparisons  -  %d swaps"
                     % (len(self.trace.steps), self.trace.comparisons, self.trace.swaps))
        else:
            self.status.configure(text="1 step recorded  -  empty input")
        self.render()

    # ------------------------------------------------------------------
    # playback
    # ------------------------------------------------------------------
    def toggle_play(self):
        if self.playing:
            self.pause()
        else:
            self.play()

    def play(self):
        if not self.trace or len(self.trace.steps) < 2:
            return
        if self.index >= len(self.trace.steps) - 1:
            self.go_to(0)
        self.playing = True
        self.controls.set_playing(True)
        self._schedule()

    def pause(self):
        self.playing = False
        if self._after_id is not None:
            self.after_cancel(self._after_id)
            self._after_id = None
        if getattr(self, "controls", None):
            self.controls.set_playing(False)
        self.bars.finish()

    def _schedule(self):
        if self._after_id is not None:
            self.after_cancel(self._after_id)
        self._after_id = self.after(SPEED_DELAYS[self.speed - 1], self._tick)

    def _tick(self):
        self._after_id = None
        if not self.playing:
            return
        self.step_by(1)
        if self.index >= len(self.trace.steps) - 1:
            self.pause()
        else:
            self._schedule()

    def set_speed(self, value):
        self.speed = max(1, min(10, int(value)))
        if self.playing:
            self._schedule()

    def step_by(self, delta):
        if self.trace:
            delay = SPEED_DELAYS[self.speed - 1]
            transition_ms = min(340, delay * 3 // 4) if self.playing else 310
            self.go_to(self.index + delta, transition_ms=transition_ms)

    def go_to(self, target, *, transition_ms=0):
        if not self.trace:
            return
        last = len(self.trace.steps) - 1
        self.index = max(0, min(last, target))
        self.render(transition_ms=transition_ms)

    # ------------------------------------------------------------------
    # callbacks used by the controls
    # ------------------------------------------------------------------
    def on_prev(self):
        self.pause()
        self.step_by(-1)

    def on_next(self):
        self.pause()
        self.step_by(1)

    def on_reset(self):
        self.pause()
        self.go_to(0)

    def on_end(self):
        self.pause()
        self.go_to(len(self.trace.steps) - 1 if self.trace else 0)

    # ------------------------------------------------------------------
    # rendering
    # ------------------------------------------------------------------
    def render(self, *, transition_ms=0):
        if not self.trace:
            return
        step = self.trace.steps[self.index]
        self.bars.show(step, transition_ms)
        self.tree.draw(self.index, step.node_id)
        self.panels.update(step, self.index, len(self.trace.steps))


def main():
    app = App()
    app.mainloop()


# ==========================================================================
# Entry point
# ==========================================================================

if __name__ == "__main__":
    main()
