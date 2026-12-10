"""Liest die Renndaten der Quelle: Roh-YAML des Hauptzweigs, JSON-Release als Rückfall.

Beide Wege liefern dieselbe neutrale Saison-Struktur:
jahr, rennen[], teilnehmer[], wm_fahrer[], wm_teams[], fahrer{}, teams{}, kreise{}, laender{}.
"""

import hashlib
import io
import json
import os
import pathlib
import re
import tarfile
import urllib.request
import zipfile

import yaml

ROH_URL = 'https://codeload.github.com/f1db/f1db/tar.gz/refs/heads/main'
RELEASES_URL = 'https://api.github.com/repos/f1db/f1db/releases?per_page=10'
RELEASE_ASSET = 'f1db-json-single.tgz'
RELEASE_ASSET_ZIP = 'f1db-json-single.zip'
PRUEFSUMMEN = 'checksums_sha256.txt'
KENNUNG = 'datenspiegel/1'
ZEITLIMIT = 60
GRENZE = 200 * 1024 * 1024
STAMMORDNER = ('drivers', 'constructors', 'circuits', 'countries')

RENNDATEIEN = ('race.yml', 'race-results.yml', 'qualifying-results.yml', 'starting-grid-positions.yml')

SESSIONS = (
    ('training1', 'freePractice1'),
    ('training2', 'freePractice2'),
    ('training3', 'freePractice3'),
    ('sprint_quali', 'sprintQualifying'),
    ('sprint', 'sprintRace'),
    ('quali', 'qualifying'),
)

FELDER = {
    'race.yml': ['round', 'date', 'time', 'circuitId', 'freePractice1Date', 'freePractice1Time',
                 'qualifyingDate', 'qualifyingTime'],
    'race-results.yml': ['position', 'driverNumber', 'driverId', 'constructorId', 'time', 'gap',
                         'reasonRetired'],
    'qualifying-results.yml': ['position', 'driverNumber', 'driverId', 'constructorId', 'q1', 'q2', 'q3'],
    'starting-grid-positions.yml': ['position', 'driverNumber', 'driverId', 'constructorId', 'time'],
    'entrants.yml': ['constructorId', 'drivers', 'driverId', 'rounds', 'testDriver'],
    'driver-standings.yml': ['position', 'driverId', 'points'],
    'constructor-standings.yml': ['position', 'constructorId', 'points'],
    'drivers/<id>.yml': ['firstName', 'lastName', 'permanentNumber'],
    'circuits/<id>.yml': ['placeName', 'countryId'],
    'countries/<id>.yml': ['alpha2Code', 'name'],
    'constructors/<id>.yml': ['name'],
}

_RUNDEN = re.compile(r'^\+(\d+) laps?$')


def _leer(v):
    return None if v is None or v == '' else v


def _zahl(v):
    v = _leer(v)
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return None


def _wahr(v):
    return v is True or str(v).lower() == 'true'


def yaml_lesen(text):
    """Liest YAML ausschließlich als Zeichenketten."""
    return yaml.load(text, Loader=yaml.BaseLoader)


def runden_lesen(text):
    """Wandelt '1-10,12' in [1..10, 12]; leer bleibt leer."""
    if isinstance(text, list):
        return [int(x) for x in text]
    runden = []
    for teil in str(text or '').split(','):
        teil = teil.strip()
        if not teil:
            continue
        if '-' in teil:
            a, b = teil.split('-', 1)
            runden.extend(range(int(a), int(b) + 1))
        else:
            runden.append(int(teil))
    return runden


def _eintrag(e, platz_feld):
    gap = _leer(e.get('gap'))
    zurueck = _zahl(e.get('gapLaps'))
    m = _RUNDEN.match(gap or '')
    if m:
        zurueck, gap = int(m.group(1)), None
    elif zurueck is not None:
        gap = None
    return {
        'platz': str(_leer(e.get(platz_feld)) or ''),
        'fahrer': e['driverId'],
        'team': e['constructorId'],
        'nr': _zahl(e.get('driverNumber')),
        'zeit': _leer(e.get('time')),
        'abstand': gap,
        'runden_zurueck': zurueck,
        'ausfall': _leer(e.get('reasonRetired')),
    }


