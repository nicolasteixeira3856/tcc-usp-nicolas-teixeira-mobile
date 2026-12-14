import 'package:tcc_single_package_app/utils/tcc_benchmark_session.dart';
import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:tcc_single_package_app/di/injection.dart';
import 'package:tcc_single_package_app/router.dart';
import 'package:tcc_single_package_app/utils/tcc_http_client.dart';
import 'package:tcc_single_package_app/utils/tcc_navigation_benchmark.dart';

void main() {
  late _TccHttpClientFake httpClient;

  setUp(() async {
    TccBenchmarkSession.begin('unit_router');
    await getIt.reset();
    await configureDependencies();
    httpClient = _TccHttpClientFake();
    await getIt.unregister<TccHttpClient>();
    getIt.registerSingleton<TccHttpClient>(httpClient);
  });

  tearDown(() async {
    await getIt.reset();
  });

  Future<GoRouter> mountRouter(
    WidgetTester tester, {
    String location = '/',
  }) async {
    final router = createRouter();
    router.go(location);
    addTearDown(() async {
      await tester.pumpWidget(const SizedBox.shrink());
      router.dispose();
    });
    await tester.pumpWidget(MaterialApp.router(routerConfig: router));
    await tester.pumpAndSettle();
    return router;
  }

  for (final id in ['not-a-number', '1.5']) {
    testWidgets(
      'should reject nonnumeric id $id without fetching and recover to catalog',
      (tester) async {
        final router = await mountRouter(tester, location: '/products/$id');

        expect(find.text('Produto invalido'), findsOneWidget);
        expect(find.text('Voltar ao catalogo'), findsOneWidget);
        expect(httpClient.requests, isEmpty);
        expect(router.canPop(), isFalse);

        await tester.tap(find.text('Voltar ao catalogo'));
        await tester.pumpAndSettle();

        expect(find.byKey(const ValueKey('product-list')), findsOneWidget);
        expect(httpClient.requests, ['/products']);
        expect(router.canPop(), isFalse);
        expect(tester.takeException(), isNull);
      },
    );
  }

  for (final systemBack in [false, true]) {
    final action = systemBack ? 'system back' : 'app bar back';

    testWidgets('should recover an invalid direct route with $action', (
      tester,
    ) async {
      final router = await mountRouter(tester, location: '/products/invalid');

      expect(router.canPop(), isFalse);
      await _goBack(tester, systemBack: systemBack);

      expect(find.byKey(const ValueKey('product-list')), findsOneWidget);
      expect(httpClient.requests, ['/products']);
      expect(router.canPop(), isFalse);
      expect(tester.takeException(), isNull);
    });

    testWidgets('should preserve catalog state after details and $action', (
      tester,
    ) async {
      final router = await mountRouter(tester);

      await tester.tap(find.text('Phone'));
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('product-details')), findsOneWidget);
      expect(router.canPop(), isTrue);
      expect(httpClient.requests, ['/products', '/products/1']);

      await _goBack(tester, systemBack: systemBack);

      expect(find.byKey(const ValueKey('product-list')), findsOneWidget);
      expect(httpClient.requests, ['/products', '/products/1']);
      expect(router.canPop(), isFalse);
      expect(tester.takeException(), isNull);
    });

    testWidgets(
      'should return a direct successful detail to catalog with $action',
      (tester) async {
        final router = await mountRouter(tester, location: '/products/1');

        expect(find.byKey(const ValueKey('product-details')), findsOneWidget);
        expect(router.canPop(), isFalse);

        await _goBack(tester, systemBack: systemBack);

        expect(find.byKey(const ValueKey('product-list')), findsOneWidget);
        expect(httpClient.requests, ['/products/1', '/products']);
        expect(router.canPop(), isFalse);
        expect(tester.takeException(), isNull);
      },
    );

    testWidgets(
      'should retry a missing direct detail and recover with $action',
      (tester) async {
        final router = await mountRouter(tester, location: '/products/999');

        expect(
          find.text('Nao foi possivel carregar o produto'),
          findsOneWidget,
        );
        expect(router.canPop(), isFalse);

        await tester.tap(find.text('Tentar novamente'));
        await tester.pumpAndSettle();

        expect(httpClient.requests, ['/products/999', '/products/999']);
        expect(
          find.text('Nao foi possivel carregar o produto'),
          findsOneWidget,
        );

        await _goBack(tester, systemBack: systemBack);

        expect(find.byKey(const ValueKey('product-list')), findsOneWidget);
        expect(httpClient.requests, [
          '/products/999',
          '/products/999',
          '/products',
        ]);
        expect(router.canPop(), isFalse);
        expect(tester.takeException(), isNull);
      },
    );
  }

  testWidgets('should pop an invalid pushed route to the existing catalog', (
    tester,
  ) async {
    final router = await mountRouter(tester);

    unawaited(
      router.pushNamed(
        TccRoutes.productDetails,
        pathParameters: {'id': 'invalid'},
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Produto invalido'), findsOneWidget);
    expect(router.canPop(), isTrue);
    expect(httpClient.requests, ['/products']);

    await _goBack(tester, systemBack: false);

    expect(find.byKey(const ValueKey('product-list')), findsOneWidget);
    expect(httpClient.requests, ['/products']);
    expect(router.canPop(), isFalse);
    expect(tester.takeException(), isNull);
  });

  testWidgets('should navigate again after returning from a failed detail', (
    tester,
  ) async {
    final router = await mountRouter(tester);
    httpClient.detailsStatusCode = 404;

    await tester.tap(find.text('Phone'));
    await tester.pumpAndSettle();

    expect(find.text('Nao foi possivel carregar o produto'), findsOneWidget);
    expect(router.canPop(), isTrue);

    await _goBack(tester, systemBack: false);
    httpClient.detailsStatusCode = 200;
    await tester.tap(find.text('Phone'));
    await tester.pumpAndSettle();

    expect(find.byKey(const ValueKey('product-details')), findsOneWidget);
    expect(router.canPop(), isTrue);
    expect(httpClient.requests, ['/products', '/products/1', '/products/1']);
    expect(tester.takeException(), isNull);
  });

  testWidgets(
    'should preserve the navigation marker boundary before the detail response',
    (tester) async {
      await mountRouter(tester);
      httpClient.pendingDetails = Completer<TccHttpResponse>();
      httpClient.events.clear();

      await runZoned(
        () async {
          await tester.tap(find.text('Phone'));
          await tester.pump();
          await tester.pump();
        },
        zoneSpecification: ZoneSpecification(
          print: (self, parent, zone, line) {
            if (line.startsWith(TccNavigationBenchmark.marker) &&
                line.contains('"event":"navigation_complete"')) {
              httpClient.events.add(line);
            } else {
              parent.print(zone, line);
            }
          },
        ),
      );

      expect(find.byKey(const ValueKey('product-details')), findsNothing);
      expect(httpClient.requests, ['/products', '/products/1']);
      final markers = httpClient.events
          .where(
            (event) =>
                event.startsWith(TccNavigationBenchmark.marker) &&
                event.contains('"event":"navigation_complete"'),
          )
          .toList();
      if (TccNavigationBenchmark.enabled) {
        expect(markers, hasLength(1));
        final event = jsonDecode(
          markers.single.substring(TccNavigationBenchmark.marker.length),
        );
        expect(event['product_id'], 1);
        expect(event['boundary'], 'details_loading_post_frame_callback');
        expect(event.containsKey('data_preloaded'), isFalse);
        expect(
          httpClient.events.indexOf(markers.single),
          lessThan(httpClient.events.indexOf('http:/products/1')),
        );
        expect(TccNavigationBenchmark.completeFirstFrame(productId: 1), isNull);
      } else {
        expect(markers, isEmpty);
      }

      httpClient.pendingDetails!.complete(_TccHttpClientFake.productResponse);
      await tester.pumpAndSettle();

      expect(find.byKey(const ValueKey('product-details')), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );
}

Future<void> _goBack(WidgetTester tester, {required bool systemBack}) async {
  if (systemBack) {
    await tester.binding.handlePopRoute();
  } else {
    await tester.tap(find.byType(BackButton));
  }
  await tester.pumpAndSettle();
}

class _TccHttpClientFake implements TccHttpClient {
  final requests = <String>[];
  final events = <String>[];
  int detailsStatusCode = 200;
  Completer<TccHttpResponse>? pendingDetails;

  static const product = {
    'id': 1,
    'title': 'Phone',
    'description': 'A simple phone',
    'category': 'smartphones',
    'price': 199.9,
    'rating': 4.7,
    'stock': 12,
    'brand': 'Tcc Brand',
    'thumbnail': 'https://example.invalid/product.png',
  };

  static TccHttpResponse get productResponse =>
      TccHttpResponse(statusCode: 200, body: jsonEncode(product));

  @override
  Future<TccHttpResponse> get(String path) async {
    requests.add(path);
    events.add('http:$path');
    if (path == '/products') {
      return TccHttpResponse(
        statusCode: 200,
        body: jsonEncode({
          'products': [product],
          'total': 1,
          'skip': 0,
          'limit': 30,
        }),
      );
    }
    if (path == '/products/1' && detailsStatusCode == 200) {
      return pendingDetails?.future ?? Future.value(productResponse);
    }
    return const TccHttpResponse(
      statusCode: 404,
      body: '{"message":"Product not found"}',
    );
  }
}
