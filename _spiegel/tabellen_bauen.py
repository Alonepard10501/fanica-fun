"""Baut die Abgleichtabellen fahrer.json, teams.json und strecken.json einmal aus den App-Daten.

Abgleich mit der Quelle über Jahr, Runde und Platz; aus den App-Daten werden nur Fahrer-,
Team- und Ortsnamen übernommen. Dazu entsteht die Testreferenz app_referenz_2026.json.

Aufruf: python _spiegel/tabellen_bauen.py --app <App-Repo> --roh <src/data-Ordner der Quelle>
"""

import argparse
import json
import pathlib
import re
import sys
import unicodedata
from collections import Counter, defaultdict

import f1db

SPIEGEL = pathlib.Path(__file__).resolve().parent
JAHRE = (2022, 2023, 2024, 2025, 2026)
SAISON = 2026


def dart_map(text, name):
    """Die Einträge einer konstanten Dart-Map '<name> = { 'a': 'b', ... };'."""
    m = re.search(re.escape(name) + r'\s*=\s*\{(.*?)\};', text, re.S)
    if not m:
        raise ValueError(f'Map {name} fehlt')
    return dict(re.findall(r"'([^']*)'\s*:\s*'([^']*)'", m.group(1)))


def falten(text):
    """Vergleichsform eines Namens: ohne Akzente, Zusätze und Satzzeichen, klein."""
    t = unicodedata.normalize('NFKD', text)
    t = ''.join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r'\b(jr|sr)\b\.?', '', t)
    return re.sub(r'[^a-z]', '', t)


def _json(pfad):
    return json.loads(pathlib.Path(pfad).read_text(encoding='utf-8'))


def app_laden(app):
    """Liest aus dem App-Repo nur die Teile, die Fahrer, Teams, Orte und Schreibweisen tragen."""
    a = pathlib.Path(app)
    automatik = (a / 'lib' / 'automatik.dart').read_text(encoding='utf-8')
    rd = _json(a / 'assets' / 'rundendaten.json')
    archiv = _json(a / 'assets' / 'archiv_rennen.json')
    return {
        'grund': _json(a / 'assets' / 'grunddaten.json'),
        'ergebnisse': rd['ergebnisse'],
        'archiv': {int(j): [{'nr': r['nr'], 'ort': r['ort'], 'e': r['e']} for r in v['rennen']]
                   for j, v in archiv.items()},
        'umschreibung': dart_map(automatik, 'nameMap'),
        'orte': dart_map(automatik, 'ortMap'),
        'amtlich': dart_map((a / 'lib' / 'fahrer_namen.dart').read_text(encoding='utf-8'), '_alt'),
        'laender_de': dart_map((a / 'lib' / 'texte' / 'tippen' / 'laender' / 'de.dart').read_text(encoding='utf-8'),
                               'laenderDe'),
    }


class _Stimmen:
    def __init__(self):
        self.s = defaultdict(Counter)
        self.konflikte = []

    def dazu(self, schluessel, wert, gewicht=1):
        self.s[schluessel][wert] += gewicht

    def wahl(self):
        return {k: c.most_common(1)[0][0] for k, c in sorted(self.s.items())}


