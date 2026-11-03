import 'package:flutter_test/flutter_test.dart';
import 'package:kia_charge_nav/services/search_radius.dart';

void main() {
  group('searchRadiusForSpeed', () {
    test('unbekannte Geschwindigkeit (null) → Standardradius 15 km', () {
      expect(searchRadiusForSpeed(null), 15.0);
    });

    test('Stillstand (0 km/h) → Stadt 10 km', () {
      expect(searchRadiusForSpeed(0), 10.0);
    });

    test('knapp unter 50 km/h → Stadt 10 km', () {
      expect(searchRadiusForSpeed(49.9), 10.0);
    });

    test('exakt 50 km/h → Landstraße 20 km', () {
      expect(searchRadiusForSpeed(50), 20.0);
    });

    test('knapp unter 100 km/h → Landstraße 20 km', () {
      expect(searchRadiusForSpeed(99.9), 20.0);
    });

    test('exakt 100 km/h → Autobahn 40 km', () {
      expect(searchRadiusForSpeed(100), 40.0);
    });

    test('130 km/h → Autobahn 40 km', () {
      expect(searchRadiusForSpeed(130), 40.0);
    });
  });
}
