/// Schwelle Stadt/Landstraße in km/h (darunter: Stadt)
const double cityMaxSpeedKmh = 50.0;

/// Schwelle Landstraße/Autobahn in km/h (ab hier: Autobahn)
const double highwayMinSpeedKmh = 100.0;

/// Suchradius in km, wenn die Geschwindigkeit unbekannt ist (= Backend-Default)
const double unknownSpeedRadiusKm = 15.0;

/// Suchradius in km bei Stadtgeschwindigkeit (auch Stillstand)
const double cityRadiusKm = 10.0;

/// Suchradius in km auf der Landstraße
const double countryRoadRadiusKm = 20.0;

/// Suchradius in km auf der Autobahn
const double highwayRadiusKm = 40.0;

/// Start-Radius der Ladestationssuche abhängig von der GPS-Geschwindigkeit.
/// Je schneller das Auto, desto weiter voraus wird gesucht.
double searchRadiusForSpeed(double? speedKmh) {
  if (speedKmh == null) return unknownSpeedRadiusKm;
  if (speedKmh < cityMaxSpeedKmh) return cityRadiusKm;
  if (speedKmh < highwayMinSpeedKmh) return countryRoadRadiusKm;
  return highwayRadiusKm;
}
