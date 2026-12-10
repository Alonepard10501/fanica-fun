"""Prüft den Live-Spiegel über GitHub Pages: Alter, letzte Quelle, Meldungen, Schema und Erreichbarkeit.

Aufruf: python _spiegel/pruefen.py   (Exit 0 = in Ordnung, 1 = bitte ansehen)
"""

import datetime
import json
import sys
import time
import urllib.error
import urllib.request

import format as fmt

BASIS = 'https://alonepard10501.github.io/fanica-fun/'
SEITEN = ('index.html', 'einladung.html', 'datenschutz.html')
HOECHSTALTER = datetime.timedelta(days=8)
ZEITLIMIT = 20


def holen(url):
    """HTTP-Status und Inhalt einer Adresse; Netzfehler ergeben Status 0."""
    anfrage = urllib.request.Request(url, headers={'User-Agent': 'datenspiegel-pruefung/1'})
    try:
        with urllib.request.urlopen(anfrage, timeout=ZEITLIMIT) as a:
            return a.status, a.read()
    except urllib.error.HTTPError as e:
        return e.code, b''
    except (urllib.error.URLError, OSError):
        return 0, b''


def _zeit(t):
    return datetime.datetime.strptime(t, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)


def _json(holer, pfad):
    status, daten = holer(f'{BASIS}{pfad}?t={int(time.time())}')
    if status != 200:
        return status, None
    try:
        return status, json.loads(daten.decode('utf-8'))
    except ValueError:
        return status, None


def bericht(holer, jetzt):
    """Berichtszeilen und Gesamturteil zum Live-Spiegel."""
    zeilen, ok = [], True
    status, stand = _json(holer, 'spiegel/v1/stand.json')
    if stand is None:
        return [f'stand.json nicht lesbar (HTTP {status})'], False
    letzte = max(stand.get('erzeugt') or '', stand.get('lebenszeichen') or '')
    alter = jetzt - _zeit(letzte) if letzte else None
    stunden = int(alter.total_seconds() // 3600) if alter else -1
    zeilen.append(f'Stand erzeugt {stand.get("erzeugt")}, Lebenszeichen {stand.get("lebenszeichen", "-")}, '
                  f'Alter {stunden} h')
    zeilen.append(f'Letzte Quelle: {stand.get("datenstand") or "-"}')
    if alter is None or alter > HOECHSTALTER:
        zeilen.append('ZU ALT: der Zeitplan läuft vermutlich nicht')
        ok = False
    if stand.get('ausfall'):
        a = stand['ausfall']
        zeilen.append(f'AUSFALL seit {a.get("seit")}: {a.get("grund")}')
        ok = False
    for jahr, grund in (stand.get('abgelehnt') or {}).items():
        zeilen.append(f'ABGELEHNT {jahr}: {grund}')
        ok = False
    for m in stand.get('meldungen') or []:
        zeilen.append(f'Meldung: {m}')
    for s in stand.get('saisons') or []:
        st, d = _json(holer, f'spiegel/v1/{s["datei"]}')
        fehler = fmt.schema_fehler(d) if d is not None else [f'HTTP {st}']
        if fehler:
            ok = False
            zeilen.append(f'{s["datei"]}: FEHLER {"; ".join(fehler[:3])}')
        else:
            zeilen.append(f'{s["datei"]}: {len(d["kalender"])} Rennen, '
                          f'{sum(1 for r in d["rennen"].values() if r["ergebnis"])} Ergebnisse, erzeugt {d["erzeugt"]}')
    for seite in SEITEN:
        st, _ = holer(f'{BASIS}{seite}')
        zeilen.append(f'{seite}: HTTP {st}')
        ok = ok and st == 200
    return zeilen, ok


def main():
    """Gibt den Bericht aus; Exit 1, wenn etwas anzusehen ist."""
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    zeilen, ok = bericht(holen, datetime.datetime.now(datetime.timezone.utc))
    print('\n'.join(zeilen))
    print('IN ORDNUNG' if ok else 'BITTE ANSEHEN')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
