"""Mappaméret - megmutatja, mi mennyi helyet foglal egy könyvtárban.

Windows 11, Python 3.8+, külön csomag nem kell hozzá.
Indítás:  python mappameret.py [könyvtár]
A program csak olvas, semmit nem töröl és nem módosít.
"""
import os
import queue
import shutil
import stat
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import NamedTuple

WINDOWS = os.name == "nt"
BG, ROW_ALT, HOVER = "#1e1f24", "#24262c", "#343741"
TEXT, MUTED = "#f0f0f0", "#a0a4ae"

if WINDOWS:
    import ctypes
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.GetCompressedFileSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
    _k32.GetCompressedFileSizeW.restype = wintypes.DWORD

# Tömörített, ritka (sparse) vagy csak a felhőben lévő (OneDrive) fájlok:
# ezeknél a névleges méret eltér a lemezen ténylegesen foglalt helytől.
SPECIAL_ATTRS = 0x200 | 0x800 | 0x1000 | 0x40000 | 0x400000
LINK_TAGS = (0xA0000003, 0xA000000C)  # junction, szimbolikus link


class Cancelled(Exception):
    pass


class Item(NamedTuple):
    """A lista egy sora."""
    name: str
    size: int
    kind: str    # "dir", "file" vagy "link"
    errors: int  # ennyi olvashatatlan elem volt benne


# ---------------------------------------------------------------- méretszámítás

def long_path(path):
    """A 260 karakternél hosszabb útvonalak is működjenek Windowson."""
    if not WINDOWS or path.startswith("\\\\?\\"):
        return path
    if path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + path[2:]
    return "\\\\?\\" + path


def is_link(entry, st):
    return entry.is_symlink() or getattr(st, "st_reparse_tag", 0) in LINK_TAGS


def file_size(entry, st):
    if WINDOWS and st.st_file_attributes & SPECIAL_ATTRS:
        high = wintypes.DWORD()
        ctypes.set_last_error(0)
        low = _k32.GetCompressedFileSizeW(entry.path, ctypes.byref(high))
        if low != 0xFFFFFFFF or ctypes.get_last_error() == 0:
            return (high.value << 32) + low
    return st.st_size


def list_dir(path):
    """(bejegyzések, hibák száma) - félbeszakadt olvasásnál is megmarad, ami addig megvolt."""
    entries = []
    try:
        with os.scandir(path) as it:
            for entry in it:
                entries.append(entry)
    except OSError:
        return entries, 1
    return entries, 0


def dir_size(path, cache, cancel):
    """(méret, olvashatatlan elemek száma) - rejtett és rendszerfájlokkal együtt.

    Saját vermet használ rekurzió helyett, így bármilyen mély mappával elboldogul.
    """
    if path in cache:
        return cache[path]
    entries, errors = list_dir(path)
    stack = [[path, entries, 0, errors]]  # útvonal, hátralévő elemek, méret, hibák
    while True:
        if cancel.is_set():
            raise Cancelled
        frame = stack[-1]
        if not frame[1]:  # ez a mappa kész, az eredménye a szülőjéhez adódik
            stack.pop()
            cache[frame[0]] = (frame[2], frame[3])
            if not stack:
                return cache[path]
            stack[-1][2] += frame[2]
            stack[-1][3] += frame[3]
            continue
        entry = frame[1].pop()
        try:
            st = entry.stat(follow_symlinks=False)
            if is_link(entry, st):
                continue  # máshová mutat: duplán számolna, vagy körbe-körbe járna
            if not stat.S_ISDIR(st.st_mode):
                frame[2] += file_size(entry, st)
            elif entry.path in cache:
                frame[2] += cache[entry.path][0]
                frame[3] += cache[entry.path][1]
            else:
                entries, errors = list_dir(entry.path)
                stack.append([entry.path, entries, 0, errors])
        except OSError:
            frame[3] += 1


def check_dir(path):
    """(a meghajtó gyökere, teljes és foglalt mérete), vagy None, ha nincs ilyen könyvtár.

    Háttérszálon fut: alvó lemeznél vagy kikapcsolt hálózati gépnél sokáig várhat a válaszra.
    """
    if not os.path.isdir(long_path(path)):
        return None
    root = os.path.splitdrive(path)[0] + os.sep
    try:
        total, used, _ = shutil.disk_usage(root)
    except OSError:
        total = used = 0
    return root, total, used


