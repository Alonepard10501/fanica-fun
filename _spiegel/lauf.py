"""Betrieb des Spiegels in GitHub Actions: Zeitfenster, Ausfallverhalten, Lebenszeichen und Commit.

Endet immer mit Exit 0; Probleme stehen in spiegel/v1/stand.json und im Actions-Log.
Aufruf: python _spiegel/lauf.py [--push] [--immer] [--kein-commit] [--repo PFAD]
"""

import argparse
import datetime
import json
import os
import pathlib
import socket
import subprocess
import sys
import tarfile
import time
import urllib.error

import abgleich
import format as fmt

SPIEGEL = pathlib.Path(__file__).resolve().parent
REPO = SPIEGEL.parent
EIGENER_PFAD = 'spiegel/'
TAGES_STUNDE = 5
VOR_QUALI = datetime.timedelta(hours=1)
NACH_RENNTAG = datetime.timedelta(days=4)
LEBENSZEICHEN = datetime.timedelta(days=7)
BOT_NAME = 'github-actions[bot]'
BOT_MAIL = '41898282+github-actions[bot]@users.noreply.github.com'
PUSH_VERSUCHE = 3
GIT_ZEITLIMIT = 120


def zeit(text):
    """'JJJJ-MM-TTTHH:MM:SSZ' als Zeitpunkt in UTC."""
    return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)


def text(t):
    """Ein Zeitpunkt als 'JJJJ-MM-TTTHH:MM:SSZ'."""
    return t.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _tag(datum):
    return datetime.datetime.strptime(datum, '%Y-%m-%d').replace(tzinfo=datetime.timezone.utc)


def fenster(kalender, jetzt):
    """'rennwochenende' von Quali-Start -1 h bis Renntag +3 Tage, 'taeglich' in der Tagesstunde, sonst 'pause'.

    Ohne Kalender gilt jeder Lauf als Rennwochenende.
    """
    if not kalender:
        return 'rennwochenende'
    for k in kalender:
        if k.get('quali'):
            beginn = zeit(k['quali']) - VOR_QUALI
        elif k.get('quali_datum'):
            beginn = _tag(k['quali_datum']) - VOR_QUALI
        else:
            beginn = _tag(k['datum']) - datetime.timedelta(days=1) - VOR_QUALI
        if beginn <= jetzt < _tag(k['datum']) + NACH_RENNTAG:
            return 'rennwochenende'
    return 'taeglich' if jetzt.hour == TAGES_STUNDE else 'pause'


def kalender_lokal(ziel):
    """Die Kalender aller Saisondateien im Ausgabeordner."""
    kalender = []
    for p in sorted(pathlib.Path(ziel).glob('[0-9][0-9][0-9][0-9].json')):
        kalender += (fmt.lesen(p) or {}).get('kalender', [])
    return kalender


def ausfall_grund(e):
    """Kurzer, quellenneutraler Grund eines Quellenfehlers."""
    innen = e.reason if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError) else None
    if isinstance(e, (TimeoutError, socket.timeout)) or isinstance(innen, (TimeoutError, socket.timeout)):
        return 'Zeitüberschreitung'
    if isinstance(e, (urllib.error.URLError, ConnectionError)):
        return 'nicht erreichbar'
    if isinstance(e, (ValueError, KeyError, IndexError, TypeError, tarfile.TarError, StopIteration)):
        return 'Antwort unlesbar'
    if isinstance(e, OSError):
        return 'nicht erreichbar'
    return 'Fehler'


def lebenszeichen(stand, jetzt):
    """Setzt ein Lebenszeichen, wenn seit 7 Tagen weder Änderung noch Lebenszeichen war; wahr bei Setzen."""
    letzte = max(stand.get('erzeugt') or '', stand.get('lebenszeichen') or '')
    if letzte and jetzt - zeit(letzte) < LEBENSZEICHEN:
        return False
    stand['lebenszeichen'] = text(jetzt)
    return True


def _grundstand(jetzt):
    return {'format': fmt.FORMAT, 'erzeugt': text(jetzt), 'datenstand': '', 'saisons': [], 'meldungen': [],
            'lizenz': dict(fmt.LIZENZ)}


def netz_laden(jetzt):
    """Lädt die Saisons des laufenden und des folgenden Jahres aus dem Netz."""
    return abgleich.quelle_holen(None, jetzt)


def ausfuehren(repo, jetzt, laden, immer=False):
    """Ein Lauf ohne Git: Fenster prüfen, Quelle lesen, Spiegel und stand.json schreiben, Schema prüfen."""
    ziel = pathlib.Path(repo) / 'spiegel' / 'v1'
    modus = 'voll' if immer else fenster(kalender_lokal(ziel), jetzt)
    info = {'modus': modus, 'ergebnis': {}, 'schema_ok': True}
    ausfall, geladen = None, False
    if modus != 'pause':
        try:
            saisons, datenstand = laden(jetzt)
            if not saisons:
                raise KeyError('keine Saison')
            geladen = True
        except Exception as e:
            ausfall = ausfall_grund(e)
            print(f'::warning::Quelle: {ausfall} ({type(e).__name__})')
        else:
            info['ergebnis'] = abgleich.lauf(ziel, saisons, abgleich.TABELLEN, text(jetzt), datenstand)
    pfad = ziel / 'stand.json'
    stand = fmt.lesen(pfad) or _grundstand(jetzt)
    if modus != 'pause':
        if ausfall:
            seit = (stand.get('ausfall') or {}).get('seit', text(jetzt))
            stand['ausfall'] = {'seit': seit, 'grund': ausfall}
        else:
            stand.pop('ausfall', None)
    if geladen:
        abgelehnt = {str(j): t for j, t in info['ergebnis'].items() if t.startswith('abgelehnt')}
        if abgelehnt:
            stand['abgelehnt'] = abgelehnt
        else:
            stand.pop('abgelehnt', None)
    lebenszeichen(stand, jetzt)
    fmt.schreiben(pfad, stand)
    for p in sorted(ziel.glob('[0-9][0-9][0-9][0-9].json')):
        fehler = fmt.schema_fehler(fmt.lesen(p) or {})
        if fehler:
            info['schema_ok'] = False
            print(f'::warning::Schema {p.name}: {"; ".join(fehler[:5])}')
    return info


