"""Plausibilitätsprüfung einer Saisondatei vor dem Schreiben."""

from collections import Counter

MIN_RENNEN = 5
MIN_FAHRER = 15
MAX_JE_TEAM = 2
TOP = 10


def _alle_namen(d):
    namen = [f['name'] for f in d['fahrer']]
    namen += [s['name'] for liste in d['starter'].values() for s in liste]
    namen += [p['name'] for r in d['rennen'].values() for b in r.values() if b for p in b['plaetze']]
    namen += [f['name'] for f in d['wm']['fahrer']]
    return namen


def pruefen(d, alt, bekannt):
    """Liste der Gründe, warum d nicht geschrieben werden darf; leer heißt plausibel.

    alt ist der bisherige Stand derselben Saison oder None, bekannt prüft einen Fahrernamen.
    """
    f = []
    if len(d['kalender']) < MIN_RENNEN:
        f.append(f'nur {len(d["kalender"])} Rennen')
    if alt:
        neu = Counter(k['stadt'] for k in d['kalender'])
        for ort, n in Counter(k['stadt'] for k in alt.get('kalender', [])).items():
            if neu[ort] < n:
                f.append(f'Rennen verschwunden: {ort}')
        for runde, bloecke in (alt.get('rennen') or {}).items():
            for name, b in bloecke.items():
                if b and not (d['rennen'].get(runde) or {}).get(name):
                    f.append(f'Runde {runde}: {name} verschwunden')
    if len(d['fahrer']) < MIN_FAHRER:
        f.append(f'nur {len(d["fahrer"])} Fahrer')
    for team, n in Counter(x['team'] for x in d['fahrer']).items():
        if n > MAX_JE_TEAM:
            f.append(f'{team}: {n} Fahrer')
    for runde, bloecke in d['rennen'].items():
        for name, b in bloecke.items():
            if not b:
                continue
            top = [p['name'] for p in b['plaetze'][:TOP]]
            for x, n in Counter(top).items():
                if n > 1:
                    f.append(f'Runde {runde} {name}: {x} doppelt')
    for name in sorted(set(_alle_namen(d))):
        if not bekannt(name):
            f.append(f'unbekannter Name ohne Kennzeichen: {name}')
    return f
