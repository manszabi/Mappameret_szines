"""A Mappaméret tesztjei. Külön csomag nem kell hozzájuk.

    python tests/test_mappameret.py

Linuxon, képernyő nélkül:  xvfb-run -a python3 tests/test_mappameret.py
Minden ideiglenes mappában történik, a saját fájljaidhoz nem nyúlnak.
"""
import os
import queue
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mappameret as m  # noqa: E402

WINDOWS = os.name == "nt"


class Alap(unittest.TestCase):
    def setUp(self):
        self.gyoker = tempfile.mkdtemp(prefix="mappameret_")
        self.addCleanup(shutil.rmtree, m.long_path(self.gyoker), ignore_errors=True)

    def ut(self, *nevek):
        return os.path.join(self.gyoker, *nevek)

    def mappa(self, *nevek):
        os.makedirs(m.long_path(self.ut(*nevek)), exist_ok=True)
        return self.ut(*nevek)

    def fajl(self, *nevek, meret=0):
        self.mappa(*nevek[:-1])
        with open(m.long_path(self.ut(*nevek)), "wb") as f:
            f.write(b"x" * meret)
        return self.ut(*nevek)

    def meret(self, *nevek, cache=None):
        return m.dir_size(m.long_path(self.ut(*nevek)), {} if cache is None else cache, threading.Event())

    def sorok(self, path):
        """A program háttérszála által küldött sorok: {név: (méret, fajta, hibák)}"""
        ki = queue.Queue()
        m.scan(path, {}, threading.Event(), ki)
        uzenetek = list(ki.queue)
        self.assertEqual(uzenetek[-1], ("done", None))
        return {i.name: (i.size, i.kind, i.errors) for fajta, i in uzenetek if fajta == "item"}


def tiltott_scandir(*reszek, utana=0):
    """Olyan os.scandir, amely a megadott nevű mappáknál hibát ad (utana: ennyi elem után)."""
    eredeti = os.scandir

    class Felbeszakado:
        def __init__(self, path):
            self.it, self.maradt = eredeti(path), utana

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.it.close()

        def __iter__(self):
            return self

        def __next__(self):
            if not self.maradt:
                raise OSError(5, "Olvasási hiba")
            self.maradt -= 1
            return next(self.it)

    def scandir(path):
        if os.path.basename(path) not in reszek:
            return eredeti(path)
        if utana:
            return Felbeszakado(path)
        raise PermissionError(13, "A hozzáférés megtagadva", path)

    return mock.patch("os.scandir", scandir)