def _git(repo, *args):
    return subprocess.run(['git', *args], cwd=repo, capture_output=True, text=True, encoding='utf-8',
                          timeout=GIT_ZEITLIMIT)


STAND_PFAD = 'spiegel/v1/stand.json'


def _ohne_ausfall(text):
    try:
        d = json.loads(text)
    except ValueError:
        return None
    if isinstance(d, dict):
        d.pop('ausfall', None)
    return d


def nur_ausfall_geaendert(repo):
    """Wahr, wenn sich unter spiegel/ nur der Ausfall-Eintrag in stand.json geändert hat."""
    zeilen = [z for z in _git(repo, 'status', '--porcelain', '--', EIGENER_PFAD).stdout.splitlines() if z.strip()]
    if [z[3:] for z in zeilen] != [STAND_PFAD] or not zeilen[0].startswith(' M'):
        return False
    vorher = _git(repo, 'show', f'HEAD:{STAND_PFAD}')
    if vorher.returncode:
        return False
    jetzt = (pathlib.Path(repo) / STAND_PFAD).read_text(encoding='utf-8')
    alt = _ohne_ausfall(vorher.stdout)
    return alt is not None and alt == _ohne_ausfall(jetzt)


def committen(repo, nachricht, push=False):
    """Committet Änderungen unter spiegel/ als Bot, höchstens einmal; mit push vorher pull --rebase.

    Ist außerhalb von spiegel/ schon etwas gestagt oder hat sich nur der Ausfall geändert, wird nichts
    committet. Wahr, wenn ein neuer Commit entstanden und, falls verlangt, gepusht ist.
    """
    if not _git(repo, 'status', '--porcelain', '--', EIGENER_PFAD).stdout.strip():
        return False
    if nur_ausfall_geaendert(repo):
        print('Nur der Ausfall hat sich geändert, kein Commit')
        return False
    vorher = [p for p in _git(repo, 'diff', '--cached', '--name-only').stdout.split('\n') if p]
    if any(not p.startswith(EIGENER_PFAD) for p in vorher):
        print('::warning::Fremde Dateien gestagt, kein Commit')
        return False
    _git(repo, 'add', '--', EIGENER_PFAD)
    gestagt = [p for p in _git(repo, 'diff', '--cached', '--name-only').stdout.split('\n') if p]
    if not gestagt or any(not p.startswith(EIGENER_PFAD) for p in gestagt):
        return False
    r = _git(repo, '-c', f'user.name={BOT_NAME}', '-c', f'user.email={BOT_MAIL}',
             'commit', '-q', '-m', nachricht, '--', EIGENER_PFAD)
    if r.returncode:
        print(f'::warning::Commit gescheitert: {r.stderr.strip()[:200]}')
        return False
    if push:
        for versuch in range(PUSH_VERSUCHE):
            p = _git(repo, '-c', f'user.name={BOT_NAME}', '-c', f'user.email={BOT_MAIL}',
                     'pull', '--rebase', '--autostash', '-q')
            if p.returncode == 0 and _git(repo, 'push', '-q').returncode == 0:
                break
            if p.returncode:
                _git(repo, 'rebase', '--abort')
            time.sleep(2 * (versuch + 1))
        else:
            print('::warning::Push nach Wiederholungen gescheitert; der nächste Lauf versucht es erneut')
            return False
    return True


def _ausgabe(name, wert):
    datei = os.environ.get('GITHUB_OUTPUT')
    if datei:
        with open(datei, 'a', encoding='utf-8') as f:
            f.write(f'{name}={wert}\n')


def main(argv=None):
    """Kommandozeile für den Zeitplan-Lauf; endet immer mit 0."""
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--repo', default=str(REPO))
    p.add_argument('--push', action='store_true')
    p.add_argument('--immer', action='store_true', help='Fenster übergehen')
    p.add_argument('--kein-commit', action='store_true')
    args = p.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    jetzt = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    try:
        info = ausfuehren(args.repo, jetzt, netz_laden, args.immer)
    except Exception as e:
        print(f'::warning::Lauf abgebrochen, alter Stand bleibt: {type(e).__name__}: {e}')
        _ausgabe('commit', 'false')
        return 0
    print(json.dumps(info, ensure_ascii=False))
    commit = False
    if not args.kein_commit:
        if info['schema_ok']:
            commit = committen(args.repo, f'Spiegel: Stand {text(jetzt)}', args.push)
        else:
            print('::warning::Schemaverstoß, kein Commit')
    _ausgabe('commit', 'true' if commit else 'false')
    return 0


if __name__ == '__main__':
    sys.exit(main())
