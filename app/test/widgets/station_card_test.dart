import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:kia_charge_nav/app_theme.dart';
import 'package:kia_charge_nav/models/station.dart';
import 'package:kia_charge_nav/widgets/station_card.dart';

Station _station({double? searchRadiusKm}) => Station(
      name: 'Shell Recharge A1',
      address: 'Autobahn A1, Hamburg',
      lat: 53.55,
      lon: 9.99,
      distanceKm: 4.2,
      headingDiffDeg: 12,
      operator: 'Shell Recharge',
      searchRadiusKm: searchRadiusKm,
    );

Widget _wrap(Station s, {StationCardState state = StationCardState.sent}) => MaterialApp(
      home: Scaffold(
        body: StationCard(
          station: s,
          cardState: state,
          onDismiss: () {},
        ),
      ),
    );

void main() {
  testWidgets('zeigt den Suchradius, wenn vorhanden', (tester) async {
    await tester.pumpWidget(_wrap(_station(searchRadiusKm: 40.0)));
    final finder = find.text('Suche bis 40 km');
    expect(finder, findsOneWidget);
    expect(tester.widget<Text>(finder).style?.fontSize, 18);
  });

  testWidgets('zeigt keine Radius-Zeile ohne Wert', (tester) async {
    await tester.pumpWidget(_wrap(_station()));
    expect(find.textContaining('Suche bis'), findsNothing);
    expect(find.byIcon(Icons.radar), findsNothing);
  });

  testWidgets('simulated zeigt Testmodus-Text in Orange, ohne Häkchen', (tester) async {
    await tester.pumpWidget(_wrap(_station(), state: StationCardState.simulated));
    final finder = find.text('Testmodus – nicht gesendet');
    expect(finder, findsOneWidget);
    final style = tester.widget<Text>(finder).style;
    expect(style?.fontSize, 18);
    expect(style?.color, AppTheme.testMode);
    expect(find.textContaining('✓'), findsNothing);
    final icon = tester.widget<Icon>(find.byIcon(Icons.science));
    expect(icon.size, 18);
    expect(icon.color, AppTheme.testMode);
  });

  testWidgets('simulated zeigt NICHT „An Kia gesendet“', (tester) async {
    await tester.pumpWidget(_wrap(_station(), state: StationCardState.simulated));
    expect(find.textContaining('An Kia gesendet'), findsNothing);
  });
}
