import 'package:flutter_test/flutter_test.dart';
import 'package:kia_charge_nav/services/network_matcher.dart';

void main() {
  group('NetworkMatcher.match', () {
    test('erkennt exakte Keywords', () {
      expect(NetworkMatcher.match('shell'), 'shell');
      expect(NetworkMatcher.match('ionity'), 'ionity');
      expect(NetworkMatcher.match('enbw'), 'enbw');
      expect(NetworkMatcher.match('aral'), 'aral');
      expect(NetworkMatcher.match('tesla'), 'tesla');
    });

    test('erkennt Keywords mit führenden/nachfolgenden Leerzeichen', () {
      expect(NetworkMatcher.match('  shell  '), 'shell');
      expect(NetworkMatcher.match('\tionity\n'), 'ionity');
    });

    test('ist case-insensitiv', () {
      expect(NetworkMatcher.match('SHELL'), 'shell');
      expect(NetworkMatcher.match('Ionity'), 'ionity');
      expect(NetworkMatcher.match('EnBW'), 'enbw');
    });

    test('erkennt Netzwerk als Teil eines längeren Satzes', () {
      expect(NetworkMatcher.match('fahre zur shell station'), 'shell');
      expect(NetworkMatcher.match('nächste ionity bitte'), 'ionity');
    });

    test('erkennt mehrteilige Netzwerknamen', () {
      expect(NetworkMatcher.match('ewe go'), 'ewe');
      expect(NetworkMatcher.match('tesla supercharger'), 'tesla');
    });

    test('erkennt Electra in beiden Schreibweisen der Spracherkennung', () {
      expect(NetworkMatcher.match('electra'), 'electra');
      expect(NetworkMatcher.match('Elektra'), 'electra');
      expect(NetworkMatcher.match('nächste Elektra Ladestation'), 'electra');
    });

    test('Electra kollidiert nicht mit anderen Netzwerken', () {
      // Keine vorhandene Regel ist Teilstring von „electra“/„elektra“ und umgekehrt.
      expect(NetworkMatcher.match('elektra'), isNot('mer'));
      expect(NetworkMatcher.match('elektrische ladesäule'), isNull);
      expect(NetworkMatcher.match('shell'), 'shell');
      expect(NetworkMatcher.match('ewe go'), 'ewe');
    });

    test('REWE wird nicht mehr erkannt (keine Ladestationen in den Datenquellen)', () {
      expect(NetworkMatcher.match('rewe'), isNull);
      expect(NetworkMatcher.match('zur REWE-Ladesäule'), isNull);
    });

    test('Stichwort zählt nur am Wortanfang', () {
      // „rewe“ enthält „ewe“ — darf aber nicht als EWE erkannt werden.
      expect(NetworkMatcher.match('rewe'), isNull);
      expect(NetworkMatcher.match('zur EWE-Ladesäule'), 'ewe');
      expect(NetworkMatcher.match('ladesäule von ionity'), 'ionity');
    });

    test('gibt null zurück wenn kein Netzwerk erkannt', () {
      expect(NetworkMatcher.match('guten morgen'), isNull);
      expect(NetworkMatcher.match(''), isNull);
      expect(NetworkMatcher.match('starbucks'), isNull);
    });
  });
}
