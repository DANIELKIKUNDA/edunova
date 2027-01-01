// Flutter substitutes these tokens in a release build. EduNova owns the
// service worker registration in index.html, not Flutter's retired worker.
{{flutter_js}}
{{flutter_build_config}}
// One officially supported engine variant avoids two large engine downloads.
_flutter.loader.load({config: {canvasKitVariant: 'full'}});
