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
BESTAETIGEN = datetime.timedelta(hours=1)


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


def _person(s, n, fid, **felder):
    x = n.fahrer(fid, _info(s, fid))
    eintrag = {'name': x['name'], **felder}
    if x['neu']:
        eintrag['neu'] = True
    return eintrag


def _block(s, n, eintraege, art, jetzt):
    if not eintraege:
        return None
    plaetze = []
    for i, e in enumerate(eintraege):
        zeit = zeit_app(e, i == 0) if art == 'ergebnis' else (e['zeit'] or '')
        plaetze.append(_person(s, n, e['fahrer'], team=_team(s, n, e['team']), zeit=zeit))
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
            _person(s, n, f, team=_team(s, n, t), nr=nummern.get(f, _info(s, f).get('nummer')))
            for f, t in paare
        ]
    return starter


def _stammfahrer(s):
    """Je Team die zwei Fahrer mit den meisten Runden der Saison; vor der Saison alle gemeldeten."""
    kandidaten = sorted(
        (t for t in s['teilnehmer'] if not t['test']),
        key=lambda t: (len(t['runden']), max(t['runden'], default=0)),
        reverse=True,
    )
    gewaehlt, je_team = {}, {}
    for t in kandidaten:
        if t['fahrer'] not in gewaehlt and je_team.get(t['team'], 0) < 2:
            gewaehlt[t['fahrer']] = t['team']
            je_team[t['team']] = je_team.get(t['team'], 0) + 1
    reihenfolge = [t['fahrer'] for t in s['teilnehmer']]
    return sorted(gewaehlt.items(), key=lambda x: reihenfolge.index(x[0]))


def _fahrer(s, n, nummern):
    return [
        _person(s, n, fid, vorname=n.fahrer(fid, _info(s, fid))['vorname'], team=_team(s, n, tid),
                nr=nummern.get(fid, _info(s, fid).get('nummer')))
        for fid, tid in _stammfahrer(s)
    ]


def _wm(s, n):
    team_von = {t['fahrer']: t['team'] for t in s['teilnehmer'] if not t['test']}
    for r in s['rennen']:
        for e in r['ergebnis'] or []:
            team_von[e['fahrer']] = e['team']
    return {
        'fahrer': [
            _person(s, n, e['fahrer'], platz=e['platz'],
                    team=_team(s, n, team_von[e['fahrer']]) if e['fahrer'] in team_von else '',
                    punkte=e['punkte'])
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


def _zeit(text):
    return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ')


def _stand_meldungen(meldungen, eintraege):
    m = list(meldungen)
    for e in eintraege.values():
        m += [f'Abgesagt: {a}' for a in e.get('absagen', [])]
        m += [f'Absage unbestätigt: {a}' for a in (e.get('absagen_offen') or {}).get('orte', [])]
    return list(dict.fromkeys(m))


def lauf(ziel, saisons, tabellen, jetzt, datenstand=''):
    """Prüft und schreibt je Saison; unplausible Saisons lassen den alten Stand stehen.

    Eine Absage wird erst geschrieben, wenn zwei Läufe im Abstand von mindestens BESTAETIGEN
    dieselbe zeigen. Gibt je Jahr 'geschrieben', 'unveraendert', 'wartet: <Absagen>' oder
    'abgelehnt: <Gründe>' zurück.
    """
    ziel = pathlib.Path(ziel)
    tab = namen_modul.tabellen_laden(tabellen)
    stand_alt = fmt.lesen(ziel / 'stand.json') or {}
    eintraege = {e['saison']: e for e in stand_alt.get('saisons', [])}
    ergebnis, meldungen, geschrieben = {}, [], False
    for jahr in sorted(saisons):
        n = namen_modul.Namen(tab)
        pfad = ziel / f'{jahr}.json'
        alt = fmt.lesen(pfad)
        eintrag = dict(eintraege.get(jahr) or {'saison': jahr, 'datei': pfad.name})
        hoechst = eintrag.get('hoechststand')
        try:
            d = saison_bauen(saisons[jahr], n, jetzt, alt)
        except (KeyError, ValueError, TypeError, AttributeError) as e:
            ergebnis[jahr] = f'abgelehnt: Daten unlesbar ({e!r})'
            continue
        fehler = fmt.schema_fehler(d) + plausibel.pruefen(d, alt, n.bekannt, hoechst, saisons[jahr])
        if fehler:
            ergebnis[jahr] = 'abgelehnt: ' + '; '.join(fehler)
            continue
        meldungen += n.meldungen
        weg = plausibel.absagen(d, alt, hoechst)[0]
        offen = eintrag.get('absagen_offen')
        gleich = bool(offen) and offen['orte'] == weg
        if weg and not (gleich and _zeit(jetzt) - _zeit(offen['seit']) >= BESTAETIGEN):
            if not gleich:
                eintrag['absagen_offen'] = {'orte': weg, 'seit': jetzt}
            eintraege[jahr] = eintrag
            ergebnis[jahr] = 'wartet: Absage unbestätigt (' + ', '.join(weg) + ')'
            continue
        eintrag.pop('absagen_offen', None)
        if weg:
            eintrag['absagen'] = eintrag.get('absagen', []) + weg
        eintrag['hoechststand'] = max(hoechst or 0, len((alt or {}).get('kalender', [])), len(d['kalender']))
        if fmt.schreiben(pfad, d):
            ergebnis[jahr] = 'geschrieben'
            geschrieben = True
            eintrag.update(erzeugt=jetzt, rennen=len(d['kalender']),
                           ergebnisse=sum(1 for r in d['rennen'].values() if r['ergebnis']))
        else:
            ergebnis[jahr] = 'unveraendert'
        eintraege[jahr] = eintrag
    saisons_neu = [eintraege[j] for j in sorted(eintraege)]
    if not geschrieben and saisons_neu == stand_alt.get('saisons'):
        return ergebnis
    stand = dict(stand_alt)
    stand.update({
        'format': fmt.FORMAT,
        'erzeugt': jetzt if geschrieben or 'erzeugt' not in stand_alt else stand_alt['erzeugt'],
        'datenstand': datenstand if geschrieben or 'datenstand' not in stand_alt else stand_alt['datenstand'],
        'saisons': saisons_neu,
        'meldungen': _stand_meldungen(list(dict.fromkeys(meldungen)), eintraege),
        'lizenz': dict(fmt.LIZENZ),
    })
    fmt.schreiben(ziel / 'stand.json', stand)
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
    except Exception as e:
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
    except Exception as e:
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
