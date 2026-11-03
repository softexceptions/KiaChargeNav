/// Formatiert z. B. "Suche bis 40 km" bzw. "Suche bis 37,5 km".
/// Ganzzahlige Werte ohne Nachkommastelle, sonst eine mit Komma.
String formatSearchRadius(double km) {
  final value = km == km.roundToDouble()
      ? km.round().toString()
      : km.toStringAsFixed(1).replaceAll('.', ',');
  return 'Suche bis $value km';
}