def _quali_eintrag(e, platz_feld):
    x = _eintrag(e, platz_feld)
    x['zeit'] = _leer(e.get('q3')) or _leer(e.get('q2')) or _leer(e.get('q1')) or _leer(e.get('time'))
    x['abstand'] = None
    x['runden_zurueck'] = None
    x['ausfall'] = None
    return x


def _grid_eintrag(e, platz_feld):
    x = _eintrag(e, platz_feld)
    x['abstand'] = None
    x['runden_zurueck'] = None
    x['ausfall'] = None
    return x


def _liste(eintraege, bauer, platz_feld):
    if not eintraege:
        return None
    return [bauer(e, platz_feld) for e in eintraege]


def _rennen(r, ergebnis, quali, grid, platz_feld):
    termine = {}
    for typ, feld in SESSIONS:
        datum = _leer(r.get(f'{feld}Date'))
        if datum:
            termine[typ] = {'datum': str(datum), 'zeit': _leer(r.get(f'{feld}Time'))}
    return {
        'runde': int(r['round']),
        'datum': str(r['date']),
        'zeit': _leer(r.get('time')),
        'kreis': r['circuitId'],
        'termine': termine,
        'ergebnis': _liste(ergebnis, _eintrag, platz_feld),
        'quali': _liste(quali, _quali_eintrag, platz_feld),
        'grid': _liste(grid, _grid_eintrag, platz_feld),
    }


def _stand(eintraege, schluessel, platz_feld):
    return [
        {'platz': _zahl(e.get(platz_feld)), schluessel[1]: e[schluessel[0]], 'punkte': _zahl(e.get('points')) or 0}
        for e in eintraege or []
    ]


def _stammdaten(saison, fahrer, teams, kreise, laender):
    saison['fahrer'] = {
        i: {'vorname': d.get('firstName') or '', 'nachname': d.get('lastName') or '',
            'nummer': _zahl(d.get('permanentNumber'))}
        for i, d in fahrer.items()
    }
    saison['teams'] = {i: (c.get('name') or i) for i, c in teams.items()}
    saison['kreise'] = {i: {'ort': c.get('placeName') or '', 'land': c.get('countryId') or ''} for i, c in kreise.items()}
    saison['laender'] = {i: {'alpha2': l.get('alpha2Code') or '', 'name': l.get('name') or ''} for i, l in laender.items()}
    return saison


def _ids(saison):
    fahrer, teams = set(), set()
    for t in saison['teilnehmer']:
        fahrer.add(t['fahrer'])
        teams.add(t['team'])
    for r in saison['rennen']:
        for liste in (r['ergebnis'], r['quali'], r['grid']):
            for e in liste or []:
                fahrer.add(e['fahrer'])
                teams.add(e['team'])
    fahrer |= {e['fahrer'] for e in saison['wm_fahrer']}
    teams |= {e['team'] for e in saison['wm_teams']}
    return fahrer, teams, {r['kreis'] for r in saison['rennen']}


def aus_roh(dateien, jahr):
    """Eine Saison aus der Roh-YAML; dateien bildet Pfade unter src/data auf Text ab."""
    basis = f'seasons/{jahr}/'
    if not any(p.startswith(basis) for p in dateien):
        raise KeyError(f'Saison {jahr} fehlt')

    def lies(pfad):
        text = dateien.get(pfad)
        return yaml_lesen(text) if text else None

    ordner = sorted({p.split('/')[3] for p in dateien if p.startswith(basis + 'races/')})
    rennen = []
    for o in ordner:
        r = lies(f'{basis}races/{o}/race.yml')
        if not isinstance(r, dict) or not r.get('round'):
            raise ValueError(f'race.yml fehlt oder ist unlesbar: {jahr}/{o}')
        rennen.append(_rennen(
            r,
            lies(f'{basis}races/{o}/race-results.yml'),
            lies(f'{basis}races/{o}/qualifying-results.yml'),
            lies(f'{basis}races/{o}/starting-grid-positions.yml'),
            'position',
        ))
    teilnehmer = []
    for e in lies(basis + 'entrants.yml') or []:
        bloecke = e.get('constructors') or [e]
        for b in bloecke:
            for d in b.get('drivers') or []:
                teilnehmer.append({'fahrer': d['driverId'], 'team': b['constructorId'],
                                   'runden': runden_lesen(d.get('rounds')), 'test': _wahr(d.get('testDriver'))})
    saison = {
        'jahr': jahr,
        'rennen': sorted(rennen, key=lambda r: r['runde']),
        'teilnehmer': teilnehmer,
        'wm_fahrer': _stand(lies(basis + 'driver-standings.yml'), ('driverId', 'fahrer'), 'position'),
        'wm_teams': _stand(lies(basis + 'constructor-standings.yml'), ('constructorId', 'team'), 'position'),
    }
    f, t, k = _ids(saison)
    stamm = {art: {} for art in STAMMORDNER}
    for art, ids in (('drivers', f), ('constructors', t), ('circuits', k)):
        for i in ids:
            stamm[art][i] = lies(f'{art}/{i}.yml') or {}
    for c in stamm['circuits'].values():
        land = c.get('countryId')
        if land:
            stamm['countries'][land] = lies(f'countries/{land}.yml') or {}
    return _stammdaten(saison, stamm['drivers'], stamm['constructors'], stamm['circuits'], stamm['countries'])


