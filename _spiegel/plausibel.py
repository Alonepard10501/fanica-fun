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


def absagen(d, alt):
    """Abgesagte Rennen gegenüber dem alten Stand und die Gründe, warum das Verschwinden unplausibel ist.

    Abgesagt ist ein Rennen, das im alten Stand ohne Ergebnis, Quali und Startaufstellung stand
    und in der Quelle fehlt; höchstens MAX_ABSAGEN auf einmal.
    """
    if not alt:
        return [], []
    neu = _nach_ort(d['kalender'])
    weg = []
    for ort, liste in _nach_ort(alt.get('kalender', [])).items():
        weg += liste[len(neu.get(ort, [])):]
    fehler = [f'Rennen mit Ergebnis verschwunden: {k["stadt"]}' for k in weg if _hat_daten(alt, k['runde'])]
    if len(weg) > MAX_ABSAGEN:
        fehler.append(f'{len(weg)} Rennen auf einmal verschwunden')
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


def pruefen(d, alt, bekannt):
    """Liste der Gründe, warum d nicht geschrieben werden darf; leer heißt plausibel.

    alt ist der bisherige Stand derselben Saison oder None; bekannt prüft, ob ein Fahrername in der Tabelle steht.
    Jeder Name ohne Kennzeichen neu muss in der Tabelle stehen.
    """
    f = []
    if len(d['kalender']) < MIN_RENNEN:
        f.append(f'nur {len(d["kalender"])} Rennen')
    if alt:
        f += absagen(d, alt)[1]
        f += _bloecke_erhalten(d, alt)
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
    for name in sorted({e['name'] for e in _alle_eintraege(d) if not e.get('neu') and not bekannt(e['name'])}):
        f.append(f'unbekannter Name ohne Kennzeichen: {name}')
    return f
