/// « 31/12/2026 à 08:23 », on the clock of the person reading.
String readableMoment(Object? value) {
  final moment = DateTime.tryParse('$value')?.toLocal();
  if (moment == null) return '—';
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(moment.day)}/${two(moment.month)}/${moment.year} '
      'à ${two(moment.hour)}:${two(moment.minute)}';
}

/// « 31/12/2026 ».
String readableDay(Object? value) {
  final day = DateTime.tryParse('$value');
  if (day == null) return '—';
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(day.day)}/${two(day.month)}/${day.year}';
}
