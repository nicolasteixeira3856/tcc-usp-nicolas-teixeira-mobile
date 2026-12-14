import 'package:flutter/material.dart';

class TccLoadingView extends StatelessWidget {
  const TccLoadingView({super.key});

  @override
  Widget build(BuildContext context) {
    return const Center(child: CircularProgressIndicator());
  }
}
