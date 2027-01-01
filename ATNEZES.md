# Átnézés – 2026. december 31.

- **Branch:** `claude/atnezes-2026-12-31`, a `main` `eaf09ba` commitjára épül. Nem készült PR, és semmi nincs beolvasztva.
- **Verzió:** a projektnek nincs verziószáma.
- **Röviden:** 10 hibát javítottam, főleg a kezelésben. A méretek egy ritka olvasási hibát leszámítva eddig is jók voltak. A két legfontosabb hiba: **a mostani Pythonnal érintőpadon nem lehetett görgetni a listát**, és **számolás közben a dupla kattintás rossz mappát nyithatott meg**.

[Minden változás a GitHubon](https://github.com/manszabi/Mappameret_szines/compare/main...claude/atnezes-2026-12-31)

## 1. Javított hibák

Mindegyiket előidéztem a régi kódon, majd ellenőriztem, hogy az újon már nem jön elő.

| # | Mi volt a baj | Mikor jön elő | Javítás |
|---|---|---|---|
| 1 | **Az érintőpad nem görgette a listát.** | A python.org-ról letöltött Pythonnal 3.14.7-től és 3.15-től. Ezek új Tk-t (9-est) tartalmaznak, és az külön eseményt küld az érintőpadról. | A program ezt az eseményt is kezeli. A sebesség ugyanaz, mint a régebbi Pythonnal. |
| 2 | **Nem az a mappa nyílt meg, amelyikre kattintottál.** | Számolás közben, ha a dupla kattintás két kattintása között átrendeződött a lista. | Az a mappa nyílik meg, amelyikre az első kattintás esett. |
| 3 | **Befagyott az ablak.** | Ha a megnyitott mappa lassan válaszol, például alvó lemeznél vagy kikapcsolt hálózati gépnél. | Az ellenőrzés a háttérben fut, az ablak közben használható. |
| 4 | A ⚠ jel nem látszott, vagyis nem derült ki, hogy a méret hiányos. | Ha a mappa neve nem fért ki a helyére. | A név rövidül, a jel mindig látszik. |
| 5 | A görgetősáv fölött más volt a görgetés sebessége. Egy kattanás 3 helyett 7 sort lépett, az új Pythonnal az érintőpad egy 200 soros listán 3 helyett 46-ot. | Ha görgetés közben az egérmutató a görgetősávon áll. | Mindenhol ugyanannyit lép. |
| 6 | Az üres elemek csíkja teljes hosszú és piros volt, mintha azok lennének a legnagyobbak. | Ha a mappában minden elem 0 bájtos. | Rövid és kék. |
| 7 | Az addig megszámolt fájlok is kimaradtak az összegből. | Ha egy mappa olvasása félbeszakad, például hibás lemeznél. | Megmaradnak, a ⚠ pedig jelzi, hogy a méret hiányos. |
| 8 | Az Intéző helyett idegen program indulhatott el. A Windows a puszta `explorer` nevet előbb az aktuális mappában keresi. | Ha olyan mappából indítod a programot, amelyben van egy `explorer.exe` nevű fájl. | Az Intéző teljes útvonallal indul. |
| 9 | Nehezen olvasható volt a hibaszöveg: hibakód és kettőzött `\` jelek is voltak benne. | Ha a megnyitott mappához nincs jogod. | Csak a Windows saját szövege látszik. |
| 10 | Minden jobb kattintás új menüt hozott létre, és a régi a memóriában maradt. | Mindig. | Egyetlen menü van. |

## 2. Viselkedésváltozások – ezekre figyelj

- **Lassan válaszoló mappánál** alul a „Várakozás a mappára” felirat látszik. A régi lista addig a képernyőn marad, és közben másik mappát is megnyithatsz. Ha végül nem érhető el, a megszokott hibaüzenet jön.
- **A „↑ Fel” gomb szürke,** ha nincs feljebb mappa.

A színek, a csíkok és az elrendezés egyébként nem változott.

## 3. Modernizálás, rendbetétel

- **Tesztek.** 34 teszt készült, külön csomag nem kell hozzájuk. Indítás: `python tests/test_mappameret.py`.
- **Automatikus futtatás a GitHubon.** Minden feltöltésnél lefutnak valódi Windowson (Python 3.8, 3.13 és 3.15) és Linuxon is.
- **Olvashatóbb kód.** A lista sorainak adatai nevet kaptak: `i[1]` helyett `i.size`.
- **README.** Bekerült a helyi menü „Megnyitás itt” pontja, a lapozás, a várakozás és a tesztek.
- **`.gitignore`** a Python ideiglenes fájljaira.

## 4. Amit nem változtattam meg, de érdemes eldöntened

1. **Honnan induljon a csíkok hossza?** Most a legkisebb elemé a legrövidebb, akkor is, ha alig kisebb a legnagyobbnál. Ha egy mappában csak egy 100 és egy 99 MB-os elem van, az első csíkja 470 képpont, a másodiké 5. Azt javaslom, hogy a hossz nullától induljon, a szín maradjon a mostani. Azért nem írtam át, mert a README szerint a mostani működés szándékos.
2. **Mit tegyen a „Frissítés” gomb, ha új útvonalat írtál be?** A beírt útvonalat csak az Enter nyitja meg. A „Frissítés” a régi mappát tölti újra, és felülírja, amit beírtál.
3. **Látszódjon-e, hogy halad a számolás?** Nagy mappánál, például a `C:\Windows`-nál, a végéig csak a mappa neve látszik. Ki lehetne írni, hány fájlnál tart.
4. **Számoljon-e egyszer a több néven szereplő fájlokkal (hard link)?** A `C:\Windows` mérete pontosabb lenne, de ehhez minden fájlt külön meg kellene nyitni, ami lassítaná a számolást.
5. **Hálózati meghajtó rendszergazdaként.** A Windows a betűjellel csatolt hálózati meghajtókat (például `Z:`) általában nem mutatja a rendszergazdaként indított programoknak. Az újraindítás után ezért ilyen mappánál hibaüzenet jöhet. Ezt nem próbáltam ki. A program át tudná váltani az útvonalat `\\gép\mappa` alakra.

## 5. Ellenőrzés

| Mit | Eredmény |
|---|---|
| Tesztek valódi Windowson, a GitHubon (Python 3.8, 3.13, 3.15) | Mind a 34 sikeres, egy sem maradt ki. Benne van a 260 karakternél hosszabb útvonal, a csatolási pont, a szimbolikus link, a hálózati útvonal, a ritka és a tömörített fájl, a letiltott mappa és a szóközre végződő mappanév is. |
| Tesztek Linuxon (Python 3.12 és 3.15) | Sikeres, Tk 8.6-tal és Tk 9-cel is. |
| Visszavont javítások | 19 változatban egyenként elrontottam a kódot. A tesztek mindegyiket észrevették. |
| Görgetés a hivatalos windowsos Python 3.15.3-mal, Wine alatt | A régi program az érintőpadra 0 sort lépett, az új 3-at, ugyanannyit, mint az egérgörgőre. |
| Régi és új program ugyanazokon a mappákon, legfeljebb 5,6 GB-on | Minden méret azonos, a számolás ideje is. |

**Amit nem tudtam kipróbálni:** valódi érintőpadot (a Windows üzenetét küldtem el a programnak), valóban alvó lemezt vagy kikapcsolt hálózati gépet (a lassú választ utánoztam), az „Újraindítás rendszergazdaként” gombot, és a csak felhőben lévő OneDrive-fájlokat.
