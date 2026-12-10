"""Baut aus den Saisondaten der Quelle die Spiegeldateien spiegel/v1/<jahr>.json und stand.json."""

import argparse
import datetime
import pathlib
import sys

import f1db
import format as fmt
import namen as namen_modul
import plausibel

SPIEGEL = pathlib.Path(__file__).resolve().parent
ZIEL = SPIEGEL.parent / 'spiegel' / 'v1'
TABELLEN = SPIEGEL / 'tabellen'
ERSTES_JAHR = 2026


def _info(s, fid):
    return s['fahrer'].get(fid) or {'vorname': '', 'nachname': fid, 'nummer': None}


def _team(s, n, tid):
    return n.team(tid, s['teams'].get(tid, tid))


def zeit_app(e, sieger):
    """Die Zeit eines Rennergebnisses im App-Format."""
    if e['ausfall'] or not e['platz'].isdigit():
        return 'DNF'
    if e['runden_zurueck']:
        return '+1 Runde' if e['runden_zurueck'] == 1 else f'+{e["runden_zurueck"]} Runden'
    if sieger:
        return e['zeit'] or ''
    return e['abstand'] or e['zeit'] or ''


def _block(s, n, eintraege, art, jetzt):
    if not eintraege:
        return None
    plaetze = []
    for i, e in enumerate(eintraege):
        zeit = zeit_app(e, i == 0) if art == 'ergebnis' else (e['zeit'] or '')
        plaetze.append({'name': n.fahrer(e['fahrer'], _info(s, e['fahrer']))['name'],
                        'team': _team(s, n, e['team']), 'zeit': zeit})
    return {'stand': 'endgueltig', 'quelle': 'datensatz', 'wann': jetzt, 'plaetze': plaetze}


def _kalender(s, n):
    kalender = []
    for r in s['rennen']:
        stadt, land = n.ort(r['kreis'], s['kreise'].get(r['kreis'], {}), s['laender'])
        q = r['termine'].get('quali') or {}
        kalender.append({
            'runde': r['runde'],
            'stadt': stadt,
            'land': land,
            'datum': r['datum'],
            'rennen': fmt.utc(r['datum'], r['zeit']),
            'quali_datum': q.get('datum'),
            'quali': fmt.utc(q.get('datum'), q.get('zeit')),
            'sessions': [
                {'typ': typ, 'datum': r['termine'][typ]['datum'],
                 'zeit': fmt.utc(r['termine'][typ]['datum'], r['termine'][typ]['zeit'])}
                for typ in fmt.SESSION_TYPEN if typ in r['termine']
            ],
        })
    return kalender


def _aktiv(s, runde):
    return [t for t in s['teilnehmer'] if not t['test'] and (not t['runden'] or runde in t['runden'])]


def _nummern(s):
    nr = {}
    for r in s['rennen']:
        for liste in (r['ergebnis'], r['quali'], r['grid']):
            for e in liste or []:
                if e['nr'] is not None:
                    nr[e['fahrer']] = e['nr']
    return nr


def _starter(s, n, nummern):
    starter = {}
    for r in s['rennen']:
        quelle = r['ergebnis'] or r['quali']
        paare = [(e['fahrer'], e['team']) for e in quelle] if quelle else [(t['fahrer'], t['team']) for t in _aktiv(s, r['runde'])]
        starter[str(r['runde'])] = [
            {'name': n.fahrer(f, _info(s, f))['name'], 'team': _team(s, n, t),
             'nr': nummern.get(f, _info(s, f).get('nummer'))}
            for f, t in paare
        ]
    return starter


def _aktuelle_runde(s):
    offen = [r['runde'] for r in s['rennen'] if not r['ergebnis']]
    if offen:
        return offen[0]
    return s['rennen'][-1]['runde'] if s['rennen'] else 0


def _fahrer(s, n, nummern):
    aktiv = _aktiv(s, _aktuelle_runde(s)) or [t for t in s['teilnehmer'] if not t['test']]
    team_von = {}
    for t in aktiv:
        team_von[t['fahrer']] = t['team']
    liste = []
    for fid, tid in team_von.items():
        x = n.fahrer(fid, _info(s, fid))
        eintrag = {'name': x['name'], 'vorname': x['vorname'], 'team': _team(s, n, tid),
                   'nr': nummern.get(fid, _info(s, fid).get('nummer'))}
        if x['neu']:
            eintrag['neu'] = True
        liste.append(eintrag)
    return liste


def _wm(s, n):
    team_von = {t['fahrer']: t['team'] for t in s['teilnehmer'] if not t['test']}
    for r in s['rennen']:
        for e in r['ergebnis'] or []:
            team_von[e['fahrer']] = e['team']
    return {
        'fahrer': [
            {'platz': e['platz'], 'name': n.fahrer(e['fahrer'], _info(s, e['fahrer']))['name'],
             'team': _team(s, n, team_von[e['fahrer']]) if e['fahrer'] in team_von else '',
             'punkte': e['punkte']}
            for e in s['wm_fahrer']
        ],
        'teams': [{'platz': e['platz'], 'team': _team(s, n, e['team']), 'punkte': e['punkte']} for e in s['wm_teams']],
    }


def saison_bauen(s, n, jetzt, alt=None):
    """Eine Saison der Quelle als Spiegeldatei im Format v1; alt liefert die Zeitstempel unveränderter Blöcke."""
    nummern = _nummern(s)
    rennen = {}
    for r in s['rennen']:
        bloecke = {art: _block(s, n, r[art], art, jetzt) for art in fmt.BLOECKE}
        if any(bloecke.values()):
            rennen[str(r['runde'])] = bloecke
    return {
        'format': fmt.FORMAT,
        'saison': s['jahr'],
        'erzeugt': jetzt,
        'lizenz': dict(fmt.LIZENZ),
        'kalender': _kalender(s, n),
        'fahrer': _fahrer(s, n, nummern),
        'starter': _starter(s, n, nummern),
        'rennen': fmt.wann_uebernehmen(rennen, alt),
        'wm': _wm(s, n),
    }


