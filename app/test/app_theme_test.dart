import 'package:flutter_test/flutter_test.dart';
import 'package:kia_charge_nav/app_theme.dart';

void main() {
  group('AppTheme Netzwerk-Maps', () {
    test('Electra hat Anzeigename und eigene Farbe', () {
      expect(AppTheme.networkLabels['electra'], 'Electra');
      expect(AppTheme.networkColors['electra'], isNotNull);
    });

    test('Electra-Farbe unterscheidet sich von allen anderen Netzwerkfarben', () {
      final electra = AppTheme.networkColors['electra'];
      final andere = AppTheme.networkColors.entries
          .where((e) => e.key != 'electra')
          .map((e) => e.value);
      expect(andere, isNot(contains(electra)));
      expect(electra, isNot(AppTheme.accent));
    });

    test('REWE ist entfernt', () {
      expect(AppTheme.networkLabels.containsKey('rewe'), isFalse);
      expect(AppTheme.networkColors.containsKey('rewe'), isFalse);
    });

    test('jedes Netzwerk mit Farbe hat auch einen Anzeigenamen', () {
      expect(AppTheme.networkLabels.keys.toSet(),
          AppTheme.networkColors.keys.toSet());
    });
  });
}
