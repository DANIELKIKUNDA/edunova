import 'dart:io';

import 'package:flutter/material.dart';
import 'package:pdfrx/pdfrx.dart';

import '../../../content/domain/personal_document.dart';
import '../../application/detect_sections.dart';

class LocalDocumentSurface extends StatefulWidget {
  const LocalDocumentSurface({
    super.key,
    required this.document,
    required this.initialPage,
    required this.onPageChanged,
    required this.jumpToPage,
    this.onSections,
  });
  final PersonalDocument document;
  final int initialPage;
  final void Function(int page, int totalPages) onPageChanged;

  /// Set to a page number to move the reader there.
  final ValueNotifier<int?> jumpToPage;

  /// Called once per opening with the chapters of a PDF, possibly none.
  final void Function(List<SectionSpan> sections)? onSections;

  @override
  State<LocalDocumentSurface> createState() => _LocalDocumentSurfaceState();
}

class _LocalDocumentSurfaceState extends State<LocalDocumentSurface> {
  // Enough for a thick course; beyond it, reading stays smooth.
  static const _scannedPages = 600;
  final _controller = PdfViewerController();
  int _pageCount = 0;

  @override
  void initState() {
    super.initState();
    widget.jumpToPage.addListener(_jump);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted && widget.document.isImage) widget.onPageChanged(1, 1);
    });
  }

  @override
  void dispose() {
    widget.jumpToPage.removeListener(_jump);
    super.dispose();
  }

  void _jump() {
    final page = widget.jumpToPage.value;
    if (page == null || !_controller.isReady) return;
    _controller.goToPage(pageNumber: page);
    widget.jumpToPage.value = null;
  }

  Future<void> _readSections(PdfDocument document) async {
    final report = widget.onSections;
    if (report == null) return;
    try {
      var headings = <Heading>[];
      void walk(List<PdfOutlineNode> nodes, int level) {
        for (final node in nodes) {
          final page = node.dest?.pageNumber;
          if (page != null && node.title.trim().isNotEmpty) headings.add(Heading(node.title.trim(), page, level));
          walk(node.children, level + 1);
        }
      }

      walk(await document.loadOutline(), 1);
      if (headings.isEmpty) {
        final texts = <String>[];
        for (final page in document.pages.take(_scannedPages)) {
          if (!mounted) return;
          texts.add((await page.loadStructuredText()).fullText);
        }
        headings = headingsFromPages(texts);
      }
      if (mounted) report(spansOf(headings, document.pages.length));
    } catch (_) {
      // A PDF whose text cannot be read is still readable on screen.
    }
  }

  @override
  Widget build(BuildContext context) {
    if (widget.document.isImage) {
      return InteractiveViewer(
        minScale: .8,
        maxScale: 5,
        child: Center(child: Image.file(File(widget.document.localUri), fit: BoxFit.contain, errorBuilder: (_, __, ___) => const _ReadError())),
      );
    }
    if (widget.document.mimeType == 'application/pdf') {
      return PdfViewer.file(
        widget.document.localUri,
        controller: _controller,
        initialPageNumber: widget.initialPage,
        params: PdfViewerParams(
          onViewerReady: (document, controller) {
            _pageCount = document.pages.length;
            widget.onPageChanged(controller.pageNumber ?? widget.initialPage, _pageCount);
            _readSections(document);
          },
          onPageChanged: (page) {
            if (page != null && _pageCount > 0) widget.onPageChanged(page, _pageCount);
          },
        ),
      );
    }
    return const _ReadError();
  }
}

class _ReadError extends StatelessWidget {
  const _ReadError();
  @override
  Widget build(BuildContext context) => const Center(child: Padding(
    padding: EdgeInsets.all(28),
    child: Text('Ce document ne peut pas être affiché sur cet appareil.', textAlign: TextAlign.center),
  ));
}
