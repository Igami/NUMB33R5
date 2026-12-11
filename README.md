# #ℕUMB33R5 Hausbrauerei

Brauplanung als Daten + Skripte: Rezepte (aus maischemalzundmehr.de), Zutatendepot, gebraute Biere,
Ausrüstung, Banderolen und Brauprotokolle. Die Doku wird automatisch als GitHub Page veröffentlicht.

## Loslegen

Im Devcontainer öffnen (VS Code: *Reopen in Container*). Darin ist alles installiert:
Python, `rsvg-convert`, Liberation-Schriften, WeasyPrint, MkDocs.

```bash
python -m brauen --help
```

## Arbeitsablauf

| Schritt | Befehl |
|---|---|
| 1. Rezept als JSON von MMuM herunterladen und nach `rezepte/import/` legen | – |
| 2. Importieren | `python -m brauen import rezepte/import/Rezept.json` |
| 3. An Anlage + Lager anpassen | `python -m brauen anpassen rezept-name [--liter 20] [--ersatz-uebernehmen]` |
| 4. Fehlende Zutaten ansehen | `python -m brauen einkauf` |
| 5. Brautag festlegen, Zutaten abbuchen | `python -m brauen brauen rezept-name --datum 2026-12-06 --ja` |
| 6. Brauprotokoll drucken | `python -m brauen protokoll rezept-name` → `ausgabe/…_Protokoll.pdf` |
| 7. Ist-Werte eintragen | `data/biere/<datum>-<name>.yaml` → `messwerte:` |
| 8. Banderolen drucken | `python -m brauen banderole <bier> [--anzahl 30]` → `ausgabe/…pdf` |
| 9. Seite lokal ansehen | `python -m brauen seite && mkdocs serve -a 0.0.0.0:8000` |

**Inventur:** `python -m brauen inventur hefe` (oder `malz hopfen sonstiges`, ohne Angabe alle) druckt eine
Zählliste nach `ausgabe/JJMMTT_Inventur_….pdf`. Die gezählten Werte dann in `data/lager/*.yaml` eintragen.
MHD-Formate: `2027-03-31`, `2027-03` oder `03/2027` (nur Monat zählt bis Monatsende). `brauen lager` und die Seite
warnen bei abgelaufenem MHD oder wenn es in den nächsten 60 Tagen abläuft. Beim Abbuchen wird das älteste MHD zuerst verbraucht.
Wird dabei eine abgelaufene Hefe verwendet, muss eine frische Reserve im Lager sein: gleiche Sorte, Eintrag in
`ersatz.yaml` (Abschnitt `hefe`) oder gleiche `gruppe` im Hefekatalog. Sonst steht die Reserve auf der Einkaufsliste.

Ohne `--ja` zeigt `brauen brauen` nur eine Vorschau der Abbuchung.

## Daten

```
data/
  anlage.yaml          Anlagenprofil (Ausschlag, SHA, Verdampfung, Verluste) – Grundlage fürs Anpassen
  ausruestung.yaml     Inventar
  brauerei.yaml        Absender, Pfand, Preis/ml, MHD-Wochen – für Banderolen
  lager/*.yaml|tsv     Zutatendepot: malz (kg, ebc, bio), hopfen (g, alpha), hefe.tsv (packungen, netto, mhd …), sonstiges
  biere/*.yaml         ein Bier je Datei: Status, Sud, Rezept, messwerte, banderole-Überschreibungen
  katalog/*.yaml|tsv   Malz-/Hopfen-/Hefesorten (Farbe, Alpha, Gruppe) für Berechnung und Ersatz
  ersatz.yaml          feste Ersatzregeln (haben Vorrang vor dem Katalog)
rezepte/
  import/*.json        Originale von maischemalzundmehr.de
  *.yaml               importierte Rezepte (nicht von Hand ändern)
  angepasst/*.yaml     an Anlage und Lager angepasste Fassung inkl. Änderungsprotokoll
```

Jede Lager- oder Katalogdatei kann YAML oder TSV sein (TSV hat Vorrang): erste Zeile Spaltennamen,
`#`-Zeilen sind Kommentare, Dezimalkomma geht. Beim Abbuchen wird die TSV mit gleicher Spaltenfolge zurückgeschrieben.

### Was „anpassen“ macht

1. **Skalieren:** Schüttung so, dass bei *deiner* SHA und *deinem* Ausschlag die Stammwürze stimmt; Malzanteile bleiben.
   Haupt- und Nachguss aus `anlage.yaml`.
2. **Alpha-Korrektur:** Jede Koch-/Vorderwürzegabe liefert so viele IBU wie im Original (Tinseth),
   gerechnet mit dem Alpha deines Hopfens im Lager. Whirlpool-/Stopfhopfen werden nur nach Volumen skaliert.
3. **Ersatz:** Fehlt etwas, wird Ersatz aus dem Lager vorgeschlagen (erst `ersatz.yaml`, dann gleiche
   Hopfen-Aromagruppe / Malzkategorie mit ähnlicher Farbe / Hefegruppe). Übernommen nur mit `--ersatz-uebernehmen`.
4. **Fehlmengen** stehen im angepassten Rezept und in `brauen einkauf`.

### Banderole

Layout nach `banderole/referenz/neue Banderole.ods` (210 × 27 mm, 11 Streifen je A4).
Werte kommen aus Bier → Messwerte → Rezept; alles lässt sich unter `banderole:` im Bier überschreiben
(`name` mit `/` für einen Zeilenumbruch, `zutaten`, `ibu`, `alkohol`, `stammwuerze`, `inspiriert`).
MHD = Abfülldatum + 42 Wochen, UVP = Preis/ml × Füllmenge (beides in `brauerei.yaml`).

## GitHub Page

Bei jedem Push auf `main` baut `.github/workflows/pages.yml` die Seite. Einmalig in den Repo-Einstellungen
unter *Settings → Pages → Source* „GitHub Actions“ wählen.

## Tests

```bash
pytest
```