def lauf(ziel, saisons, tabellen, jetzt, datenstand=''):
    """Prüft und schreibt je Saison; unplausible Saisons lassen den alten Stand stehen.

    Gibt je Jahr 'geschrieben', 'unveraendert' oder 'abgelehnt: <Gründe>' zurück.
    """
    ziel = pathlib.Path(ziel)
    tab = namen_modul.tabellen_laden(tabellen)
    stand_alt = fmt.lesen(ziel / 'stand.json') or {}
    eintraege = {e['saison']: e for e in stand_alt.get('saisons', [])}
    ergebnis, meldungen, geaendert = {}, [], False
    for jahr in sorted(saisons):
        n = namen_modul.Namen(tab)
        pfad = ziel / f'{jahr}.json'
        alt = fmt.lesen(pfad)
        try:
            d = saison_bauen(saisons[jahr], n, jetzt, alt)
        except (KeyError, ValueError, TypeError, AttributeError) as e:
            ergebnis[jahr] = f'abgelehnt: Daten unlesbar ({e!r})'
            continue
        fehler = fmt.schema_fehler(d) + plausibel.pruefen(d, alt, n.bekannt)
        if fehler:
            ergebnis[jahr] = 'abgelehnt: ' + '; '.join(fehler)
            continue
        neue = n.meldungen + [f'Abgesagt: {a}' for a in plausibel.absagen(d, alt)[0]]
        meldungen += [m for m in neue if m not in meldungen]
        if fmt.schreiben(pfad, d):
            ergebnis[jahr] = 'geschrieben'
            geaendert = True
            eintraege[jahr] = {
                'saison': jahr,
                'datei': pfad.name,
                'erzeugt': jetzt,
                'rennen': len(d['kalender']),
                'ergebnisse': sum(1 for r in d['rennen'].values() if r['ergebnis']),
            }
        else:
            ergebnis[jahr] = 'unveraendert'
    if geaendert:
        fmt.schreiben(ziel / 'stand.json', {
            'format': fmt.FORMAT,
            'erzeugt': jetzt,
            'datenstand': datenstand,
            'saisons': [eintraege[j] for j in sorted(eintraege)],
            'meldungen': meldungen,
            'lizenz': dict(fmt.LIZENZ),
        })
    return ergebnis


def _jahre(verfuegbar, gewuenscht, jetzt):
    if gewuenscht:
        return [j for j in gewuenscht if j in verfuegbar]
    return [j for j in (jetzt.year, jetzt.year + 1) if j in verfuegbar and j >= ERSTES_JAHR]


def quelle_holen(gewuenscht, jetzt):
    """Lädt die Saisons aus dem Netz: erst die Roh-YAML, bei jedem Fehler das Release."""
    kandidaten = list(gewuenscht or (jetzt.year, jetzt.year + 1))
    try:
        dateien, stand = f1db.roh_holen(kandidaten)
        jahre = _jahre(f1db.jahre_roh(dateien), gewuenscht, jetzt)
        return {j: f1db.aus_roh(dateien, j) for j in jahre}, stand
    except Exception as e:  # noqa: BLE001
        print(f'::warning::Roh-YAML nicht lesbar, Rückfall auf Release: {type(e).__name__}')
    daten, tag = f1db.release_holen()
    jahre = _jahre(f1db.jahre_release(daten), gewuenscht, jetzt)
    return {j: f1db.aus_release(daten, j) for j in jahre}, tag


def _laden(args, jetzt):
    if args.roh:
        dateien = f1db.ordner_lesen(args.roh)
        jahre = _jahre(f1db.jahre_roh(dateien), args.jahre, jetzt)
        return {j: f1db.aus_roh(dateien, j) for j in jahre}, 'lokal'
    if args.release:
        daten = fmt.lesen(args.release)
        jahre = _jahre(f1db.jahre_release(daten), args.jahre, jetzt)
        return {j: f1db.aus_release(daten, j) for j in jahre}, 'lokal'
    return quelle_holen(args.jahre, jetzt)


def main(argv=None):
    """Kommandozeile: liest die Quelle und schreibt den Spiegel."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--ziel', default=str(ZIEL))
    p.add_argument('--tabellen', default=str(TABELLEN))
    p.add_argument('--jahre', type=int, nargs='*')
    p.add_argument('--roh', help='lokaler src/data-Ordner statt Download')
    p.add_argument('--release', help='lokale f1db.json statt Download')
    args = p.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    jetzt = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    try:
        saisons, stand = _laden(args, jetzt)
    except Exception as e:  # noqa: BLE001
        print(f'::error::Quelle nicht lesbar: {e!r}')
        return 2
    if not saisons:
        print('::error::keine passende Saison in der Quelle')
        return 2
    ergebnis = lauf(args.ziel, saisons, args.tabellen, jetzt.strftime('%Y-%m-%dT%H:%M:%SZ'), stand)
    stand_neu = fmt.lesen(pathlib.Path(args.ziel) / 'stand.json') or {}
    for m in stand_neu.get('meldungen', []):
        print(f'::warning::{m}')
    fehler = False
    for jahr, text in ergebnis.items():
        if text.startswith('abgelehnt'):
            fehler = True
            print(f'::error::{jahr}: {text}')
        else:
            print(f'{jahr}: {text}')
    return 1 if fehler else 0


if __name__ == '__main__':
    sys.exit(main())