def bauen(app, saisons, countries):
    """Tabellen, Testreferenz und Konfliktliste aus App-Daten und Quell-Saisons."""
    def app_name(n):
        n = app['umschreibung'].get(n, n)
        return app['amtlich'].get(n, n)

    fahrer, vornamen, teams, staedte = _Stimmen(), {}, _Stimmen(), _Stimmen()
    konflikte = []

    def ergebnis_abgleichen(jahr, runde, namen, wo):
        r = next((x for x in saisons[jahr]['rennen'] if x['runde'] == runde), None)
        if r is None or not r['ergebnis']:
            konflikte.append(f'{jahr}/{runde} {wo}: kein Ergebnis in der Quelle')
            return
        for i, name in enumerate(namen):
            fid = r['ergebnis'][i]['fahrer']
            nach = saisons[jahr]['fahrer'][fid]['nachname']
            if falten(app_name(name)) == falten(nach):
                fahrer.dazu(fid, app_name(name))
            else:
                konflikte.append(f'{jahr}/{runde} {wo} Platz {i + 1}: App {name}, Quelle {nach}')

    for jahr, rennen in sorted(app['archiv'].items()):
        if jahr in saisons:
            for r in rennen:
                ergebnis_abgleichen(jahr, r['nr'], r['e'], r['ort'])
                kreis = next((x['kreis'] for x in saisons[jahr]['rennen'] if x['runde'] == r['nr']), None)
                if kreis:
                    staedte.dazu(kreis, r['ort'])

    g = app['grund']
    s26 = saisons[SAISON]
    runde_von = {r['stadt']: r['runde'] for r in g['rennen']}
    for stadt, namen in app['ergebnisse'].items():
        ergebnis_abgleichen(SAISON, runde_von[stadt], namen, stadt)

    stamm = [t for t in s26['teilnehmer'] if not t['test']]
    for f in g['fahrer']:
        treffer = [t for t in stamm if falten(s26['fahrer'][t['fahrer']]['nachname']) == falten(f['name'])]
        if len({t['fahrer'] for t in treffer}) != 1:
            konflikte.append(f'Fahrer {f["name"]}: {len(treffer)} Treffer in der Quelle')
            continue
        fid = treffer[0]['fahrer']
        fahrer.dazu(fid, app_name(f['name']), 1000)
        vornamen[fid] = f['vorname']
        stammteam = max(treffer, key=lambda t: len(t['runden']))
        teams.dazu(stammteam['team'], f['team'])

    orte = {}
    kreis_von = {r['runde']: r['kreis'] for r in s26['rennen']}
    for r in g['rennen']:
        k = kreis_von.get(r['runde'])
        if k is None:
            konflikte.append(f'{SAISON}/{r["runde"]} {r["stadt"]}: Runde fehlt in der Quelle')
            continue
        orte[k] = {'stadt': r['stadt'], 'land': r['land']}

    laender = {c['id']: app['laender_de'][c['alpha2']] for c in countries if c['alpha2'] in app['laender_de']}
    for k, stadt in staedte.wahl().items():
        if k in orte:
            if orte[k]['stadt'] != stadt:
                konflikte.append(f'Strecke {k}: Archiv {stadt}, Kalender {orte[k]["stadt"]}')
            continue
        land_id = next(s['kreise'][k]['land'] for s in saisons.values() if k in s['kreise'])
        orte[k] = {'stadt': stadt, 'land': laender.get(land_id, '')}

    for name, st in (('fahrer', fahrer), ('teams', teams), ('staedte', staedte)):
        for k, c in st.s.items():
            if len(c) > 1:
                konflikte.append(f'{name} {k}: mehrere Werte {dict(c)}')

    ids = {}
    for fid, name in fahrer.wahl().items():
        ids[fid] = {'name': name, **({'vorname': vornamen[fid]} if fid in vornamen else {})}
    tabellen = {
        'fahrer': {'umschreibung': app['umschreibung'], 'amtlich': app['amtlich'], 'ids': ids},
        'teams': {'ids': teams.wahl()},
        'strecken': {'orte': app['orte'], 'laender': dict(sorted(laender.items())), 'ids': dict(sorted(orte.items()))},
    }
    referenz = {
        'kalender': [
            {k: r[k] for k in ('runde', 'stadt', 'land', 'datum', 'start', 'qualiDatum', 'qualiZeit', 'sessions')}
            for r in g['rennen']
        ],
        'ergebnisse': {str(runde_von[s]): e for s, e in app['ergebnisse'].items()},
        'fahrer': [{k: f[k] for k in ('name', 'vorname', 'team')} for f in g['fahrer']],
    }
    return tabellen, referenz, konflikte


def _schreiben(pfad, daten):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(json.dumps(daten, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')


def main(argv=None):
    """Kommandozeile: liest App-Repo und Quell-Ordner, schreibt Tabellen und Testreferenz."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--app', required=True)
    p.add_argument('--roh', required=True)
    p.add_argument('--ziel', default=str(SPIEGEL / 'tabellen'))
    p.add_argument('--referenz', default=str(SPIEGEL / 'tests' / 'fixtures' / 'app_referenz_2026.json'))
    args = p.parse_args(argv)
    app = app_laden(args.app)
    dateien = f1db.ordner_lesen(args.roh, JAHRE)
    saisons = {j: f1db.aus_roh(dateien, j) for j in JAHRE}
    countries = []
    for pfad, text in sorted(dateien.items()):
        if pfad.startswith('countries/'):
            c = f1db.yaml_lesen(text)
            countries.append({'id': c['id'], 'alpha2': c.get('alpha2Code') or ''})
    tabellen, referenz, konflikte = bauen(app, saisons, countries)
    for name, daten in tabellen.items():
        _schreiben(pathlib.Path(args.ziel) / f'{name}.json', daten)
    _schreiben(pathlib.Path(args.referenz), referenz)
    for k in konflikte:
        print(f'Abweichung: {k}')
    print(f'{len(tabellen["fahrer"]["ids"])} Fahrer, {len(tabellen["teams"]["ids"])} Teams, '
          f'{len(tabellen["strecken"]["ids"])} Strecken, {len(konflikte)} Abweichungen')
    return 0


if __name__ == '__main__':
    sys.exit(main())
