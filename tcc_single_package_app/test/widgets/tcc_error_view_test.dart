import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:tcc_single_package_app/widgets/tcc_error_view.dart';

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
