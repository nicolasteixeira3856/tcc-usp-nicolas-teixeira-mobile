import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:tcc_design_system/tcc_design_system.dart';

void main() {
  testWidgets('should render product data and handle tap', (tester) async {
    var taps = 0;

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: TccProductCard(
            id: 1,
            title: 'Phone',
            category: 'smartphones',
            price: 199.9,
            rating: 4.7,
            thumbnail: 'https://example.com/image.png',
            onTap: () => taps++,
          ),
        ),
      ),
    );

    await tester.tap(find.text('Phone'));

    expect(find.text('Phone'), findsOneWidget);
    expect(find.text('smartphones'), findsOneWidget);
    expect(taps, 1);
  });
}
