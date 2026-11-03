import 'package:flutter_test/flutter_test.dart';
import 'package:kia_charge_nav/models/station.dart';

const _json = {
  'name': 'Shell Recharge A1',
  'address': 'Autobahn A1, Hamburg',
  'lat': 53.55,
  'lon': 9.99,
  'distance_km': 4.2,
  'heading_diff_deg': 12.0,
  'operator': 'Shell Recharge',
};

void main() {
  group('Station.fromJson search_radius_km', () {
    test('liest den Suchradius, wenn vorhanden', () {
      final s = Station.fromJson({..._json, 'search_radius_km': 40.0});
      expect(s.searchRadiusKm, 40.0);
    });

    test('akzeptiert ganzzahligen Wert (int)', () {
      final s = Station.fromJson({..._json, 'search_radius_km': 40});
      expect(s.searchRadiusKm, 40.0);
    });

    test('ergibt null, wenn das Feld fehlt (älteres Backend)', () {
      expect(Station.fromJson(_json).searchRadiusKm, isNull);
    });

    test('ergibt null bei explizitem null', () {
      final s = Station.fromJson({..._json, 'search_radius_km': null});
      expect(s.searchRadiusKm, isNull);
    });
  });
}
