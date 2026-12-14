import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:tcc_design_system/tcc_design_system.dart';

void main() {
  testWidgets('should render retry button when request fails', (tester) async {
    var retries = 0;

    await tester.pumpWidget(
      MaterialApp(
        home: TccErrorView(
          title: 'Falha',
          message: 'Erro',
          onRetry: () => retries++,
        ),
      ),
    );

    await tester.tap(find.text('Tentar novamente'));

    expect(find.text('Falha'), findsOneWidget);
    expect(retries, 1);
  });
}
