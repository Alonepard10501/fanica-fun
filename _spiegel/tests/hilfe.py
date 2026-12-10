"""Gemeinsame Pfade und Helfer der Spiegel-Tests."""

import datetime
import importlib
import json
import os
import pathlib
import re
import sys

TESTS = pathlib.Path(__file__).resolve().parent
SPIEGEL = TESTS.parent
REPO = SPIEGEL.parent
FIXTURES = TESTS / 'fixtures'
TABELLEN = SPIEGEL / 'tabellen'
AUSGABE = REPO / 'spiegel' / 'v1'
JETZT = '2026-12-10T12:00:00Z'

sys.path.insert(0, str(SPIEGEL))

abgleich = importlib.import_module('abgleich')
f1db = importlib.import_module('f1db')
namen_modul = importlib.import_module('namen')

MAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')

_roh = None


def json_laden(pfad):
    """Liest eine JSON-Datei."""
    return json.loads(pathlib.Path(pfad).read_text(encoding='utf-8'))


def roh_dateien():
    """Die Roh-YAML der Formatprobe als Pfad-Text-Tabelle."""
    global _roh
    if _roh is None:
        _roh = f1db.ordner_lesen(FIXTURES / 'roh')
    return _roh


def saison_roh(jahr):
    """Eine Saison aus der Roh-YAML der Formatprobe."""
    return f1db.aus_roh(roh_dateien(), jahr)


def saison_release(jahr):
    """Eine Saison aus dem Release-Auszug der Formatprobe."""
    return f1db.aus_release(json_laden(FIXTURES / 'release_auszug.json'), jahr)


def namen():
    """Frische Namensauflösung aus den festen Tabellen."""
    return namen_modul.Namen(namen_modul.tabellen_laden(TABELLEN))


def gebaut(jahr, alt=None, jetzt=JETZT, quelle=None):
    """Die Spiegeldatei einer Saison im Format v1."""
    s = quelle if quelle is not None else saison_roh(jahr)
    return abgleich.saison_bauen(s, namen(), jetzt, alt)


def referenz():
    """Kalender und Top 10 der App für 2026."""
    return json_laden(FIXTURES / 'app_referenz_2026.json')


def app_ordner():
    """Das App-Repo, falls lokal vorhanden."""
    p = pathlib.Path(os.environ.get('FANICA_APP', REPO.parent.parent / 'Flutter-Neubau-Entwurf'))
    return p if (p / 'assets' / 'rundendaten.json').exists() else None


def spielernamen(app):
    """Alle Spielernamen aus den App-Daten; der Mitspieler Quali zählt nicht."""
    r = json_laden(app / 'assets' / 'rundendaten.json')
    namen_ = set(r.get('teilnehmer', [])) | set(r.get('tipps', {}).keys()) | set(r.get('farben', {}).keys())
    for saison in json_laden(app / 'assets' / 'archiv_rennen.json').values():
        for rennen in saison.get('rennen', []):
            namen_ |= set(rennen.get('p', {}).keys()) | set(rennen.get('t', {}).keys())
    return {n for n in namen_ if isinstance(n, str) and n and n != 'Quali'}


def texte(obj):
    """Alle Zeichenketten-Werte einer JSON-Struktur."""
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from texte(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from texte(v)


def _letzter_sonntag(jahr, monat):
    t = datetime.date(jahr, monat, 31)
    return t - datetime.timedelta(days=(t.weekday() + 1) % 7)


def deutsche_zeit(utc):
    """Ein UTC-Zeitpunkt 'JJJJ-MM-TTTHH:MM:SSZ' in deutscher Ortszeit."""
    u = datetime.datetime.strptime(utc, '%Y-%m-%dT%H:%M:%SZ')
    beginn = datetime.datetime.combine(_letzter_sonntag(u.year, 3), datetime.time(1))
    ende = datetime.datetime.combine(_letzter_sonntag(u.year, 10), datetime.time(1))
    return u + datetime.timedelta(hours=2 if beginn <= u < ende else 1)


def plaetze_namen(block):
    """Die Fahrernamen eines Ergebnisblocks."""
    return [p['name'] for p in block['plaetze']]
