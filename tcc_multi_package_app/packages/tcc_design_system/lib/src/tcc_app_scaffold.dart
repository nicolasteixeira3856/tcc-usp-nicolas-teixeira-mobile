import 'package:flutter/material.dart';

class TccAppScaffold extends StatelessWidget {
  const TccAppScaffold({
    required this.title,
    required this.body,
    super.key,
    this.canPop = false,
    this.onBack,
  });

  final String title;
  final Widget body;
  final bool canPop;
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final scaffold = Scaffold(
      appBar: AppBar(
        leading: canPop ? BackButton(onPressed: onBack) : null,
        title: Text(title),
      ),
      body: body,
    );

    if (onBack == null) {
      return scaffold;
    }

    return PopScope<Object?>(
      canPop: ModalRoute.of(context)?.canPop ?? false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) {
          onBack!();
        }
      },
      child: scaffold,
    );
  }
}
