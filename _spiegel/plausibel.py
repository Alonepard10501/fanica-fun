"""Plausibilitätsprüfung einer Saisondatei vor dem Schreiben."""

from collections import Counter, defaultdict

MIN_RENNEN = 5
MIN_FAHRER = 15
MAX_JE_TEAM = 2
MAX_ABSAGEN = 3
TOP = 10


def _alle_eintraege(d):
    e = list(d['fahrer'])
    e += [s for liste in d['starter'].values() for s in liste]
    e += [p for r in d['rennen'].values() for b in r.values() if b for p in b['plaetze']]
    e += list(d['wm']['fahrer'])
    return e


def _nach_ort(kalender):
    orte = defaultdict(list)
    for k in sorted(kalender, key=lambda k: k['datum']):
        orte[k['stadt']].append(k)
    return orte


def _hat_daten(d, runde):
    return any((d.get('rennen') or {}).get(str(runde), {}).values())


def absagen(d, alt, hoechst=None):
    """Abgesagte Rennen gegenüber dem alten Stand und die Gründe, warum das Verschwinden unplausibel ist.

    Abgesagt ist ein Rennen nach heute, das im alten Stand ohne Ergebnis, Quali und Startaufstellung
    stand und in der Quelle fehlt. Die Saison bleibt höchstens MAX_ABSAGEN Rennen unter ihrem
    Höchststand hoechst.
    """
    if not alt:
        return [], []
    heute = d['erzeugt'][:10]
    neu = _nach_ort(d['kalender'])
    weg = []
    for ort, liste in _nach_ort(alt.get('kalender', [])).items():
        weg += liste[len(neu.get(ort, [])):]
    fehler = []
    for k in weg:
        if _hat_daten(alt, k['runde']):
            fehler.append(f'Rennen mit Ergebnis verschwunden: {k["stadt"]}')
        elif k['datum'] <= heute:
            fehler.append(f'Rennen am oder vor heute verschwunden: {k["stadt"]} ({k["datum"]})')
    if len(weg) > MAX_ABSAGEN:
        fehler.append(f'{len(weg)} Rennen auf einmal verschwunden')
    hoch = max(hoechst or 0, len(alt.get('kalender', [])))
    if hoch - len(d['kalender']) > MAX_ABSAGEN:
        fehler.append(f'{hoch - len(d["kalender"])} Rennen unter dem Höchststand {hoch}')
    if fehler:
        return [], fehler
    return [f'{k["stadt"]} ({k["datum"]})' for k in weg], []


def _bloecke_erhalten(d, alt):
    f = []
    neu = _nach_ort(d['kalender'])
    for ort, liste in _nach_ort(alt.get('kalender', [])).items():
        for alt_k, neu_k in zip(liste, neu.get(ort, [])):
            for name, b in ((alt.get('rennen') or {}).get(str(alt_k['runde'])) or {}).items():
                if b and not (d['rennen'].get(str(neu_k['runde'])) or {}).get(name):
                    f.append(f'{ort}: {name} verschwunden')
    return f


def _zu_viele(wo, teams):
    return [f'{wo}: {team} mit {n} Fahrern' for team, n in Counter(teams).items() if n > MAX_JE_TEAM]


def teams_je_runde(d, saison=None):
    """Gründe, wenn in einer Runde mehr als MAX_JE_TEAM Fahrer eines Teams stehen.

    Geprüft werden der starter jeder Runde, jeder Block und, mit saison, die aktiven Teilnehmer ohne Testfahrer.
    """
    f = []
    for runde, liste in d['starter'].items():
        f += _zu_viele(f'Runde {runde} starter', [s['team'] for s in liste])
    for runde, bloecke in d['rennen'].items():
        for name, b in bloecke.items():
            if b:
                f += _zu_viele(f'Runde {runde} {name}', [p['team'] for p in b['plaetze']])
    for r in (saison or {}).get('rennen', []):
        aktiv = [t['team'] for t in saison['teilnehmer']
                 if not t['test'] and (not t['runden'] or r['runde'] in t['runden'])]
        f += _zu_viele(f'Runde {r["runde"]} Teilnehmer', aktiv)
    return f


def pruefen(d, alt, bekannt, hoechst=None, saison=None):
    """Liste der Gründe, warum d nicht geschrieben werden darf; leer heißt plausibel.

    alt ist der bisherige Stand derselben Saison oder None, hoechst die größte bisherige Rennzahl,
    saison die Quelldaten; bekannt prüft, ob ein Fahrername in der Tabelle steht.
    Jeder Name ohne Kennzeichen neu muss in der Tabelle stehen.
    """
    f = []
    if len(d['kalender']) < MIN_RENNEN:
        f.append(f'nur {len(d["kalender"])} Rennen')
    if alt:
        f += absagen(d, alt, hoechst)[1]
        f += _bloecke_erhalten(d, alt)
    if len(d['fahrer']) < MIN_FAHRER:
        f.append(f'nur {len(d["fahrer"])} Fahrer')
    f += _zu_viele('Fahrerliste', [x['team'] for x in d['fahrer']])
    f += teams_je_runde(d, saison)
    for runde, bloecke in d['rennen'].items():
        for name, b in bloecke.items():
            if not b:
                continue
            top = [p['name'] for p in b['plaetze'][:TOP]]
            for x, n in Counter(top).items():
                if n > 1:
                    f.append(f'Runde {runde} {name}: {x} doppelt')
    for name in sorted({e['name'] for e in _alle_eintraege(d) if not e.get('neu') and not bekannt(e['name'])}):
        f.append(f'unbekannter Name ohne Kennzeichen: {name}')
    return f