class Meretszamitas(Alap):
    def test_a_teljes_tartalom_szamit(self):
        self.fajl("a", "1", meret=100)
        self.fajl("a", "b", "2", meret=200)
        self.fajl("a", "b", "c", ".rejtett", meret=300)
        self.mappa("a", "ures")
        self.assertEqual(self.meret("a"), (600, 0))

    def test_260_karakternel_hosszabb_utvonal(self):
        nevek = ["hosszú mappanév %02d" % i for i in range(20)]
        self.assertGreater(len(self.fajl("a", *nevek, "fájl.bin", meret=1234)), 350)
        self.assertEqual(self.meret("a"), (1234, 0))

    def test_olvashatatlan_mappa(self):
        self.fajl("a", "jó", "1", meret=100)
        self.fajl("a", "tiltott", "2", meret=200)
        with tiltott_scandir("tiltott"):
            self.assertEqual(self.meret("a"), (100, 1))

    def test_felbeszakadt_olvasasnal_megmarad_ami_megvolt(self):
        for i in range(5):
            self.fajl("a", str(i), meret=1000)
        with tiltott_scandir("a", utana=3):
            self.assertEqual(self.meret("a"), (3000, 1))

    def test_a_kiszamolt_meretet_megjegyzi(self):
        self.fajl("a", "b", "1", meret=100)
        cache = {}
        self.assertEqual(self.meret("a", cache=cache), (100, 0))
        with mock.patch("os.scandir", side_effect=AssertionError("újra olvasta")):
            self.assertEqual(self.meret("a", cache=cache), (100, 0))
            self.assertEqual(self.meret("a", "b", cache=cache), (100, 0))

    def test_megszakitas(self):
        self.fajl("a", "1", meret=100)
        stop, cache = threading.Event(), {}
        stop.set()
        with self.assertRaises(m.Cancelled):
            m.dir_size(m.long_path(self.ut("a")), cache, stop)
        self.assertEqual(cache, {})

    def test_linkek_nem_szamitanak(self):
        self.fajl("mashol", "nagy", meret=5000)
        self.fajl("a", "1", meret=100)
        try:
            os.symlink(self.ut("mashol"), self.ut("a", "mappalink"), target_is_directory=True)
            os.symlink(self.ut("mashol", "nagy"), self.ut("a", "fajllink"))
            os.readlink(self.ut("a", "fajllink"))
        except OSError as exc:
            self.skipTest("itt nem hozható létre szimbolikus link: %s" % exc)
        self.assertEqual(self.meret("a"), (100, 0))
        self.assertEqual(self.sorok(self.ut("a")), {
            "1": (100, "file", 0), "mappalink": (0, "link", 0), "fajllink": (0, "link", 0)})

    def test_kiiras(self):
        for meret, szoveg in ((0, "0 B"), (1023, "1023 B"), (1024, "1,0 KB"), (1024**2 - 1, "1,0 MB"),
                              (1536 * 1024**2, "1,5 GB"), (2 * 1024**4, "2,00 TB")):
            self.assertEqual(m.human(meret), szoveg)

    def test_szinek(self):
        kek, piros = "#285aff", "#f02323"
        self.assertEqual([m.color(m.ratio(i, 10, 30)) for i in (10, 30)], [kek, piros])
        self.assertEqual(m.color(m.ratio(7, 7, 7)), piros)
        self.assertEqual(m.color(m.ratio(0, 0, 0)), kek)  # csupa üres elem


