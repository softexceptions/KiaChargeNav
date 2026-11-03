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
        (_) async => (lat: 53.5, lon: 9.9, heading: 90.0, speedKmh: 100.0));
    when(() => backend.findStation(
          lat: any(named: 'lat'),
          lon: any(named: 'lon'),
          heading: any(named: 'heading'),
          network: any(named: 'network'),
          radiusKm: any(named: 'radiusKm'),
        )).thenAnswer((_) async => _station);
  });

  Future<void> startFlow(WidgetTester tester, bool dryRun) async {
    SharedPreferences.setMockInitialValues({'dry_run': dryRun});
    // Breiter als ein Handy: die Test-Schrift (Ahem) ist breiter als echte Schrift,
    // sonst läuft die Stationskarte über.
    tester.view.physicalSize = const Size(1800, 2400);
    tester.view.devicePixelRatio = 3.0;
    addTearDown(tester.view.reset);

    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.dark,
      home: HomeScreen(backendService: backend, locationService: location, speechService: speech),
    ));
    await tester.pump();

    await tester.tap(find.textContaining('Shell').first);
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 100));
  }

  testWidgets('Test-Modus: sendet nicht und zeigt Testmodus-Text', (tester) async {
    await startFlow(tester, true);

    verifyNever(() => backend.sendToKia(any()));
    expect(find.text('Testmodus – nicht gesendet'), findsOneWidget);
    expect(find.textContaining('An Kia gesendet'), findsNothing);

    await tester.pump(const Duration(seconds: 5)); // Auto-Dismiss abwarten
    expect(find.text('Testmodus – nicht gesendet'), findsNothing);
  });

  testWidgets('Live-Modus: sendet genau einmal und zeigt „An Kia gesendet“', (tester) async {
    await startFlow(tester, false);

    verify(() => backend.sendToKia(any())).called(1);
    expect(find.textContaining('An Kia gesendet'), findsOneWidget);
    expect(find.textContaining('Testmodus'), findsNothing);

    await tester.pump(const Duration(seconds: 5)); // Auto-Dismiss abwarten
  });
}
