class ScientificSpeechNormalizer {
  const ScientificSpeechNormalizer();
  String normalize(String value) {
    var text = value
      .replaceAll(RegExp(r'```[\s\S]*?```'), ' Bloc de code à consulter dans le résumé écrit. ')
      .replaceAll(RegExp(r'^\s{0,3}#{1,6}\s+', multiLine: true), '')
      .replaceAll(RegExp(r'^\s{0,3}[-*+]\s+', multiLine: true), '')
      .replaceAll(RegExp(r'^\s{0,3}>\s?', multiLine: true), '')
      .replaceAllMapped(RegExp(r'\*\*([^*\n]+)\*\*'), (m) => m.group(1)!)
      .replaceAll('`', '')
      .replaceAll('→', ' donne ')
      .replaceAll('↔', ' en équilibre avec ')
      .replaceAll('≈', ' environ ')
      .replaceAll('≠', ' différent de ')
      .replaceAll('≤', ' inférieur ou égal à ')
      .replaceAll('≥', ' supérieur ou égal à ')
      .replaceAll('°C', ' degrés Celsius ')
      .replaceAll('%', ' pour cent ')
      .replaceAll('μ', ' micro ')
      .replaceAll('Δ', ' delta ')
      .replaceAll('−', ' moins ')
      // Do not turn -5 into 5 or remove subtraction.
      .replaceAllMapped(RegExp(r'(?<=\d)\s*-\s*(?=\d)'), (_) => ' moins ')
      .replaceAllMapped(RegExp(r'(?<!\w)-\s*(?=\d)'), (_) => ' moins ');
    text = text.replaceAllMapped(RegExp(r'([0-9])²'), (m) => '${m.group(1)} au carré');
    text = text.replaceAllMapped(RegExp(r'([0-9])³'), (m) => '${m.group(1)} au cube');
    return text.replaceAll(RegExp(r'\s+'), ' ').trim();
  }
}