@unittest.skipUnless(WINDOWS, "csak Windowson")
class WindowsFajlrendszer(Alap):
    def parancs(self, *args):
        try:
            return subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
        except OSError:
            return False

    def test_csatolasi_pont(self):
        import _winapi
        self.fajl("mashol", "nagy", meret=5000)
        self.fajl("a", "1", meret=100)
        try:
            _winapi.CreateJunction(self.ut("mashol"), self.ut("a", "csatolt"))
        except OSError as exc:
            self.skipTest("itt nem hozható létre csatolási pont: %s" % exc)
        self.assertEqual(self.meret("a"), (100, 0))
        self.assertEqual(self.sorok(self.ut("a"))["csatolt"], (0, "link", 0))

    def test_rejtett_es_rendszerfajl(self):
        self.parancs("attrib", "+h", "+s", self.fajl("a", "rejtett", meret=700))
        self.assertEqual(self.meret("a"), (700, 0))

    def test_szokozre_es_pontra_vegzodo_mappanev(self):
        self.fajl("a", "szóköz ", "1", meret=100)
        self.fajl("a", "pont.", "2", meret=200)
        self.assertEqual(self.sorok(self.ut("a")), {"szóköz ": (100, "dir", 0), "pont.": (200, "dir", 0)})
        self.assertEqual(self.sorok(self.ut("a", "szóköz ")), {"1": (100, "file", 0)})

    def test_halozati_utvonal(self):
        self.fajl("a", "b", "1", meret=100)
        meghajto, tobbi = os.path.splitdrive(self.ut("a"))
        unc = "\\\\localhost\\" + meghajto[0] + "$" + tobbi
        if not os.path.isdir(unc):
            self.skipTest("a rendszergazdai megosztás itt nem érhető el")
        self.assertEqual(self.sorok(unc), {"b": (100, "dir", 0)})
        gyoker, teljes, foglalt = m.check_dir(unc)
        self.assertEqual(gyoker, "\\\\localhost\\" + meghajto[0] + "$\\")
        self.assertTrue(0 < foglalt < teljes)

    def test_ritka_es_tomoritett_fajl(self):
        """Ezeknél a lemezen foglalt hely számít, nem a névleges méret."""
        ritka, tomoritett = self.fajl("ritka", "1"), self.fajl("tomoritett", "1", meret=4 << 20)
        ritka_lett = self.parancs("fsutil", "sparse", "setflag", ritka)
        with open(ritka, "r+b") as f:
            f.seek(50 << 20)
            f.write(b"x")
        if not (ritka_lett and self.parancs("compact", "/c", tomoritett)
                and os.stat(tomoritett).st_file_attributes & 0x800):
            self.skipTest("ez a fájlrendszer nem tud ritka vagy tömörített fájlt")
        for nev, nevleges in (("ritka", 50 << 20), ("tomoritett", 4 << 20)):
            self.assertLess(self.meret(nev)[0], nevleges // 4, nev)

    def test_valodi_tiltas(self):
        self.fajl("a", "jó", "1", meret=100)
        tiltott = os.path.dirname(self.fajl("a", "tiltott", "2", meret=200))
        self.parancs("icacls", tiltott, "/deny", "*S-1-1-0:(RD)")
        self.addCleanup(self.parancs, "icacls", tiltott, "/remove:d", "*S-1-1-0")
        try:
            os.listdir(tiltott)
        except PermissionError:
            pass
        else:
            self.skipTest("a tiltás itt nem érvényesül")
        self.assertEqual(self.meret("a"), (100, 1))


class Ablak(Alap):
    def setUp(self):
        super().setUp()
        self.hibak = []
        figyelo = mock.patch.object(m.App, "report_callback_exception",
                                    lambda _, tipus, ertek, tb: self.hibak.append(repr(ertek)))
        figyelo.start()
        self.addCleanup(figyelo.stop)
        try:
            self.app = m.App()
        except tk.TclError as exc:
            self.skipTest("nincs képernyő: %s" % exc)
        self.app.geometry("+80+80")
        self.app.attributes("-topmost", True)
        self.addCleanup(self.bezar)
        self.var(0.2)

    def tearDown(self):
        self.assertEqual(self.hibak, [], "hiba egy eseménykezelőben")

    def bezar(self):
        """Az időzített hívásokat is törli, különben a következő teszt ablaka futtatná le őket."""
        for azonosito in self.app.tk.splitlist(self.app.tk.call("after", "info")):
            self.app.after_cancel(azonosito)
        self.app.destroy()

    # --- segédek
    def var(self, mp=0.05, amig=None):
        """Futtatja az ablakot. Visszaadja a leghosszabb szünetet, amíg nem reagált."""
        vege, szunet = time.monotonic() + mp, 0.0
        while time.monotonic() < vege and not (amig and amig()):
            kezdet = time.monotonic()
            self.app.update()
            szunet = max(szunet, time.monotonic() - kezdet)
            time.sleep(0.002)
        return szunet

    def megnyit(self, path):
        self.app.open_dir(path)
        self.var(15, lambda: self.app.path == path and not self.app.scanning)
        self.var(0.15)
        self.assertEqual(self.app.path, path)
        self.assertFalse(self.app.scanning)

    def lista(self, *elemek):
        """Kész lista a megadott (név, méret, fajta, hibák) sorokból."""
        self.app.path = self.gyoker
        self.app.items = [m.Item(*e) for e in elemek]
        self.app.top = 0
        self.app.draw()
        self.var()

    def szovegek(self):
        vaszon = self.app.canvas
        return [vaszon.itemcget(i, "text") for i in vaszon.find_all() if vaszon.type(i) == "text"]

    def kattint(self, sor):
        hely = {"x": 50, "y": int(self.app.row_h * (sor + 0.5))}
        self.app.canvas.event_generate("<Button-1>", **hely)
        self.app.canvas.event_generate("<ButtonRelease-1>", **hely)

    def helyi_menu(self, sor):
        with mock.patch.object(tk.Menu, "tk_popup"):
            self.app.on_menu(types.SimpleNamespace(y=int(self.app.row_h * (sor + 0.5)), x_root=0, y_root=0))
        menu = self.app.menu
        return {menu.entrycget(i, "label"): i for i in range(menu.index("end") + 1)}

    # --- lista
    def test_indulaskor(self):
        self.assertEqual(self.app.status.get(), "Válassz egy könyvtárat a Tallózás gombbal.")
        self.assertEqual(str(self.app.up_btn["state"]), "disabled")

    def test_megnyitas_belepes_vissza(self):
        self.fajl("nagy", "1", meret=3000)
        self.fajl("nagy", "belső", "2", meret=1000)
        self.fajl("közepes.bin", meret=2000)
        self.mappa("üres")
        self.megnyit(self.gyoker)
        sorrend = [("nagy", 4000), ("közepes.bin", 2000), ("üres", 0)]
        self.assertEqual([(i.name, i.size) for i in self.app.items], sorrend)
        self.assertEqual(self.app.status.get(), "Összesen: 5,9 KB   |   3 elem")
        self.assertRegex(self.app.drive_var.get(), r"Teljes: [\d,]+ .B \(100 %\)   \|   Foglalt: ")
        self.assertEqual(str(self.app.up_btn["state"]), "normal")
        self.kattint(0)
        self.kattint(0)
        self.var(15, lambda: self.app.path == self.ut("nagy") and not self.app.scanning)
        self.assertEqual([i.name for i in self.app.items], ["1", "belső"])
        self.app.go_up()
        self.var(15, lambda: self.app.path == self.gyoker and not self.app.scanning)
        self.assertEqual([(i.name, i.size) for i in self.app.items], sorrend)

    def test_a_gyokerben_nincs_feljebb(self):
        gyoker = os.path.splitdrive(self.gyoker)[0] + os.sep
        self.app.start_scan(gyoker, (gyoker, 100, 50))
        self.app.cancel_scan()
        self.assertEqual(str(self.app.up_btn["state"]), "disabled")

    def test_frissites_ujraszamol(self):
        self.fajl("a", "1", meret=100)
        self.megnyit(self.gyoker)
        self.fajl("a", "2", meret=900)
        self.megnyit(self.gyoker)
        self.assertEqual(self.app.items[0].size, 100)  # megjegyzett érték
        self.app.refresh()
        self.var(15, lambda: self.app.items and not self.app.scanning)
        self.assertEqual(self.app.items[0].size, 1000)

    def test_leallitas(self):
        self.fajl("a", "1", meret=100)
        with mock.patch.object(m, "dir_size", side_effect=m.Cancelled):
            self.megnyit(self.gyoker)
        self.assertIn("LEÁLLÍTVA, a lista hiányos", self.app.status.get())

    def test_ures_elemek_csikja_rovid_es_kek(self):
        self.lista(("a", 0, "dir", 0), ("b", 0, "file", 0))
        vaszon = self.app.canvas
        kekek = [vaszon.coords(i) for i in vaszon.find_all()
                 if vaszon.type(i) == "rectangle" and vaszon.itemcget(i, "fill") == m.color(0)]
        self.assertEqual(len(kekek), 4)  # elemenként egy négyzet és egy csík
        self.assertLess(max(jobb - bal for bal, _, jobb, _ in kekek), 20)

    def test_a_figyelmezteto_jel_hosszu_nevnel_is_latszik(self):
        self.lista(("hosszú mappanév " * 10, 1000, "dir", 3), ("rövid", 10, "dir", 1), ("ép " * 50, 5, "dir", 0))
        nevek = [s for s in self.szovegek() if s.startswith("📁")]
        self.assertEqual([s.endswith(" ⚠") for s in nevek], [True, True, False])
        hely = int(self.app.canvas.winfo_width() * 0.34)
        self.assertLessEqual(max(self.app.font.measure(s) for s in nevek), hely)

    # --- egér
    def test_dupla_kattintas_kozben_atrendezodo_lista(self):
        self.lista(("A", 300, "dir", 0), ("B", 200, "dir", 0), ("C", 100, "dir", 0))
        with mock.patch.object(self.app, "open_dir") as nyit:
            self.kattint(1)
            self.app.queue.put(("item", m.Item("ÚJ", 400, "dir", 0)))
            self.app.poll()
            self.assertEqual(self.app.items[1].name, "A")  # a B helyén már az A áll
            self.kattint(1)
            self.kattint(1)  # a harmadik gyors kattintásra már nem történik semmi
        nyit.assert_called_once_with(self.ut("B"))

    def test_fajlra_es_linkre_nem_lep_be(self):
        self.lista(("fájl", 300, "file", 0), ("link", 0, "link", 0))
        with mock.patch.object(self.app, "open_dir") as nyit:
            for sor in (0, 0, 1, 1, 9, 9):
                self.kattint(sor)
        nyit.assert_not_called()

    def gorget(self, elem, delta, erintopad=False):
        """Görgetés az elem fölött; Windowson valódi üzenettel."""
        if WINDOWS:
            import ctypes
            kuld = ctypes.WinDLL("user32").SendMessageW
            kuld.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
            x, y = elem.winfo_rootx() + 5, elem.winfo_rooty() + 30
            kuld(elem.winfo_id(), 0x020A, (delta & 0xFFFF) << 16, (y & 0xFFFF) << 16 | (x & 0xFFFF))
        elif erintopad:
            elem.event_generate("<TouchpadScroll>", x=5, y=30, delta=delta & 0xFFFF)
        else:
            elem.event_generate("<MouseWheel>", x=5, y=30, delta=delta)
        self.var(0.02)

    def test_egergorgo(self):
        self.lista(*(("elem%03d" % i, 1000 - i, "file", 0) for i in range(200)))
        for elem in (self.app.canvas, self.app.scroll):
            self.app.scroll_by(-1e9)
            self.gorget(elem, -120)
            self.assertAlmostEqual(self.app.top / self.app.row_h, 3, msg=str(elem))
            self.gorget(elem, 120)
            self.assertEqual(self.app.top, 0, str(elem))

    def test_erintopad(self):
        if not WINDOWS and tk.TkVersion < 9:
            self.skipTest("a Tk 8.6 Linuxon nem ismeri az érintőpad eseményét")
        self.lista(*(("elem%03d" % i, 1000 - i, "file", 0) for i in range(200)))
        for elem in (self.app.canvas, self.app.scroll):
            self.app.scroll_by(-1e9)
            for _ in range(24):
                self.gorget(elem, -10, erintopad=True)
            self.assertAlmostEqual(self.app.top / self.app.row_h, 6, msg=str(elem))
            for _ in range(12):
                self.gorget(elem, 10, erintopad=True)
            self.assertAlmostEqual(self.app.top / self.app.row_h, 3, msg=str(elem))

    def test_gorgetosav(self):
        self.lista(*(("elem%03d" % i, 1000 - i, "file", 0) for i in range(200)))
        for parancs, sor in ((("scroll", "2", "units"), 2), (("scroll", "1.5", "units"), 3.5),
                             (("moveto", "0.5"), 100), (("moveto", "0"), 0)):
            self.app.tk.call(self.app.scroll["command"], *parancs)
            self.assertAlmostEqual(self.app.top / self.app.row_h, sor)

    def test_helyi_menu(self):
        self.lista(("mappa", 300, "dir", 0), ("fájl", 200, "file", 0))
        for _ in range(20):
            self.helyi_menu(0)
        self.assertEqual(sum(isinstance(w, tk.Menu) for w in self.app.winfo_children()), 1)
        self.assertNotIn("Megnyitás itt", self.helyi_menu(1))
        with mock.patch.object(self.app, "open_dir") as nyit:
            self.app.menu.invoke(self.helyi_menu(0)["Megnyitás itt"])
        nyit.assert_called_once_with(self.ut("mappa"))
        self.app.menu.invoke(self.helyi_menu(1)["Útvonal másolása"])
        self.assertEqual(self.app.clipboard_get(), self.ut("fájl"))

    @unittest.skipUnless(WINDOWS, "csak Windowson")
    def test_az_igazi_intezot_inditja(self):
        """Puszta névvel az aktuális mappában lévő idegen explorer.exe indulna el."""
        self.lista(("vessző, szóköz", 300, "dir", 0))
        with mock.patch("subprocess.Popen") as indit:
            self.app.menu.invoke(self.helyi_menu(0)["Megjelenítés az Intézőben"])
        program, argumentum = indit.call_args[0][0].split(" ", 1)
        self.assertTrue(os.path.isfile(program.strip('"')), program)
        self.assertEqual(os.path.dirname(program.strip('"')).lower(), os.environ["SystemRoot"].lower())
        self.assertEqual(argumentum, '/select,"%s"' % self.ut("vessző, szóköz"))

    # --- hibák, lassú mappák
    def test_nem_letezo_mappa(self):
        self.fajl("a", "1", meret=100)
        self.megnyit(self.gyoker)
        elotte = self.app.items
        with mock.patch("tkinter.messagebox.showerror") as uzenet:
            self.app.open(self.ut("nincs ilyen"))
            self.var(5, lambda: uzenet.called)
        self.assertIn(self.ut("nincs ilyen"), uzenet.call_args[0][1])
        self.assertEqual((self.app.path, self.app.items), (self.gyoker, elotte))

    def test_hibauzenet_kod_es_utvonal_nelkul(self):
        with tiltott_scandir(os.path.basename(self.gyoker)):
            self.megnyit(self.gyoker)
        self.assertTrue(self.app.status.get().endswith("|   HIBA: A hozzáférés megtagadva"), self.app.status.get())

    def lassu_isdir(self):
        """Alvó lemez vagy kikapcsolt hálózati gép: a „lassú…” mappák csak a kapu nyitása után válaszolnak."""
        isdir, kapu = os.path.isdir, threading.Event()

        def lassan(path):
            if os.path.basename(path).startswith("lassú"):
                kapu.wait(10)
            return isdir(path)

        csere = mock.patch("os.path.isdir", lassan)
        csere.start()
        self.addCleanup(csere.stop)
        self.addCleanup(kapu.set)
        return kapu

    def test_lassu_mappa_alatt_is_mukodik_az_ablak(self):
        regi, lassu1, lassu2 = (self.mappa(n) for n in ("régi", "lassú 1", "lassú 2"))
        self.fajl("régi", "1", meret=100)
        self.megnyit(regi)
        kapu = self.lassu_isdir()
        for path in (lassu1, lassu2):
            kezdet = time.monotonic()
            self.app.open_dir(path)
            self.assertLess(time.monotonic() - kezdet, 1)
            self.assertLess(self.var(0.4), 1)
            self.assertTrue(self.app.status.get().startswith("Várakozás a mappára: %s   |" % path))
            self.assertEqual([i.name for i in self.app.items], ["1"])  # addig a régi lista marad
        kapu.set()
        self.var(5, lambda: self.app.path == lassu2)
        self.assertEqual(self.app.path, lassu2)
        self.assertNotIn("Várakozás", self.app.status.get())

    def test_a_keson_erkezo_valasz_nem_ir_felul(self):
        lassu, masik = self.mappa("lassú"), self.mappa("másik")
        kapu = self.lassu_isdir()
        self.app.open_dir(lassu)
        self.var(0.3)
        self.megnyit(masik)
        kapu.set()
        self.var(0.4)
        self.assertEqual(self.app.path, masik)
        self.assertNotIn("Várakozás", self.app.status.get())

    def test_inditas_parancssorbol(self):
        """A "C:\\mappa\\" alakból a Windows idézőjelre végződő szöveget ad át: ezt is érteni kell."""
        self.fajl("a", "1", meret=100)
        sorok = []

        def mainloop(app, _=0):
            self.app, regi = app, self.app
            self.var(15, lambda: app.items and not app.scanning)
            sorok.extend(app.items)
            self.bezar()
            self.app = regi

        with mock.patch("tkinter.Misc.mainloop", mainloop), \
                mock.patch("sys.argv", ["mappameret.py", self.gyoker + os.sep + '"']):
            runpy.run_path(m.__file__, run_name="__main__")
        self.assertEqual([tuple(i) for i in sorok], [("a", 100, "dir", 0)])


if __name__ == "__main__":
    unittest.main()
