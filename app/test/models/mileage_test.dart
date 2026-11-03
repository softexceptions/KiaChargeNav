import 'package:flutter_test/flutter_test.dart';
import 'package:kia_charge_nav/models/mileage.dart';

void main() {
  group('Mileage.fromJson', () {
    test('parst alle Felder des Backend-Vertrags', () {
      final m = Mileage.fromJson({
        'km': 15034.5,
        'since': '2025-12-26',
        'odometer_km': 41575.5,
        'measured_at': '2026-11-03T21:35:38+01:00',
      });

      expect(m.km, 15034.5);
      expect(m.since, DateTime(2025, 12, 26));
      expect(m.odometerKm, 41575.5);
      expect(m.measuredAt.toUtc(), DateTime.utc(2026, 11, 3, 20, 35, 38));
    });

    test('akzeptiert ganzzahlige Zahlen (int statt double)', () {
      final m = Mileage.fromJson({
        'km': 100,
        'since': '2025-12-26',
        'odometer_km': 200,
        'measured_at': '2026-11-03T21:35:38+01:00',
      });
      expect(m.km, 100.0);
      expect(m.odometerKm, 200.0);
    });

    test('wirft bei fehlendem Feld', () {
      expect(() => Mileage.fromJson({'km': 1.0}), throwsA(isA<TypeError>()));
    });
  });
}
