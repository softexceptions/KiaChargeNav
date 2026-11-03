import '../models/mileage.dart';

/// Anzeige während des Ladens und bei jedem Fehler
const mileagePlaceholder = '– km';

/// Formatiert z. B. "15.035 km seit 26.12.2025" (ohne intl).
String formatMileage(Mileage mileage) {
  final since = mileage.since;
  final date = '${_two(since.day)}.${_two(since.month)}.${since.year}';
  return '${_thousands(mileage.km.round())} km seit $date';
}

String _two(int n) => n.toString().padLeft(2, '0');

// Deutscher Tausenderpunkt: 1234567 → "1.234.567"
String _thousands(int n) {
  final digits = n.abs().toString();
  final buf = StringBuffer(n < 0 ? '-' : '');
  for (var i = 0; i < digits.length; i++) {
    if (i > 0 && (digits.length - i) % 3 == 0) buf.write('.');
    buf.write(digits[i]);
  }
  return buf.toString();
}
