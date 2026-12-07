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
  name: 'Electra Paris',
  address: 'Rue 1',
  lat: 48.87,
  lon: 2.35,
  distanceKm: 2.9,
  headingDiffDeg: 8,
  operator: 'Electra',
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
    when(() => location.getPosition()).thenAnswer(
        (_) async => (lat: 48.85, lon: 2.35, heading: 0.0, speedKmh: 30.0));
    when(() => backend.findStation(
          lat: any(named: 'lat'),
          lon: any(named: 'lon'),
          heading: any(named: 'heading'),
          network: any(named: 'network'),
          radiusKm: any(named: 'radiusKm'),
        )).thenAnswer((_) async => _station);
  });

  testWidgets('Schnellwahl-Button „Electra“ startet die Suche nach electra', (tester) async {
    // Breiter als ein Handy: die Test-Schrift (Ahem) ist breiter als echte Schrift.
    tester.view.physicalSize = const Size(1800, 2400);
    tester.view.devicePixelRatio = 3.0;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.dark,
      home: HomeScreen(backendService: backend, locationService: location, speechService: speech),
    ));
    await tester.pump();

    final chip = find.text('Electra');
    expect(chip, findsOneWidget);

    await tester.tap(chip);
    await tester.pump();
    await tester.pump(const Duration(seconds: 5)); // Auto-Dismiss-Timer abwarten

    verify(() => backend.findStation(
          lat: any(named: 'lat'),
          lon: any(named: 'lon'),
          heading: any(named: 'heading'),
          network: 'electra',
          radiusKm: any(named: 'radiusKm'),
        )).called(1);
  });
}
