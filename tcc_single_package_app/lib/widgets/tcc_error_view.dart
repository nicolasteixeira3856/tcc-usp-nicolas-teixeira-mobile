import 'package:flutter/material.dart';

import 'tcc_primary_button.dart';

class TccErrorView extends StatelessWidget {
  const TccErrorView({
    required this.title,
    required this.onRetry,
    super.key,
    this.message,
    this.retryLabel = 'Tentar novamente',
    this.retryIcon = Icons.refresh,
  });

  final String title;
  final String? message;
  final VoidCallback onRetry;
  final String retryLabel;
  final IconData retryIcon;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;

    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.error_outline, size: 40),
            const SizedBox(height: 12),
            Text(
              title,
              style: textTheme.titleMedium,
              textAlign: TextAlign.center,
            ),
            if (message != null) ...[
              const SizedBox(height: 8),
              Text(message!, textAlign: TextAlign.center),
            ],
            const SizedBox(height: 16),
            TccPrimaryButton(
              label: retryLabel,
              icon: retryIcon,
              onPressed: onRetry,
            ),
          ],
        ),
      ),
    );
  }
}
