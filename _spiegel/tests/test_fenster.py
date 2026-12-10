"""Zeitfenster: Rennwochenende voller Lauf, sonst einmal am Tag, dazwischen Pause."""

import datetime
import unittest

import hilfe
import lauf


def _t(text):
    return datetime.datetime.strptime(text, '%Y-%m-%dT%H:%M').replace(tzinfo=datetime.timezone.utc)


class Fenster(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kalender = hilfe.gebaut(2026)['kalender'] + hilfe.gebaut(2027)['kalender']

    def _modus(self, text):
        return lauf.fenster(self.kalender, _t(text))

    def test_rennwochenende_ab_eine_stunde_vor_quali(self):
        self.assertEqual(self._modus('2026-03-07T04:00'), 'rennwochenende')
        self.assertEqual(self._modus('2026-03-07T03:59'), 'pause')

    def test_rennwochenende_bis_renntag_plus_drei_tage(self):
        self.assertEqual(self._modus('2026-03-11T23:59'), 'rennwochenende')
        self.assertEqual(self._modus('2026-03-12T00:00'), 'pause')

    def test_alltag_einmal_am_tag(self):
        self.assertEqual(self._modus('2026-04-15T10:00'), 'pause')
        self.assertEqual(self._modus(f'2026-04-15T{lauf.TAGES_STUNDE:02d}:00'), 'taeglich')
        self.assertEqual(self._modus(f'2026-04-15T{lauf.TAGES_STUNDE:02d}:45'), 'taeglich')

    def test_winterpause(self):
        self.assertEqual(self._modus('2026-12-20T10:00'), 'pause')
        self.assertEqual(self._modus('2027-01-20T23:30'), 'pause')
        self.assertEqual(self._modus(f'2027-01-20T{lauf.TAGES_STUNDE:02d}:15'), 'taeglich')

    def test_sprintwochenende_beginnt_mit_der_quali(self):
        self.assertEqual(self._modus('2026-03-13T07:30'), 'pause')
        self.assertEqual(self._modus('2026-03-14T06:00'), 'rennwochenende')

    def test_samstagsrennen(self):
        self.assertEqual(self._modus('2026-09-25T12:00'), 'rennwochenende')
        self.assertEqual(self._modus('2026-09-29T23:00'), 'rennwochenende')
        self.assertEqual(self._modus('2026-11-21T03:30'), 'rennwochenende')
        self.assertEqual(self._modus('2026-11-25T22:00'), 'rennwochenende')

    def test_folgejahr_ohne_uhrzeiten(self):
        self.assertEqual(self._modus('2027-03-12T23:00'), 'rennwochenende')
        self.assertEqual(self._modus('2027-03-12T22:59'), 'pause')
        self.assertEqual(self._modus('2027-03-17T23:59'), 'rennwochenende')

    def test_ohne_kalender_immer_lauf(self):
        self.assertEqual(lauf.fenster([], _t('2026-12-20T10:00')), 'rennwochenende')


if __name__ == '__main__':
    unittest.main()
