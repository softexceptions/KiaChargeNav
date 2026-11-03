import 'package:flutter_test/flutter_test.dart';
import 'package:kia_charge_nav/services/search_radius_formatter.dart';

void main() {
  group('formatSearchRadius', () {
    test('ganzzahlige Werte ohne Nachkommastelle', () {
      expect(formatSearchRadius(40.0), 'Suche bis 40 km');
      expect(formatSearchRadius(10.0), 'Suche bis 10 km');
      expect(formatSearchRadius(50.0), 'Suche bis 50 km');
    });

    test('Nachkommastelle mit Komma', () {
      expect(formatSearchRadius(37.5), 'Suche bis 37,5 km');
    });
  });
}
