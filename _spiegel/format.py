"""Dateiformat v1 des Spiegels: Lizenzblock, Schemaprüfung und Schreiben nur bei Änderung."""

import json
import os
import pathlib
import re

FORMAT = 1

LIZENZ = {
    'urheber': 'F1DB (Marcel Overdijk)',
    'lizenz': 'CC BY 4.0 (Creative Commons Namensnennung 4.0 International)',
    'lizenz_link': 'https://creativecommons.org/licenses/by/4.0/',
    'daten_link': 'https://github.com/f1db/f1db',
    'veraendert': 'Verändert: Auszug aus den Originaldaten, Namen, Orte und Zeiten in eigener Schreibweise '
                  'und in ein eigenes Dateiformat umgewandelt.',
    'gewaehrleistung': 'Ohne Gewähr: Die Daten werden so bereitgestellt, wie sie sind, ohne Gewährleistung '
                       'und ohne Haftung (Abschnitt 5 der Lizenz).',
    'keine_billigung': 'Der Urheber der Daten steht in keiner Verbindung zu dieser Datei und billigt sie nicht.',
}

STAENDE = ('vorlaeufig', 'endgueltig')
QUELLEN = ('datensatz', 'nachtrag')
BLOECKE = ('ergebnis', 'quali', 'grid')
SESSION_TYPEN = ('training1', 'training2', 'training3', 'sprint_quali', 'sprint')

_UTC = re.compile(r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
_DATUM = re.compile(r'^\d{4}-\d\d-\d\d$')


def utc(datum, zeit):
    """Datum und Uhrzeit (UTC) als 'JJJJ-MM-TTTHH:MM:00Z'; ohne Uhrzeit None."""
    if not datum or not zeit:
        return None
    return f'{datum}T{zeit[:5]}:00Z'


def _ist_utc(v):
    return isinstance(v, str) and bool(_UTC.match(v))


def _ist_datum(v):
    return isinstance(v, str) and bool(_DATUM.match(v))


def _text(v):
    return isinstance(v, str) and bool(v.strip())


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _kalender_fehler(kalender):
    f = []
    runden = []
    for i, k in enumerate(kalender):
        w = f'kalender[{i}]'
        if not isinstance(k.get('runde'), int) or k['runde'] < 1:
            f.append(f'{w}: runde')
        runden.append(k.get('runde'))
        if not _ist_datum(k.get('datum')):
            f.append(f'{w}: datum')
        for feld in ('rennen', 'quali'):
            if k.get(feld) is not None and not _ist_utc(k[feld]):
                f.append(f'{w}: {feld}')
        if k.get('quali_datum') is not None and not _ist_datum(k['quali_datum']):
            f.append(f'{w}: quali_datum')
        for feld in ('stadt', 'land'):
            if not _text(k.get(feld)):
                f.append(f'{w}: {feld} leer')
        for s in k.get('sessions', []):
            if s.get('typ') not in SESSION_TYPEN or not _ist_datum(s.get('datum')):
                f.append(f'{w}: session {s}')
            elif s.get('zeit') is not None and not _ist_utc(s['zeit']):
                f.append(f'{w}: session zeit {s}')
    if len(set(runden)) != len(runden):
        f.append('kalender: runden nicht eindeutig')
    tage = [k['datum'] for k in kalender if _ist_datum(k.get('datum'))]
    if tage != sorted(tage):
        f.append('kalender: nicht nach Datum geordnet')
    return f


def _block_fehler(w, b):
    f = []
    if b.get('stand') not in STAENDE:
        f.append(f'{w}: stand')
    if b.get('quelle') not in QUELLEN:
        f.append(f'{w}: quelle')
    if not _ist_utc(b.get('wann')):
        f.append(f'{w}: wann')
    plaetze = b.get('plaetze')
    if not isinstance(plaetze, list) or not plaetze:
        return f + [f'{w}: plaetze']
    for p in plaetze:
        if (set(p) - {'neu'} != {'name', 'team', 'zeit'} or p.get('neu', True) is not True
                or not _text(p['name']) or not isinstance(p['zeit'], str)):
            f.append(f'{w}: platz {p}')
    return f


def schema_fehler(d):
    """Alle Abweichungen einer Saisondatei vom Format v1; leer heißt gültig."""
    f = []
    if d.get('format') != FORMAT:
        f.append('format')
    if not isinstance(d.get('saison'), int):
        f.append('saison')
    if not _ist_utc(d.get('erzeugt')):
        f.append('erzeugt')
    lizenz = d.get('lizenz') or {}
    for k in LIZENZ:
        if not _text(lizenz.get(k)):
            f.append(f'lizenz.{k}')
    f += _kalender_fehler(d.get('kalender') or [])
    for i, x in enumerate(d.get('fahrer') or []):
        if not _text(x.get('name')) or not _text(x.get('team')) or not isinstance(x.get('vorname'), str):
            f.append(f'fahrer[{i}]')
        if x.get('nr') is not None and not isinstance(x['nr'], int):
            f.append(f'fahrer[{i}].nr')
        if 'neu' in x and x['neu'] is not True:
            f.append(f'fahrer[{i}].neu')
    for r, liste in (d.get('starter') or {}).items():
        if not r.isdigit() or not all(_text(s.get('name')) and isinstance(s.get('team'), str) for s in liste):
            f.append(f'starter[{r}]')
    for r, bloecke in (d.get('rennen') or {}).items():
        if not r.isdigit() or set(bloecke) != set(BLOECKE):
            f.append(f'rennen[{r}]')
            continue
        for name, b in bloecke.items():
            if b is not None:
                f += _block_fehler(f'rennen[{r}].{name}', b)
    wm = d.get('wm') or {}
    if set(wm) != {'fahrer', 'teams'}:
        f.append('wm')
    for e in wm.get('fahrer', []):
        if not _text(e.get('name')) or not _zahl(e.get('punkte')):
            f.append(f'wm.fahrer {e}')
    for e in wm.get('teams', []):
        if not _text(e.get('team')) or not _zahl(e.get('punkte')):
            f.append(f'wm.teams {e}')
    return f


def wann_uebernehmen(rennen, alt):
    """Übernimmt den Zeitstempel eines Blocks aus dem alten Stand, wenn sich der Block nicht geändert hat."""
    alte = (alt or {}).get('rennen') or {}
    for runde, bloecke in rennen.items():
        for name, b in bloecke.items():
            a = (alte.get(runde) or {}).get(name)
            if b and a and all(a.get(k) == b.get(k) for k in ('stand', 'quelle', 'plaetze')):
                b['wann'] = a['wann']
    return rennen


def lesen(pfad):
    """Liest eine Spiegeldatei; fehlt oder ist kaputt, dann None."""
    try:
        return json.loads(pathlib.Path(pfad).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _ohne_erzeugt(d):
    return {k: v for k, v in (d or {}).items() if k != 'erzeugt'}


def schreiben(pfad, daten):
    """Schreibt atomar, aber nur wenn sich der Inhalt außer 'erzeugt' geändert hat; wahr bei Schreiben."""
    pfad = pathlib.Path(pfad)
    alt = lesen(pfad)
    if alt is not None and _ohne_erzeugt(alt) == _ohne_erzeugt(daten):
        return False
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_suffix(pfad.suffix + '.tmp')
    tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    os.replace(tmp, pfad)
    return True
