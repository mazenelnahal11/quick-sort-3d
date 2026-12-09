"""Perspective rendering and swap animation for the quicksort trace."""

from math import ceil, cos, pi, radians, sin
from time import monotonic


COLORS = {
    "base": "#8499b5",
    "in_range": "#3b6fd4",
    "pivot": "#e08b1a",
    "compare": "#d63b3b",
    "swap": "#1f9d55",
    "sorted": "#0f9488",
}

BACKGROUND = "#f8fafd"
FLOOR = "#edf2fa"
ACTIVE_FLOOR = "#dce8fa"
GRID = "#ccd9eb"
TEXT = "#334155"
MUTED = "#5b6f8b"
FONT = "Segoe UI"
DEFAULT_VIEW = (22, 19)
PLANE_DEPTH = 1.55

# Each cuboid face gives its outward axis, direction, corners, and brightness.
FACES = (
    (2, -1, (0, 1, 2, 3), 0.85),
    (2, 1, (4, 5, 6, 7), 1.00),
    (0, -1, (0, 3, 7, 4), 0.76),
    (0, 1, (1, 2, 6, 5), 0.74),
    (1, -1, (0, 1, 5, 4), 0.66),
    (1, 1, (3, 2, 6, 7), 1.25),
)


def shade(color, brightness):
    rgb = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{min(255, round(channel * brightness)):02x}" for channel in rgb)


FACE_COLORS = {
    name: tuple(shade(color, face[3]) for face in FACES)
    for name, color in COLORS.items()
}


class Camera:
    """Project world coordinates onto the canvas from an orbiting viewpoint."""

    def __init__(self, yaw, pitch, width, height, half_width, bottom, top):
        yaw, pitch = radians(yaw), radians(pitch)
        self.yaw_sin, self.yaw_cos = sin(yaw), cos(yaw)
        self.pitch_sin, self.pitch_cos = sin(pitch), cos(pitch)
        self.target_y = (bottom + top) / 2
        self.distance = max(13, 3.3 * half_width)
        self.eye = (
            self.distance * self.yaw_sin * self.pitch_cos,
            self.target_y + self.distance * self.pitch_sin,
            self.distance * self.yaw_cos * self.pitch_cos,
        )
        corners = [
            self._perspective((x, y, z))
            for x in (-half_width, half_width)
            for y in (bottom, top)
            for z in (-PLANE_DEPTH, PLANE_DEPTH)
        ]
        xs, ys, _ = zip(*corners)
        left, right = min(xs), max(xs)
        upper, lower = min(ys), max(ys)
        self.scale = min((width - 72) / (right - left), (height - 78) / (lower - upper))
        self.origin_x = width / 2 - self.scale * (left + right) / 2
        self.origin_y = height / 2 - 14 - self.scale * (upper + lower) / 2

    def _perspective(self, point):
        x, y, z = point
        y -= self.target_y
        across = self.yaw_cos * x - self.yaw_sin * z
        forward = self.yaw_sin * x + self.yaw_cos * z
        up = self.pitch_cos * y - self.pitch_sin * forward
        depth = self.pitch_sin * y + self.pitch_cos * forward
        factor = self.distance / (self.distance - depth)
        return across * factor, -up * factor, depth

    def project(self, point):
        x, y, depth = self._perspective(point)
        return self.origin_x + self.scale * x, self.origin_y + self.scale * y, depth

    def path(self, *points):
        return [coordinate for point in points for coordinate in self.project(point)[:2]]


class SwapAnimation:
    """Move the two values along separate depth paths toward their new slots."""

    def __init__(self, indices, milliseconds):
        self.indices = tuple(indices)
        self.started = monotonic()
        self.seconds = milliseconds / 1000

    def progress(self):
        return min(1.0, (monotonic() - self.started) / self.seconds)

    def position(self, index, x, spacing, progress):
        left, right = self.indices
        other, lane = (right, 1) if index == left else (left, -1)
        remaining = (1 + cos(pi * progress)) / 2
        arc = sin(pi * progress)
        return x + (other - index) * spacing * remaining, 0.27 * arc, lane * 1.03 * arc


