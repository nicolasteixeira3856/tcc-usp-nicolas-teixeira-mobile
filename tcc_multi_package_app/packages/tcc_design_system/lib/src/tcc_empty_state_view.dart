import 'package:flutter/material.dart';

import 'tcc_primary_button.dart';

class TccEmptyStateView extends StatelessWidget {
  const TccEmptyStateView({required this.onRetry, super.key});

  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.inventory_2_outlined, size: 40),
            const SizedBox(height: 12),
            Text(
              'Nenhum produto encontrado',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 16),
            TccPrimaryButton(
              label: 'Recarregar',
              icon: Icons.refresh,
              onPressed: onRetry,
            ),
          ],
        ),
      ),
    );
  }
}