def aus_release(daten, jahr):
    """Eine Saison aus dem JSON-Release."""
    rennen = [
        _rennen(r, r.get('raceResults'), r.get('qualifyingResults'), r.get('startingGridPositions'), 'positionText')
        for r in daten['races'] if r['year'] == jahr
    ]
    s = next((x for x in daten['seasons'] if x['year'] == jahr), None)
    if s is None:
        raise KeyError(f'Saison {jahr} fehlt')
    teilnehmer = [
        {'fahrer': d['driverId'], 'team': c['constructorId'], 'runden': runden_lesen(d.get('rounds')),
         'test': _wahr(d.get('testDriver'))}
        for e in s.get('entrants') or [] for c in e.get('constructors') or [] for d in c.get('drivers') or []
    ]
    saison = {
        'jahr': jahr,
        'rennen': sorted(rennen, key=lambda r: r['runde']),
        'teilnehmer': teilnehmer,
        'wm_fahrer': _stand(s.get('driverStandings'), ('driverId', 'fahrer'), 'positionNumber'),
        'wm_teams': _stand(s.get('constructorStandings'), ('constructorId', 'team'), 'positionNumber'),
    }
    f, t, k = _ids(saison)
    kreise = {c['id']: c for c in daten['circuits'] if c['id'] in k}
    laender = {l['id']: l for l in daten['countries'] if l['id'] in {c.get('countryId') for c in kreise.values()}}
    return _stammdaten(
        saison,
        {d['id']: d for d in daten['drivers'] if d['id'] in f},
        {c['id']: c for c in daten['constructors'] if c['id'] in t},
        kreise,
        laender,
    )


def jahre_roh(dateien):
    """Die Saisons, die in der Roh-YAML stehen."""
    return sorted({int(p.split('/')[1]) for p in dateien if p.startswith('seasons/') and p.split('/')[1].isdigit()})


def jahre_release(daten):
    """Die Saisons, die im Release stehen."""
    return sorted(s['year'] for s in daten['seasons'])


def _rennordner(rel):
    return len(rel) == 4 and rel[0] == 'seasons' and rel[2] == 'races' and rel[3] != ''


def ordner_lesen(pfad, jahre=None):
    """Die YAML-Dateien eines src/data-Ordners als Pfad-Text-Tabelle; mit jahre nur diese Saisons.

    Jeder Rennordner steht zusätzlich als '<pfad>/' mit leerem Text darin.
    """
    wurzel = pathlib.Path(pfad)
    if jahre is None:
        teile = [wurzel]
    else:
        teile = [wurzel / o for o in STAMMORDNER] + [wurzel / 'seasons' / str(j) for j in jahre]
    dateien = {p.relative_to(wurzel).as_posix(): p.read_text(encoding='utf-8')
               for t in teile if t.is_dir() for p in t.rglob('*.yml')}
    for o in wurzel.glob('seasons/*/races/*'):
        rel = o.relative_to(wurzel).as_posix().split('/')
        if o.is_dir() and _rennordner(rel) and (jahre is None or rel[1] in {str(j) for j in jahre}):
            dateien['/'.join(rel) + '/'] = ''
    return dateien


