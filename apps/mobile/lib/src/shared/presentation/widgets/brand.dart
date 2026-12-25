import 'package:flutter/material.dart';

import '../../../core/theme/tokens.dart';

/// The EduNova symbol, wordmark and slogan, as on the official logo.
class BrandHeader extends StatelessWidget {
  const BrandHeader({super.key, this.size = 96, this.slogan = true});
  final double size;
  final bool slogan;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final style = TextStyle(fontSize: size * .34, fontWeight: FontWeight.w900, letterSpacing: -0.8);
    return Column(mainAxisSize: MainAxisSize.min, children: [
      Container(
        width: size,
        height: size,
        padding: EdgeInsets.all(size * .08),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(size * .28),
          boxShadow: [BoxShadow(color: EduNovaColors.primary.withValues(alpha: .16), blurRadius: 28, offset: const Offset(0, 10))],
        ),
        child: const Image(image: AssetImage('assets/branding/app_icon.png'), fit: BoxFit.contain),
      ),
      const SizedBox(height: 12),
      Text.rich(TextSpan(style: style, children: [
        TextSpan(text: 'Edu', style: TextStyle(color: dark ? Colors.white : EduNovaColors.primaryDeep)),
        const TextSpan(text: 'Nova', style: TextStyle(color: EduNovaColors.accent)),
      ])),
      if (slogan)
        Text('Apprendre aujourd’hui, construire demain',
            textAlign: TextAlign.center,
            style: TextStyle(fontSize: 13, color: Theme.of(context).colorScheme.onSurfaceVariant)),
    ]);
  }
}

/// The maker's signature, shown wherever the application is opening.
class BrandSignature extends StatelessWidget {
  const BrandSignature({super.key});

  @override
  Widget build(BuildContext context) {
    const line = SizedBox(width: 28, child: Divider(color: EduNovaColors.accent, thickness: 1.5));
    return Row(mainAxisAlignment: MainAxisAlignment.center, children: [
      line,
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: 10),
        child: Text('From Volcano Tech',
            style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, letterSpacing: 1.1, color: Theme.of(context).colorScheme.onSurfaceVariant)),
      ),
      line,
    ]);
  }
}

/// A gentle rise-and-fade when a block appears. Uses no timer.
class Appear extends StatelessWidget {
  const Appear({super.key, required this.child, this.order = 0});
  final Widget child;
  final int order;

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.of(context).disableAnimations) return child;
    final start = (order * .12).clamp(0.0, .6);
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: const Duration(milliseconds: 620),
      curve: Interval(start, 1, curve: Curves.easeOutCubic),
      builder: (context, value, inner) => Opacity(
        opacity: value,
        alwaysIncludeSemantics: true,
        child: Transform.translate(offset: Offset(0, 18 * (1 - value)), child: inner),
      ),
      child: child,
    );
  }
}
