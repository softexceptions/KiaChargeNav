import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:kia_charge_nav/app_theme.dart';
import 'package:kia_charge_nav/models/mileage.dart';
import 'package:kia_charge_nav/screens/home_screen.dart';
import 'package:kia_charge_nav/services/backend_service.dart';
import 'package:kia_charge_nav/services/location_service.dart';
import 'package:kia_charge_nav/services/speech_service.dart';

class _MockBackend extends Mock implements BackendService {}

class _MockLocation extends Mock implements LocationService {}

class _MockSpeech extends Mock implements SpeechService {}

final _mileage = Mileage(
  km: 15034.5,
  since: DateTime(2025, 12, 26),
  odometerKm: 41575.5,
  measuredAt: DateTime(2026, 11, 3, 21, 35),
);

void main() {
  late _MockBackend backend;
  late _MockSpeech speech;

  setUp(() {
    SharedPreferences.setMockInitialValues({});
    backend = _MockBackend();
    speech = _MockSpeech();
    when(() => speech.cancel()).thenAnswer((_) async {});
  });

  Future<void> pumpHome(WidgetTester tester) async {
    // Handy-Format (360x800 dp) statt Standard-Testfenster 800x600
    tester.view.physicalSize = const Size(1080, 2400);
    tester.view.devicePixelRatio = 3.0;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(MaterialApp(
      theme: AppTheme.dark,
      home: HomeScreen(
        backendService: backend,
        locationService: _MockLocation(),
        speechService: speech,
      ),
    ));
  }

  testWidgets('zeigt Platzhalter beim Laden und danach den formatierten Text', (tester) async {
    final completer = Completer<Mileage>();
    when(() => backend.getMileage()).thenAnswer((_) => completer.future);

    await pumpHome(tester);
    expect(find.text('– km'), findsOneWidget);

    completer.complete(_mileage);
    await tester.pump();

    expect(find.text('15.035 km seit 26.12.2025'), findsOneWidget);
    expect(find.text('– km'), findsNothing);
  });

  testWidgets('Info-Zeile nutzt textSecondary und mindestens 18 sp', (tester) async {
    when(() => backend.getMileage()).thenAnswer((_) async => _mileage);

    await pumpHome(tester);
    await tester.pump();

    final text = tester.widget<Text>(find.text('15.035 km seit 26.12.2025'));
    expect(text.style?.color, AppTheme.textSecondary);
    expect(text.style!.fontSize, greaterThanOrEqualTo(18));
  });

  for (final error in <String, Object>{
    'BackendException': const BackendException(502, 'Fahrzeug nicht erreichbar'),
    'Timeout': TimeoutException('zu langsam'),
    'Netzwerkfehler': Exception('offline'),
    'Parse-Fehler': const FormatException('kaputt'),
  }.entries) {
    testWidgets('zeigt bei ${error.key} Platzhalter ohne Toast', (tester) async {
      when(() => backend.getMileage()).thenAnswer((_) async => throw error.value);

      await pumpHome(tester);
      await tester.pump();

      expect(find.text('– km'), findsOneWidget);
      expect(tester.takeException(), isNull);
      expect(find.byType(SnackBar), findsNothing);
    });
  }

  testWidgets('lädt erneut beim Zurückkehren in den Vordergrund', (tester) async {
    when(() => backend.getMileage()).thenAnswer((_) async => _mileage);

    await pumpHome(tester);
    await tester.pump();
    verify(() => backend.getMileage()).called(1);

    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    verifyNever(() => backend.getMileage());
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await tester.pump();

    verify(() => backend.getMileage()).called(1);
  });

  testWidgets('kein setState nach dispose (Antwort kommt zu spät)', (tester) async {
    final completer = Completer<Mileage>();
    when(() => backend.getMileage()).thenAnswer((_) => completer.future);

    await pumpHome(tester);
    await tester.pumpWidget(const SizedBox());
    completer.complete(_mileage);
    await tester.pump();

    expect(tester.takeException(), isNull);
  });
}