def scan(path, cache, cancel, out):
    """Háttérszál: elemenként küldi az eredményt az out sorba."""
    try:
        with os.scandir(long_path(path)) as it:
            entries = list(it)
        out.put(("count", len(entries)))
        dirs = []
        for entry in entries:
            if cancel.is_set():
                raise Cancelled
            try:
                st = entry.stat(follow_symlinks=False)
                if is_link(entry, st):
                    out.put(("item", Item(entry.name, 0, "link", 0)))
                elif stat.S_ISDIR(st.st_mode):
                    dirs.append(entry)
                else:
                    out.put(("item", Item(entry.name, file_size(entry, st), "file", 0)))
            except OSError:
                out.put(("item", Item(entry.name, 0, "file", 1)))
        for entry in dirs:
            out.put(("current", entry.name))
            size, errors = dir_size(entry.path, cache, cancel)
            out.put(("item", Item(entry.name, size, "dir", errors)))
        out.put(("done", None))
    except Cancelled:
        out.put(("cancelled", None))
    except Exception as exc:
        # A strerror a Windows saját szövege ("A hozzáférés megtagadva"), kód és útvonal nélkül.
        out.put(("error", getattr(exc, "strerror", None) or str(exc)))


# ------------------------------------------------------------------ megjelenítés

def human(size):
    for unit in ("B", "KB", "MB", "GB"):
        if round(size, 1) < 1024:  # kerekítés után se legyen "1024,0 KB"
            return (f"{size} B" if unit == "B" else f"{size:.1f} {unit}").replace(".", ",")
        size /= 1024
    return f"{size:.2f} TB".replace(".", ",")


def ratio(size, low, high):
    """0.0 = a legkisebb talált méret, 1.0 = a legnagyobb."""
    if high <= low:
        return 1.0 if high else 0.0  # csupa üres elemnél ne legyen hosszú és piros a csík
    return (size - low) / (high - low)


# Hidegtől a melegig: kék, türkiz, zöld, sárga, piros
PALETTE = [(40, 90, 255), (0, 200, 230), (60, 200, 90), (255, 210, 40), (240, 35, 35)]


def color(t):
    """Hideg kék (0.0) -> meleg piros (1.0), egyenletes átmenettel."""
    pos = t * (len(PALETTE) - 1)
    i = min(int(pos), len(PALETTE) - 2)
    mix = [round(a + (b - a) * (pos - i)) for a, b in zip(PALETTE[i], PALETTE[i + 1])]
    return "#%02x%02x%02x" % tuple(mix)


