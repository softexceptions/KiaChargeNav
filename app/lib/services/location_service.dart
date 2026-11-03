import 'package:geolocator/geolocator.dart';

/// [speedKmh] ist `null`, wenn die Plattform keine gültige Geschwindigkeit liefert.
typedef GpsPosition = ({double lat, double lon, double heading, double? speedKmh});

/// Rechnet geolocator-`Position.speed` (m/s) in km/h um.
/// Laut geolocator-Doku liefern Geräte ohne Messwert 0.0, iOS bei ungültigem
/// Wert einen negativen Wert → negativ/NaN/unendlich gilt als „unbekannt“ (null).
/// 0.0 lässt sich nicht von echtem Stillstand unterscheiden und bleibt 0.
double? speedMsToKmh(double speedMs) {
  if (!speedMs.isFinite || speedMs < 0) return null;
  return speedMs * 3.6;
}

class LocationException implements Exception {
  final String message;
  const LocationException(this.message);
  @override
  String toString() => message;
}

class LocationService {
  Future<GpsPosition> getPosition() async {
    final serviceEnabled = await Geolocator.isLocationServiceEnabled();
    if (!serviceEnabled) {
      throw const LocationException('GPS ist deaktiviert. Bitte GPS einschalten.');
    }

    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
      if (permission == LocationPermission.denied) {
        throw const LocationException('Standortzugriff verweigert.');
      }
    }
    if (permission == LocationPermission.deniedForever) {
      throw const LocationException(
          'Standortberechtigung dauerhaft verweigert — bitte in den App-Einstellungen aktivieren.');
    }

    try {
      final pos = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(accuracy: LocationAccuracy.high),
      );
      return (
        lat: pos.latitude,
        lon: pos.longitude,
        heading: pos.heading,
        speedKmh: speedMsToKmh(pos.speed),
      );
    } catch (_) {
      throw const LocationException('GPS-Position konnte nicht ermittelt werden.');
    }
  }
}
