"""Fahrer-, Team- und Ortsnamen in App-Schreibweise; Unbekanntes wird erzeugt und gemeldet."""

import json
import pathlib
import unicodedata

TABELLEN = ('fahrer', 'teams', 'strecken')
ZUSAETZE = (' Jr.', ' Sr.', ' Jr', ' Sr')


def tabellen_laden(ordner):
    """Liest fahrer.json, teams.json und strecken.json."""
    o = pathlib.Path(ordner)
    return {n: json.loads((o / f'{n}.json').read_text(encoding='utf-8')) for n in TABELLEN}


class Namen:
    """Löst Kennungen der Quelle in App-Namen auf und sammelt Neues als Meldung."""

    def __init__(self, tabellen):
        self.fahrer_tab = tabellen['fahrer']
        self.teams_tab = tabellen['teams']
        self.strecken_tab = tabellen['strecken']
        self.neu = set()
        self.meldungen = []
        self._bekannt = {e['name'] for e in self.fahrer_tab['ids'].values()}

    def _melden(self, text):
        if text not in self.meldungen:
            self.meldungen.append(text)

    def nachname_app(self, nachname):
        """Ein Nachname der Quelle in App-Schreibweise: ohne Zusatz und Akzente, umgeschrieben, amtlich."""
        n = unicodedata.normalize('NFKD', nachname.strip())
        n = ''.join(c for c in n if not unicodedata.combining(c))
        for z in ZUSAETZE:
            if n.endswith(z):
                n = n[: -len(z)].strip()
        n = self.fahrer_tab.get('umschreibung', {}).get(n, n)
        return self.fahrer_tab.get('amtlich', {}).get(n, n)

    def fahrer(self, fid, info):
        """Name und Vorname eines Fahrers; neu ist wahr, wenn er nicht in der Tabelle steht."""
        e = self.fahrer_tab['ids'].get(fid)
        if e:
            return {'name': e['name'], 'vorname': e.get('vorname') or info.get('vorname', ''), 'neu': False}
        name = self.nachname_app(info.get('nachname') or fid)
        self.neu.add(name)
        self._melden(f'Neuer Fahrer: {info.get("vorname", "")} {name} ({fid})'.replace('  ', ' '))
        return {'name': name, 'vorname': info.get('vorname', ''), 'neu': True}

    def team(self, tid, name):
        """Der App-Name eines Teams; unbekannte Teams behalten den Namen der Quelle."""
        t = self.teams_tab['ids'].get(tid)
        if t:
            return t
        self._melden(f'Neues Team: {name} ({tid})')
        return name or tid

    def ort(self, kid, kreis, laender):
        """Stadt und Land einer Strecke; unbekannte Strecken nehmen den Ort der Quelle."""
        s = self.strecken_tab['ids'].get(kid)
        if s:
            return s['stadt'], s['land']
        roh = kreis.get('ort') or kid
        stadt = self.strecken_tab.get('orte', {}).get(roh, roh)
        land_id = kreis.get('land') or ''
        land = self.strecken_tab.get('laender', {}).get(land_id) or laender.get(land_id, {}).get('name') or land_id
        self._melden(f'Neue Strecke: {stadt}, {land} ({kid})')
        return stadt, land

    def bekannt(self, name):
        """Wahr, wenn der Name in der Tabelle steht."""
        return name in self._bekannt

    def team_namen(self):
        """Alle Teamnamen der Tabelle."""
        return set(self.teams_tab['ids'].values())