class Bars3DView:
    """Draw the current Step and interpolate recorded swaps in either direction."""

    def __init__(self, canvas):
        self.canvas = canvas
        self.step = None
        self.motion = None
        self._timer = None
        self._drag = None
        self.yaw, self.pitch = DEFAULT_VIEW
        canvas.configure(bg=BACKGROUND, cursor="hand2")
        canvas.bind("<Configure>", self.redraw)
        canvas.bind("<ButtonPress-1>", self._begin_drag)
        canvas.bind("<B1-Motion>", self._orbit)
        canvas.bind("<Double-Button-1>", self._reset_view)
        canvas.bind("<Destroy>", self._cancel_motion)

    def show(self, step, transition_ms=0):
        previous = self.step
        if step is previous:
            return
        self._cancel_motion()
        self.step = step
        if transition_ms and previous and abs(step.index - previous.index) == 1:
            later = step if step.index > previous.index else previous
            if later.swap_indices:
                self.motion = SwapAnimation(later.swap_indices, transition_ms)
                self._animate()
                return
        self.redraw()

    def finish(self):
        if self.motion is not None:
            self._cancel_motion()
            self.redraw()

    def _cancel_motion(self, _event=None):
        if self._timer is not None:
            self.canvas.after_cancel(self._timer)
            self._timer = None
        self.motion = None

    def _animate(self):
        self._timer = None
        if self.motion.progress() >= 1:
            self.motion = None
        self.redraw()
        if self.motion is not None:
            self._timer = self.canvas.after(15, self._animate)

    def _begin_drag(self, event):
        self._drag = event.x, event.y

    def _orbit(self, event):
        if self._drag is None:
            return
        x, y = self._drag
        self.yaw = max(-45, min(45, self.yaw + (event.x - x) * 0.25))
        self.pitch = max(8, min(40, self.pitch - (event.y - y) * 0.20))
        self._drag = event.x, event.y
        self.redraw()

    def _reset_view(self, _event):
        self._drag = None
        self.yaw, self.pitch = DEFAULT_VIEW
        self.redraw()

    def redraw(self, _event=None):
        canvas = self.canvas
        width, height = canvas.winfo_width(), canvas.winfo_height()
        canvas.delete("all")
        if self.step is None or width < 140 or height < 130:
            return
        step = self.step
        if not step.array:
            canvas.create_text(width / 2, height / 2, text="Empty array",
                               fill=MUTED, font=(FONT, 13))
            return

        count = len(step.array)
        spacing = min(1.48, 23 / count)
        slots = [(index - (count - 1) / 2) * spacing for index in range(count)]
        half_width = max(1.65, count * spacing / 2 + 0.35)
        largest = max(0, max(step.array))
        smallest = min(0, min(step.array))
        unit = 6 / max(1, largest - smallest)
        floor = smallest * unit - 0.56
        camera = Camera(self.yaw, self.pitch, width, height, half_width, floor, largest * unit + 0.65)
        self._draw_floor(camera, step, slots, spacing, half_width, floor)

        motion = self.motion
        progress = motion.progress() if motion else 1.0
        moving = motion.indices if motion else ()
        settled = set(step.sorted_indices)
        faces = []
        labels = []
        half_bar_width = 0.34 * spacing
        half_bar_depth = max(0.15, half_bar_width)
        show_values = camera.scale * spacing >= 32
        for index, (center, value) in enumerate(zip(slots, step.array)):
            x, lift, z = center, 0, 0
            if index in moving:
                x, lift, z = motion.position(index, x, spacing, progress)

            end = unit * value
            if end == 0:
                end = 0.08
            lower, upper = sorted((lift, lift + end))
            colors = self._bar_colors(step, index, settled, moving)
            faces.extend(self._box_faces(
                camera, index, colors,
                (x - half_bar_width, x + half_bar_width, lower, upper,
                 z - half_bar_depth, z + half_bar_depth),
            ))
            if show_values or index in moving or index == step.pivot_index or index == step.compare_index:
                label_z = z + half_bar_depth if value < 0 else z - half_bar_depth
                px, py, depth = camera.project((x, lift + end, label_z))
                labels.append((depth, px, py + (9 if value < 0 else -9), value))

        for _, shape, color, index in sorted(faces, key=lambda face: face[0]):
            canvas.create_polygon(shape, fill=color, tags=("bar", f"bar_{index}"))
        for _, x, y, value in sorted(labels):
            canvas.create_text(x, y, text=str(value), fill=TEXT, font=(FONT, 8), tags="bar_value")

        self._draw_indices(camera, step, slots, floor, width)
        canvas.create_text(width - 12, 10, text="Drag to rotate  /  Double-click to reset",
                           anchor="ne", fill=MUTED, font=(FONT, 8))

    def _draw_floor(self, camera, step, slots, spacing, half_width, floor):
        canvas = self.canvas

        def surface(left, right, near, far):
            return camera.path((left, floor, far), (right, floor, far),
                               (right, floor, near), (left, floor, near))

        canvas.create_polygon(surface(-half_width, half_width, PLANE_DEPTH, -PLANE_DEPTH),
                              fill=FLOOR, outline=GRID, tags="floor")
        if step.low is not None:
            canvas.create_polygon(surface(slots[step.low] - spacing / 2, slots[step.high] + spacing / 2,
                                          PLANE_DEPTH, -PLANE_DEPTH),
                                  fill=ACTIVE_FLOOR, tags="active_range")
        for x in slots:
            canvas.create_line(camera.path((x, floor, -PLANE_DEPTH), (x, floor, PLANE_DEPTH)),
                               fill=GRID)

        left, right = (-half_width, 0, 0.76), (half_width, 0, 0.76)
        canvas.create_line(camera.path(left, right),
                           fill="#95aac5", dash=(4, 4), tags="zero_axis")
        x, y, _ = camera.project(left)
        canvas.create_text(x - 7, y, text="0", anchor="e", fill=MUTED, font=(FONT, 7))

    @staticmethod
    def _bar_colors(step, index, settled, moving):
        if index in moving or index in step.swap_indices:
            name = "swap"
        elif index == step.compare_index:
            name = "compare"
        elif index == step.pivot_index:
            name = "pivot"
        elif index in settled:
            name = "sorted"
        elif step.low is not None and step.low <= index <= step.high:
            name = "in_range"
        else:
            name = "base"
        return FACE_COLORS[name]

    @staticmethod
    def _box_faces(camera, index, colors, bounds):
        left, right, lower, upper, back, front = bounds
        vertices = (
            (left, lower, back), (right, lower, back), (right, upper, back), (left, upper, back),
            (left, lower, front), (right, lower, front), (right, upper, front), (left, upper, front),
        )
        projected = [camera.project(vertex) for vertex in vertices]
        for (axis, direction, ids, _), color in zip(FACES, colors):
            if direction * (camera.eye[axis] - vertices[ids[0]][axis]) > 0:
                points = [projected[i] for i in ids]
                shape = [coordinate for x, y, _ in points for coordinate in (x, y)]
                depth = sum(point[2] for point in points) / 4
                yield depth, shape, color, index

    def _draw_indices(self, camera, step, slots, floor, width):
        canvas = self.canvas
        rail = [camera.project((x, floor, PLANE_DEPTH))[:2] for x in slots]
        min_gap = min((b[0] - a[0] for a, b in zip(rail, rail[1:])), default=32)
        every = max(1, ceil(22 / max(1, min_gap)))
        for index in range(0, len(rail), every):
            x, y = rail[index]
            canvas.create_text(x, y + 6, text=str(index), fill=MUTED, font=(FONT, 7), tags="bar_index")

        for pointer, index, color, offset in (
            ("i", step.i, "#2563eb", -9), ("j", step.j, "#b91c1c", 9),
        ):
            if index is not None and 0 <= index < len(rail):
                x, y = rail[index]
                label_x = x + (offset if step.i == step.j else 0)
                canvas.create_line(x, y + 12, label_x, y + 18, fill=color)
                canvas.create_text(label_x, y + 24, text=pointer, fill=color,
                                   font=(FONT, 9, "bold"), tags=f"pointer_{pointer}")

        if step.low is None:
            return
        x0, y0 = rail[step.low]
        x1, y1 = rail[step.high]
        canvas.create_line(x0 - 6, y0 + 30, x0 - 6, y0 + 35, x1 + 6, y1 + 35,
                           x1 + 6, y1 + 30, fill="#95aac5", tags="bounds")
        if x1 - x0 < 100:
            label_x = max(55, min(width - 55, (x0 + x1) / 2))
            canvas.create_text(label_x, (y0 + y1) / 2 + 46,
                               text=f"low {step.low} / high {step.high}",
                               fill=MUTED, font=(FONT, 8), tags="bounds")
        else:
            for kind, index, x, y in (("low", step.low, x0, y0), ("high", step.high, x1, y1)):
                canvas.create_text(x, y + 46, text=f"{kind} {index}",
                                   fill=MUTED, font=(FONT, 8), tags="bounds")
