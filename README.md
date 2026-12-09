# Quick Sort 3D

An interactive CO 209 visualizer for Lomuto quicksort. Watch comparisons, pivots, and swaps in a 3D bar chart alongside the recursion tree, call stack, and pseudocode.

## Run the visualizer

1. Install Python 3 with Tkinter.
2. Clone this repository or extract the ZIP from **Code → Download ZIP**.
3. Open a terminal in the folder containing `app.py` and `bars_3d.py`.

### Windows

```powershell
py app.py
```

### macOS or Linux

```sh
python3 app.py
```

## Use the visualizer

- Enter up to 60 integers from −999 to 999, separated by commas or spaces, then click **Sort**. You can also select a test case or generate a random array.
- Choose the first, last, middle, or median-of-three pivot strategy.
- Use **Play**, **Step forward**, and **Step back** to follow the recorded sort. Use the speed slider to change playback speed.
- Drag inside the animation to rotate the camera. Double-click to reset the view.

`app.py` contains quicksort, the trace recorder, and the Tkinter controls. `bars_3d.py` renders the trace and animates swaps.
