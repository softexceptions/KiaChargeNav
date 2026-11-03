import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:kia_charge_nav/app_theme.dart';
import 'package:kia_charge_nav/models/mileage.dart';
import 'package:kia_charge_nav/models/station.dart';
import 'package:kia_charge_nav/screens/home_screen.dart';
import 'package:kia_charge_nav/services/backend_service.dart';
import 'package:kia_charge_nav/services/location_service.dart';
import 'package:kia_charge_nav/services/speech_service.dart';

class _MockBackend extends Mock implements BackendService {}

class _MockLocation extends Mock implements LocationService {}

class _MockSpeech extends Mock implements SpeechService {}

const _station = Station(
  name: 'Shell',
  address: 'A1',
  lat: 53.55,
  lon: 9.99,
  distanceKm: 4.2,
  headingDiffDeg: 12,
  operator: 'Shell',
);

void main() {
  late _MockBackend backend;
  late _MockLocation location;
  late _MockSpeech speech;

  setUpAll(() => registerFallbackValue(_station));

  setUp(() {
    SharedPreferences.setMockInitialValues({});
    backend = _MockBackend();
    location = _MockLocation();
    speech = _MockSpeech();
    when(() => speech.cancel()).thenAnswer((_) async {});
    when(() => backend.getMileage()).thenAnswer((_) async => Mileage(
          km: 1,
          since: DateTime(2025, 12, 26),
          odometerKm: 2,
          measuredAt: DateTime(2026, 11, 3),
        ));
    when(() => backend.sendToKia(any())).thenAnswer((_) async {});
  });

  Future<void> expectRadius(WidgetTester tester, double? speedKmh, double expected) async {
    // Breiter als ein Handy: die Test-Schrift (Ahem) ist breiter als echte Schrift,
    // sonst läuft die Stationskarte über.
    tester.view.physicalSize = const Size(1800, 2400);
    tester.view.devicePixelRatio = 3.0;
    addTearDown(tester.view.reset);
    when(() => location.getPosition()).thenAnswer(
        (_) async => (lat: 53.5, lon: 9.9, heading: 90.0, speedKmh: speedKmh));
    when(() => backend.findStation(
          lat: any(named: 'lat'),
          lon: any(named: 'lon'),
          heading: any(named: 'heading'),
          network: any(named: 'network'),
          radiusKm: any(named: 'radiusKm'),
        )).thenAnswer((_) async => _station);

    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.dark,
      home: HomeScreen(backendService: backend, locationService: location, speechService: speech),
    ));
    await tester.pump();

    // Chip „Shell“ antippen (Netzwerk-Schlüssel 'shell')
    await tester.tap(find.textContaining('Shell').first);
    await tester.pump();
    await tester.pump(const Duration(seconds: 5)); // Auto-Dismiss-Timer abwarten

    verify(() => backend.findStation(
          lat: 53.5,
          lon: 9.9,
          heading: 90.0,
          network: any(named: 'network'),
          radiusKm: expected,
        )).called(1);
  }

  testWidgets('130 km/h → radiusKm 40', (tester) => expectRadius(tester, 130, 40));
  testWidgets('70 km/h → radiusKm 20', (tester) => expectRadius(tester, 70, 20));
  testWidgets('30 km/h → radiusKm 10', (tester) => expectRadius(tester, 30, 10));
  testWidgets('unbekannte Geschwindigkeit → radiusKm 15', (tester) => expectRadius(tester, null, 15));
}
