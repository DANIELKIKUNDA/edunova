/// Chapters found without any AI: from the PDF's own bookmarks, or else from
/// the headings written in its pages.
library;

class Heading {
  const Heading(this.title, this.page, this.level);
  final String title;
  final int page;
  final int level;
}

class SectionSpan {
  const SectionSpan(this.title, this.level, this.startPage, this.endPage);
  final String title;
  final int level;
  final int startPage;
  final int endPage;
}

final _named = RegExp(r'^(chapitre|partie|module|leçon|lecon)\s+([0-9]+|[ivxl]+|premier|première)\b', caseSensitive: false);
final _roman = RegExp(r'^[IVX]{1,5}\s*[.)\-–:]\s+[A-ZÀ-Ý]');
final _numbered = RegExp(r'^[0-9]{1,2}(\.[0-9]{1,2}){1,2}\.?\s+[A-ZÀ-Ý]');
const _maxTitle = 90;
// A page listing this many headings is a table of contents, not a chapter.
const _contentsPage = 5;

int? _levelOf(String line) {
  if (line.length > _maxTitle || line.contains('....')) return null;
  if (_named.hasMatch(line)) return 1;
  if (_roman.hasMatch(line)) return 2;
  if (_numbered.hasMatch(line)) return 3;
  return null;
}

/// [pages] holds the text of each page, in order.
List<Heading> headingsFromPages(List<String> pages) {
  final found = <Heading>[];
  final seen = <String>{};
  for (var i = 0; i < pages.length; i++) {
    final onPage = <Heading>[];
    for (final raw in pages[i].split('\n')) {
      final line = raw.trim().replaceAll(RegExp(r'\s+'), ' ');
      final level = _levelOf(line);
      if (level != null) onPage.add(Heading(line, i + 1, level));
    }
    if (onPage.length >= _contentsPage) continue;
    // A running header repeats the same title on every page: keep the first.
    found.addAll(onPage.where((heading) => seen.add(heading.title.toLowerCase())));
  }
  return found;
}

/// Each heading runs until the next one of the same or a higher level.
List<SectionSpan> spansOf(List<Heading> headings, int pageCount) => [
      for (var i = 0; i < headings.length; i++)
        SectionSpan(headings[i].title, headings[i].level, headings[i].page, _endOf(headings, i, pageCount)),
    ];

int _endOf(List<Heading> headings, int index, int pageCount) {
  final current = headings[index];
  for (final next in headings.skip(index + 1)) {
    if (next.level <= current.level) return next.page > current.page ? next.page - 1 : current.page;
  }
  return pageCount < current.page ? current.page : pageCount;
}
