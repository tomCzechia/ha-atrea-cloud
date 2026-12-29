# Atrea Cloud (RD5) pro Home Assistant

Neoficiální rozšíření, které čte stav a přepíná výkon větrací jednotky Atrea s regulací RD5
(včetně bytového SMART boxu) přes portál `control.atrea.eu`.

- Přepíná jen výkon větrání (nízké, standardní, intenzivní nebo procenta).
  Vytápění, servisní parametry ani týdenní program nemění.
- Ukazuje CO2 z čidla zapojeného do jednotky, změřený přívod a odtah a závady.
  Rozsah čidla (běžně 2000 ppm při 10 V) jde změnit v nastavení integrace.
- Přihlašuje se stejným účtem jako portál Atrea. Heslo zůstává v Home Assistantu.
- Není to produkt firmy ATREA. Změna portálu může rozšíření rozbít.

## Instalace

HACS → ⋮ → Vlastní repozitáře → vložit adresu tohoto repozitáře, typ *Integrace*.
Po stažení restartovat Home Assistant a přidat integraci **Atrea Cloud**.

Popis protokolu vychází z dokumentace projektu
[luk4s/atrea_control](https://github.com/luk4s/atrea_control).
