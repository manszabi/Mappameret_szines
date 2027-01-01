# Mappaméret

Windows 11-re készült Python program, amely megmutatja, mi mennyi helyet foglal egy könyvtárban. Minden elem mellett színes csík jelzi a méretet: a legkisebb hideg kék és a legrövidebb, a legnagyobb meleg piros és a leghosszabb (lineáris skálán).

![Képernyőkép példaadatokkal, Linuxon](kepernyokep.png)

## Indítás

Python 3.8 vagy újabb kell hozzá, más csomag nem.

```bash
python mappameret.py
```

Könyvtárat is meg lehet adni:

```bash
python mappameret.py "D:\Adatok"
```

## Mit tud

- A mappák mérete a teljes tartalmukat jelenti, a rejtett és rendszerfájlokkal együtt.
- Felül a meghajtó teljes és foglalt mérete látszik, százalékban is.
- Dupla kattintás: belépés a mappába. Jobb kattintás: megnyitás, megjelenítés az Intézőben, útvonal másolása.
- F5: frissítés. Alt+Fel: egy szinttel feljebb. PageUp, PageDown: lapozás.
- Csak olvas, semmit nem töröl és nem módosít.

## Jó tudni

- A ⚠ jel azt mutatja, hogy volt olvashatatlan elem. Ilyenkor segíthet az „Újraindítás rendszergazdaként” gomb.
- Alvó lemeznél vagy nem elérhető hálózati mappánál alul a „Várakozás a mappára” felirat látszik. A válaszig a régi lista marad a képernyőn, és közben másik mappát is meg lehet nyitni.
- A más helyre mutató linkek nem számítanak bele az összegbe.
- A program megjegyzi a már kiszámolt méreteket; ha közben változott valami, frissíteni kell.
- A több néven is szereplő fájlokat (hard link) többször számolja, ezért a `C:\Windows` nagyobbnak látszhat a valósnál.
- A legtöbb fájlnál a fájl méretét mutatja, nem a lemezen foglalt helyet. Kivétel a tömörített és a csak felhőben lévő fájl.

## Tesztek

```bash
python tests/test_mappameret.py
```

Ideiglenes mappában dolgoznak, a saját fájlokhoz nem nyúlnak. Minden feltöltésnél lefutnak a GitHubon is, Windowson és Linuxon.

## Licenc

[MIT](LICENSE)