def roh_aus_archiv(daten, jahre):
    """Die benötigten YAML-Dateien und Rennordner aus dem tar.gz des Hauptzweigs; dazu die Commit-Kennung."""
    dateien, stand = {}, ''
    jahre = {str(j) for j in jahre}
    with tarfile.open(fileobj=io.BytesIO(daten), mode='r:gz') as t:
        for m in t:
            teile = m.name.rstrip('/').split('/')
            if m.isdir() and teile[1:3] == ['src', 'data'] and _rennordner(teile[3:]) and teile[4] in jahre:
                dateien['/'.join(teile[3:]) + '/'] = ''
                continue
            if not m.isfile() or len(teile) < 5 or teile[1:3] != ['src', 'data'] or not m.name.endswith('.yml'):
                continue
            rel = teile[3:]
            if rel[0] in STAMMORDNER or (rel[0] == 'seasons' and rel[1] in jahre):
                if m.size > GRENZE:
                    raise ValueError(f'Datei zu groß: {m.name}')
                dateien['/'.join(rel)] = t.extractfile(m).read().decode('utf-8')
                stand = teile[0].rsplit('-', 1)[-1]
        stand = t.pax_headers.get('comment', '')[:12] or stand
    return dateien, stand


def release_aus_archiv(daten, name):
    """Liest f1db.json aus dem Release-Archiv (.tgz oder .zip)."""
    if name.endswith('.zip'):
        with zipfile.ZipFile(io.BytesIO(daten)) as z:
            ziel = next(n for n in z.namelist() if n.rsplit('/', 1)[-1] == 'f1db.json')
            return json.loads(z.read(ziel).decode('utf-8'))
    with tarfile.open(fileobj=io.BytesIO(daten), mode='r:gz') as t:
        for m in t:
            if m.isfile() and m.name.rsplit('/', 1)[-1] == 'f1db.json':
                return json.loads(t.extractfile(m).read().decode('utf-8'))
    raise ValueError('f1db.json fehlt im Archiv')


def pruefsumme_passt(daten, name, summen):
    """Vergleicht die SHA-256 der Daten mit der Zeile für name aus checksums_sha256.txt."""
    ist = hashlib.sha256(daten).hexdigest()
    for zeile in summen.splitlines():
        teile = zeile.split()
        if len(teile) == 2 and teile[1].lstrip('*') == name:
            return teile[0].lower() == ist
    return False


def _holen(url, kopf=None):
    anfrage = urllib.request.Request(url, headers={'User-Agent': KENNUNG, **(kopf or {})})
    with urllib.request.urlopen(anfrage, timeout=ZEITLIMIT) as antwort:
        daten = antwort.read(GRENZE + 1)
    if len(daten) > GRENZE:
        raise ValueError(f'Antwort zu groß: {url}')
    return daten


def roh_holen(jahre):
    """Lädt den Hauptzweig als tar.gz und liest die YAML der Saisons."""
    return roh_aus_archiv(_holen(ROH_URL), jahre)


def release_holen():
    """Lädt das neueste Release (auch Vorabversion) samt Prüfsumme; gibt Daten und Kennung zurück."""
    kopf = {'Accept': 'application/vnd.github+json'}
    if os.environ.get('GITHUB_TOKEN'):
        kopf['Authorization'] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    liste = json.loads(_holen(RELEASES_URL, kopf).decode('utf-8'))
    for rel in sorted(liste, key=lambda r: r.get('published_at') or '', reverse=True):
        assets = {a['name']: a['browser_download_url'] for a in rel.get('assets', [])}
        name = next((n for n in (RELEASE_ASSET, RELEASE_ASSET_ZIP) if n in assets), None)
        if name is None or PRUEFSUMMEN not in assets:
            continue
        daten = _holen(assets[name])
        if not pruefsumme_passt(daten, name, _holen(assets[PRUEFSUMMEN]).decode('utf-8')):
            raise ValueError(f'Prüfsumme falsch: {rel["tag_name"]}/{name}')
        return release_aus_archiv(daten, name), rel['tag_name']
    raise ValueError('kein passendes Release gefunden')
