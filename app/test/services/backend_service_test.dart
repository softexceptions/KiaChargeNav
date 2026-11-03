import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:mocktail/mocktail.dart';
import 'package:kia_charge_nav/services/backend_service.dart';
import 'package:kia_charge_nav/models/station.dart';
import 'package:kia_charge_nav/models/mileage.dart';

class _MockClient extends Mock implements http.Client {}

const _stationJson = {
  'name': 'Shell Recharge A1',
  'address': 'Autobahn A1, Hamburg',
  'lat': 53.55,
  'lon': 9.99,
  'distance_km': 4.2,
  'heading_diff_deg': 12.0,
  'operator': 'Shell Recharge',
};

void main() {
  late _MockClient mockClient;
  late BackendService sut;

  setUpAll(() {
    registerFallbackValue(Uri.parse('http://localhost'));
  });

  setUp(() {
    mockClient = _MockClient();
    sut = BackendService(
      baseUrl: 'http://localhost:8000',
      apiKey: 'test-key',
      client: mockClient,
    );
  });

  group('findStation', () {
    test('gibt Station zurück bei 200', () async {
      when(() => mockClient.post(any(), headers: any(named: 'headers'), body: any(named: 'body')))
          .thenAnswer((_) async => http.Response(jsonEncode(_stationJson), 200));

      final station = await sut.findStation(lat: 53.5, lon: 9.9, heading: 90, network: 'shell');

      expect(station.name, 'Shell Recharge A1');
      expect(station.distanceKm, 4.2);
    });

    test('sendet radius_km im Body (Default 15, explizit überschreibbar)', () async {
      when(() => mockClient.post(any(), headers: any(named: 'headers'), body: any(named: 'body')))
          .thenAnswer((_) async => http.Response(jsonEncode(_stationJson), 200));

      await sut.findStation(lat: 53.5, lon: 9.9, heading: 90, network: 'shell');
      await sut.findStation(lat: 53.5, lon: 9.9, heading: 90, network: 'shell', radiusKm: 40);

      final bodies = verify(() => mockClient.post(any(),
              headers: any(named: 'headers'), body: captureAny(named: 'body')))
          .captured
          .map((b) => jsonDecode(b as String) as Map<String, dynamic>)
          .toList();
      expect(bodies[0]['radius_km'], 15.0);
      expect(bodies[1]['radius_km'], 40.0);
    });

    test('liest search_radius_km aus der Antwort', () async {
      when(() => mockClient.post(any(), headers: any(named: 'headers'), body: any(named: 'body')))
          .thenAnswer((_) async =>
              http.Response(jsonEncode({..._stationJson, 'search_radius_km': 50.0}), 200));

      final station = await sut.findStation(lat: 53.5, lon: 9.9, heading: 90, network: 'shell');

      expect(station.name, 'Shell Recharge A1');
      expect(station.searchRadiusKm, 50.0);
    });

    test('wirft BackendException bei 404', () async {
      when(() => mockClient.post(any(), headers: any(named: 'headers'), body: any(named: 'body')))
          .thenAnswer((_) async => http.Response(
                jsonEncode({'detail': 'Keine Shell-Station gefunden'}),
                404,
              ));

      expect(
        () => sut.findStation(lat: 53.5, lon: 9.9, heading: 90, network: 'shell'),
        throwsA(isA<BackendException>().having((e) => e.statusCode, 'statusCode', 404)),
      );
    });

    test('wirft BackendException bei 5xx', () async {
      when(() => mockClient.post(any(), headers: any(named: 'headers'), body: any(named: 'body')))
          .thenAnswer((_) async => http.Response('{}', 502));

      expect(
        () => sut.findStation(lat: 53.5, lon: 9.9, heading: 90, network: 'shell'),
        throwsA(isA<BackendException>().having((e) => e.statusCode, 'statusCode', 502)),
      );
    });
  });

  group('sendToKia', () {
    const station = Station(
      name: 'Shell A1',
      address: 'A1, HH',
      lat: 53.55,
      lon: 9.99,
      distanceKm: 4.2,
      headingDiffDeg: 12.0,
      operator: 'Shell Recharge',
    );

    test('erfolgreich bei 200', () async {
      when(() => mockClient.post(any(), headers: any(named: 'headers'), body: any(named: 'body')))
          .thenAnswer((_) async => http.Response(jsonEncode({'status': 'sent'}), 200));

      await expectLater(sut.sendToKia(station), completes);
    });

    test('wirft BackendException bei Fehler', () async {
      when(() => mockClient.post(any(), headers: any(named: 'headers'), body: any(named: 'body')))
          .thenAnswer((_) async => http.Response(
                jsonEncode({'detail': 'Fahrzeug nicht erreichbar'}),
                502,
              ));

      expect(
        () => sut.sendToKia(station),
        throwsA(isA<BackendException>()),
      );
    });
  });
  group('getMileage', () {
    const mileageJson = {
      'km': 15034.5,
      'since': '2025-12-26',
      'odometer_km': 41575.5,
      'measured_at': '2026-11-03T21:35:38+01:00',
    };

    test('gibt Mileage zurück bei 200 und sendet API-Key', () async {
      when(() => mockClient.get(any(), headers: any(named: 'headers')))
          .thenAnswer((_) async => http.Response(jsonEncode(mileageJson), 200));

      final Mileage m = await sut.getMileage();

      expect(m.km, 15034.5);
      expect(m.odometerKm, 41575.5);
      final captured = verify(
        () => mockClient.get(captureAny(), headers: captureAny(named: 'headers')),
      ).captured;
      expect((captured[0] as Uri).toString(), 'http://localhost:8000/stats/mileage');
      expect((captured[1] as Map<String, String>)['X-Api-Key'], 'test-key');
    });

    test('wirft BackendException bei 502 mit detail', () async {
      when(() => mockClient.get(any(), headers: any(named: 'headers')))
          .thenAnswer((_) async => http.Response(
                jsonEncode({'detail': 'Fahrzeug nicht erreichbar'}),
                502,
              ));

      expect(
        () => sut.getMileage(),
        throwsA(isA<BackendException>()
            .having((e) => e.statusCode, 'statusCode', 502)
            .having((e) => e.message, 'message', 'Fahrzeug nicht erreichbar')),
      );
    });

    test('wirft BackendException bei 401', () async {
      when(() => mockClient.get(any(), headers: any(named: 'headers')))
          .thenAnswer((_) async => http.Response('', 401));

      expect(
        () => sut.getMileage(),
        throwsA(isA<BackendException>().having((e) => e.statusCode, 'statusCode', 401)),
      );
    });
  });
}
