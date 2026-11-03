class Mileage {
  /// Seit dem Stichtag gefahrene Kilometer
  final double km;

  /// Stichtag (nur das Datum ist relevant)
  final DateTime since;

  /// Aktueller Kilometerstand des Fahrzeugs
  final double odometerKm;

  /// Zeitpunkt der Messung im Fahrzeug
  final DateTime measuredAt;

  const Mileage({
    required this.km,
    required this.since,
    required this.odometerKm,
    required this.measuredAt,
  });

  factory Mileage.fromJson(Map<String, dynamic> json) => Mileage(
        km: (json['km'] as num).toDouble(),
        since: DateTime.parse(json['since'] as String),
        odometerKm: (json['odometer_km'] as num).toDouble(),
        measuredAt: DateTime.parse(json['measured_at'] as String),
      );
}
