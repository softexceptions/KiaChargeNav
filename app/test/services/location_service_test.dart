import 'package:flutter_test/flutter_test.dart';
import 'package:kia_charge_nav/services/location_service.dart';

void main() {
  group('speedMsToKmh', () {
    test('rechnet m/s in km/h um', () {
      expect(speedMsToKmh(10), closeTo(36.0, 1e-9));
    });

    test('0 m/s bleibt 0 km/h (Stillstand bzw. Plattform ohne Messwert)', () {
      expect(speedMsToKmh(0), 0.0);
    });

    test('negativer Wert (iOS: ungültig) → null', () {
      expect(speedMsToKmh(-1), isNull);
    });

    test('NaN und unendlich → null', () {
      expect(speedMsToKmh(double.nan), isNull);
      expect(speedMsToKmh(double.infinity), isNull);
    });
  });
}
