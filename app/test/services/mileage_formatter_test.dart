import 'package:flutter_test/flutter_test.dart';
import 'package:kia_charge_nav/models/mileage.dart';
import 'package:kia_charge_nav/services/mileage_formatter.dart';

Mileage _m(double km, [DateTime? since]) => Mileage(
      km: km,
      since: since ?? DateTime(2025, 12, 26),
      odometerKm: 0,
      measuredAt: DateTime(2026, 11, 3),
    );

void main() {
  group('formatMileage', () {
    test('rundet und setzt Tausenderpunkt und Datum', () {
      expect(formatMileage(_m(15034.5)), '15.035 km seit 26.12.2025');
    });

    test('0 km', () {
      expect(formatMileage(_m(0)), '0 km seit 26.12.2025');
    });

    test('unter 1000 km ohne Tausenderpunkt', () {
      expect(formatMileage(_m(999.4)), '999 km seit 26.12.2025');
    });

    test('genau 1000 km', () {
      expect(formatMileage(_m(1000)), '1.000 km seit 26.12.2025');
    });

    test('ab 1.000.000 km mit zwei Tausenderpunkten', () {
      expect(formatMileage(_m(1234567.4)), '1.234.567 km seit 26.12.2025');
    });

    test('Datum wird mit führenden Nullen formatiert', () {
      expect(formatMileage(_m(5, DateTime(2026, 1, 5))), '5 km seit 05.01.2026');
    });
  });

  test('Platzhalter für Laden/Fehler', () {
    expect(mileagePlaceholder, '– km');
  });
}
