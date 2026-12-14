import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:tcc_single_package_app/widgets/tcc_product_card.dart';

import '../testing/product_fixtures.dart';

void main() {
  testWidgets('should render product data and handle tap', (tester) async {
    var taps = 0;

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: TccProductCard(product: tProduct, onTap: () => taps++),
        ),
      ),
    );

    await tester.tap(find.text('Phone'));

    expect(find.text('Phone'), findsOneWidget);
    expect(find.text('smartphones'), findsOneWidget);
    expect(taps, 1);
  });
}