class App(tk.Tk):
    def __init__(self, start=None):
        super().__init__()
        self.title("Mappaméret")
        inch = self.winfo_fpixels("1i")
        width = min(int(inch * 10.5), int(self.winfo_screenwidth() * 0.9))
        height = min(int(inch * 7), int(self.winfo_screenheight() * 0.8))
        self.geometry(f"{width}x{height}")
        self.minsize(min(int(inch * 6.5), width), min(int(inch * 3), height))
        self.path = None
        self.items = []
        self.cache = {}
        self.queue = queue.Queue()
        self.cancel = threading.Event()
        self.scanning = False
        self.expected = 0
        self.current = ""
        self.state_text = ""
        self.top = 0       # görgetés képpontban
        self.hover = None
        self.pressed = None  # az első kattintással kijelölt mappa
        self.answer = None   # a legutóbb kért mappa válasza ide érkezik
        self.waiting = ""    # erre a mappára várunk
        self.path_var = tk.StringVar()
        self.status = tk.StringVar()

        self.font = tkfont.nametofont("TkDefaultFont").copy()
        self.font.configure(size=10)
        self.row_h = int(self.font.metrics("linespace") * 1.7)

        self.drive_var = tk.StringVar(value="Meghajtó: –")
        bold = self.font.copy()
        bold.configure(size=11, weight="bold")
        self.bold = bold  # hivatkozás kell rá, különben a Tk eldobja
        ttk.Label(self, textvariable=self.drive_var, font=bold,
                  padding=(8, 8, 8, 0)).pack(fill="x")

        bar = ttk.Frame(self, padding=8)
        bar.pack(fill="x")
        self.up_btn = ttk.Button(bar, text="↑ Fel", width=7, command=self.go_up, state="disabled")
        self.up_btn.pack(side="left")
        entry = ttk.Entry(bar, textvariable=self.path_var)
        entry.pack(side="left", fill="x", expand=True, padx=6)
        entry.bind("<Return>", lambda e: self.open(self.path_var.get()))
        ttk.Button(bar, text="Tallózás…", command=self.browse).pack(side="left")
        ttk.Button(bar, text="Frissítés", command=self.refresh).pack(side="left", padx=6)
        self.stop_btn = ttk.Button(bar, text="Leállítás", command=self.cancel_scan, state="disabled")
        self.stop_btn.pack(side="left")

        if WINDOWS and not ctypes.windll.shell32.IsUserAnAdmin():
            opts = ttk.Frame(self, padding=(8, 0, 8, 8))
            opts.pack(fill="x")
            ttk.Button(opts, text="Újraindítás rendszergazdaként",
                       command=self.restart_as_admin).pack(side="right")

        ttk.Label(self, textvariable=self.status, padding=8).pack(side="bottom", fill="x")
        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)
        self.scroll = ttk.Scrollbar(body, command=self.on_scrollbar)
        self.scroll.pack(side="right", fill="y")
        self.canvas = tk.Canvas(body, bg=BG, highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Leave>", lambda e: self.set_hover(None))
        self.canvas.bind("<Button-1>", self.on_press)
        self.canvas.bind("<Double-Button-1>", self.on_double)
        # A harmadik gyors kattintás már az új listát érné, és eggyel mélyebbre lépne.
        self.canvas.bind("<Triple-Button-1>", lambda e: None)
        self.canvas.bind("<Button-3>", self.on_menu)
        self.menu = tk.Menu(self, tearoff=False)
        for widget in (self, self.scroll):
            widget.bind("<MouseWheel>", lambda e: self.on_wheel(e.delta))
            if tk.TkVersion >= 9:  # újabb Pythonnal az érintőpad már külön eseményt küld
                widget.bind("<TouchpadScroll>", self.on_touchpad)
        self.bind("<F5>", lambda e: self.refresh())
        self.bind("<Alt-Up>", lambda e: self.go_up())
        self.bind("<Prior>", lambda e: self.scroll_by(-self.canvas.winfo_height()))
        self.bind("<Next>", lambda e: self.scroll_by(self.canvas.winfo_height()))

        self.after(100, self.poll)
        if start:
            self.after(50, lambda: self.open(start))

    # --- vezérlés
    def browse(self):
        chosen = filedialog.askdirectory(initialdir=self.path or os.path.expanduser("~"),
                                         title="Melyik könyvtárat nézzük meg?")
        if chosen:
            self.open(chosen)

    def open(self, path):
        """A felhasználó által megadott útvonal megnyitása."""
        path = path.strip().strip('"')
        if not path:
            return
        if WINDOWS and path.startswith("\\\\?\\"):  # a \\?\ előtagot a program maga teszi ki
            path = "\\\\" + path[8:] if path[4:8].upper() == "UNC\\" else path[4:]
        if WINDOWS and len(path) == 2 and path[1] == ":":
            path += "\\"  # a puszta "C:" az aktuális könyvtárat jelentené
        self.open_dir(os.path.abspath(path))

    def open_dir(self, path):
        """Kész, teljes útvonal megnyitása változtatás nélkül: az abspath és a
        strip elrontaná a szóközre vagy pontra végződő mappaneveket."""
        self.answer = answer = queue.Queue()
        threading.Thread(target=lambda: answer.put(check_dir(path)), daemon=True).start()
        self.wait_dir(path, answer, 0.2)

    def wait_dir(self, path, answer, timeout=0.0):
        """Helyi mappánál azonnal megvan a válasz. Ha nincs, az ablak tovább működik,
        a régi lista megmarad, és tizedmásodpercenként újra megnézzük."""
        if answer is not self.answer:
            return  # közben másik mappát kértek
        try:
            drive = answer.get(timeout=timeout)
        except queue.Empty:
            if self.waiting != path:
                self.waiting = path
                self.draw()
            self.after(100, self.wait_dir, path, answer)
            return
        self.answer, self.waiting = None, ""
        if drive:
            self.start_scan(path, drive)
        else:
            self.draw()
            messagebox.showerror("Mappaméret", f"Nincs ilyen könyvtár, vagy nem érhető el:\n{path}")

    def start_scan(self, path, drive):
        self.cancel.set()
        self.cancel = threading.Event()
        self.queue = queue.Queue()  # a régi szál üzenetei így nem keverednek ide
        self.path = path
        self.path_var.set(path)
        self.items, self.top, self.hover = [], 0, None
        self.expected, self.current, self.state_text = 0, "", ""
        self.up_btn.configure(state="disabled" if os.path.dirname(path) == path else "normal")
        self.update_drive(*drive)
        self.set_scanning(True)
        threading.Thread(target=scan, args=(path, self.cache, self.cancel, self.queue),
                         daemon=True).start()
        self.draw()

    def update_drive(self, root, total, used):
        """A meghajtó teljes és foglalt mérete, százalékban is."""
        if not total:
            self.drive_var.set(f"Meghajtó: {root}   |   a mérete nem olvasható")
            return
        pct = f"{100 * used / total:.1f}".replace(".", ",")
        self.drive_var.set(f"Meghajtó: {root}   |   Teljes: {human(total)} (100 %)"
                           f"   |   Foglalt: {human(used)} ({pct} %)")

    def refresh(self):
        if self.path:
            self.cache = {}
            self.open_dir(self.path)

    def go_up(self):
        if self.path and os.path.dirname(self.path) != self.path:
            self.open_dir(os.path.dirname(self.path))

    def cancel_scan(self):
        self.cancel.set()

    def set_scanning(self, on):
        self.scanning = on
        self.stop_btn.configure(state="normal" if on else "disabled")

    def restart_as_admin(self):
        args = [os.path.abspath(__file__)] + ([self.path] if self.path else [])
        # 32 feletti visszatérési érték = sikeres indítás
        if ctypes.windll.shell32.ShellExecuteW(
                None, "runas", sys.executable, subprocess.list2cmdline(args), None, 1) > 32:
            self.cancel.set()
            self.destroy()

    def poll(self):
        self.after(100, self.poll)  # legelöl, hogy egy hiba ne állítsa le a frissítést
        changed = False
        for _ in range(5000):
            try:
                kind, value = self.queue.get_nowait()
            except queue.Empty:
                break
            changed = True
            if kind == "item":
                self.items.append(value)
            elif kind == "count":
                self.expected = value
            elif kind == "current":
                self.current = value
            else:
                self.set_scanning(False)
                if kind == "cancelled":
                    self.state_text = "LEÁLLÍTVA, a lista hiányos"
                elif kind == "error":
                    self.state_text = f"HIBA: {value}"
        if changed:
            self.items.sort(key=lambda i: (-i.size, i.name.lower()))
            self.draw()

    # --- görgetés és egér
    def on_scrollbar(self, action, amount, unit=None):
        if action == "moveto":
            self.top = float(amount) * len(self.items) * self.row_h
            self.draw()
        else:
            page = self.canvas.winfo_height() if unit == "pages" else self.row_h
            self.scroll_by(float(amount) * page)  # az újabb Tk törtszámot is küldhet

    def on_wheel(self, delta):
        """120 egység, vagyis az egérgörgő egy kattanása, három sor."""
        self.scroll_by(-delta / 120 * 3 * self.row_h)
        return "break"  # a görgetősáv fölött a Tk saját görgetése ne adódjon hozzá

    def on_touchpad(self, event):
        dy = event.delta & 0xFFFF  # az alsó 16 bit a függőleges elmozdulás, előjelesen
        return self.on_wheel(dy - 0x10000 if dy >= 0x8000 else dy)

    def scroll_by(self, pixels):
        self.top += pixels
        self.draw()
        if self.hover is not None:  # az egér alatt most már másik sor van
            self.set_hover(self.row_at(self.canvas.winfo_pointery() - self.canvas.winfo_rooty()))

    def row_at(self, y):
        index = int((y + self.top) // self.row_h)
        return index if 0 <= index < len(self.items) else None

    def set_hover(self, index):
        if index != self.hover:
            self.hover = index
            self.draw()

    def on_motion(self, event):
        self.set_hover(self.row_at(event.y))

    def on_press(self, event):
        """Számolás közben a két kattintás között átrendeződhet a lista, ezért a dupla
        kattintás azt a mappát nyitja meg, amelyikre az első kattintás esett."""
        index = self.row_at(event.y)
        self.pressed = None
        if index is not None and self.items[index].kind == "dir":
            self.pressed = os.path.join(self.path, self.items[index].name)

    def on_double(self, event):
        path, self.pressed = self.pressed, None
        if path:
            self.open_dir(path)

    def on_menu(self, event):
        index = self.row_at(event.y)
        if index is None:
            return
        item = self.items[index]
        full = os.path.join(self.path, item.name)
        menu = self.menu
        menu.delete(0, "end")
        if item.kind == "dir":
            menu.add_command(label="Megnyitás itt", command=lambda: self.open_dir(full))
        if WINDOWS:
            # Teljes útvonallal: puszta név esetén a Windows előbb az aktuális mappában keresné.
            explorer = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "explorer.exe")
            menu.add_command(label="Megjelenítés az Intézőben",
                             command=lambda: subprocess.Popen(f'"{explorer}" /select,"{full}"'))
        menu.add_command(label="Útvonal másolása",
                         command=lambda: (self.clipboard_clear(), self.clipboard_append(full)))
        menu.tk_popup(event.x_root, event.y_root)

    # --- rajzolás (csak a látható sorok, így több ezer elemnél is gyors)
    def fit(self, text, width):
        if self.font.measure(text) <= width:
            return text
        low, high = 0, len(text)
        while low < high:
            mid = (low + high + 1) // 2
            if self.font.measure(text[:mid] + "…") <= width:
                low = mid
            else:
                high = mid - 1
        return text[:low] + "…"

    def draw(self):
        c, h = self.canvas, self.row_h
        c.delete("all")
        width, height = c.winfo_width(), c.winfo_height()
        content = max(len(self.items) * h, 1)
        self.top = max(0, min(self.top, content - height))
        self.scroll.set(self.top / content, min(1, (self.top + height) / content))
        total = sum(i.size for i in self.items)
        self.update_status(total)
        if not self.items:
            return

        # A linkek nem foglalnak helyet, ezért a skálába nem számítanak bele.
        sizes = [i.size for i in self.items if i.kind != "link"] or [0]
        low, high = min(sizes), max(sizes)
        pad = h // 3
        swatch = h - 2 * pad
        name_x = pad * 2 + swatch
        name_w = max(int(width * 0.34) - name_x, 60)
        pct_w = self.font.measure("100,0 %") + pad
        size_w = self.font.measure("1023,9 MB ") + pad
        bar_x = name_x + name_w + pad
        bar_max = max(width - bar_x - pct_w - size_w - 2 * pad, 20)
        bar_min = max(4, bar_max * 0.01)  # a legkisebb elem csíkja is látszódjon

        first = int(self.top // h)
        for index in range(first, min(len(self.items), first + height // h + 2)):
            name, size, kind, errors = self.items[index]
            y = index * h - self.top
            mid = y + h / 2
            fill = HOVER if index == self.hover else ROW_ALT if index % 2 else BG
            c.create_rectangle(0, y, width, y + h, fill=fill, width=0)
            label = {"dir": "📁 ", "file": "📄 ", "link": "🔗 "}[kind] + name
            warning = " ⚠" if errors else ""  # a hosszú név rövidül, a jel mindig látszik
            label = self.fit(label, name_w - self.font.measure(warning)) + warning
            c.create_text(name_x, mid, text=label, anchor="w",
                          fill=MUTED if kind == "link" else TEXT, font=self.font)
            if kind == "link":
                c.create_text(width - pad, mid, text="link, nem számít bele", anchor="e",
                              fill=MUTED, font=self.font)
                continue
            t = ratio(size, low, high)
            shade = color(t)
            c.create_rectangle(pad, y + pad, pad + swatch, y + h - pad, fill=shade, width=0)
            c.create_rectangle(bar_x, y + pad * 0.7, bar_x + bar_min + t * (bar_max - bar_min),
                               y + h - pad * 0.7, fill=shade, width=0)
            c.create_text(width - pad - pct_w, mid, text=human(size), anchor="e",
                          fill=TEXT, font=self.font)
            pct = f"{100 * size / total:.1f} %".replace(".", ",") if total else "–"
            c.create_text(width - pad, mid, text=pct, anchor="e", fill=MUTED, font=self.font)

    def update_status(self, total):
        parts = [f"Várakozás a mappára: {self.waiting}"] if self.waiting else []
        if not self.path:
            self.status.set(parts[0] if parts else "Válassz egy könyvtárat a Tallózás gombbal.")
            return
        parts += [f"Összesen: {human(total)}", f"{len(self.items)} elem"]
        errors = sum(i.errors for i in self.items)
        if errors:
            parts.append(f"⚠ {errors} elem nem olvasható")
        if self.scanning:
            parts.append(f"Számolás… {len(self.items)}/{self.expected}  {self.current}")
        if self.state_text:
            parts.append(self.state_text)
        self.status.set("   |   ".join(parts))


if __name__ == "__main__":
    if WINDOWS:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # éles kép nagyított kijelzőn
        except (AttributeError, OSError):
            pass
    App(sys.argv[1] if len(sys.argv) > 1 else None).mainloop()
