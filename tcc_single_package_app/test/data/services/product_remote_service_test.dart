import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:tcc_single_package_app/data/models/product_model.dart';
import 'package:tcc_single_package_app/data/services/product_remote_service.dart';
import 'package:tcc_single_package_app/utils/tcc_failure.dart';
import 'package:tcc_single_package_app/utils/tcc_http_client.dart';

import '../../testing/product_fixtures.dart';

class MockTccHttpClient extends Mock implements TccHttpClient {}

void main() {
  late TccHttpClient client;
  late ProductRemoteService service;

  setUp(() {
    client = MockTccHttpClient();
    service = ProductRemoteService(client);
  });

  group('catalog', () {
    test('should request the exact endpoint and parse the response', () async {
      when(() => client.get('/products')).thenAnswer(
        (_) async => TccHttpResponse(
          statusCode: 200,
          body: jsonEncode(productsResponseJson()),
        ),
      );
      expect(await service.fetchProducts(), tProductsResponse);
      verify(() => client.get('/products')).called(1);
      verifyNoMoreInteractions(client);
    });

    test('should preserve transport failures', () async {
      const failure = TccNetworkFailure('transport detail');
      when(() => client.get('/products')).thenThrow(failure);
      await expectLater(service.fetchProducts(), throwsA(same(failure)));
    });

    test(
      'should classify unsuccessful HTTP responses before parsing the body',
      () async {
        for (final status in [404, 500]) {
          when(() => client.get('/products')).thenAnswer(
            (_) async => TccHttpResponse(statusCode: status, body: 'not-json'),
          );
          await expectLater(
            service.fetchProducts(),
            throwsA(isA<TccNetworkFailure>()),
          );
        }
      },
    );

    test('should classify malformed JSON as a parsing failure', () async {
      when(() => client.get('/products')).thenAnswer(
        (_) async => const TccHttpResponse(statusCode: 200, body: 'not-json'),
      );
      await expectLater(
        service.fetchProducts(),
        throwsA(isA<TccParsingFailure>()),
      );
    });

    test(
      'should classify invalid payload shapes and field types as parsing failures',
      () async {
        final invalidPayloads = <Object?>[
          null,
          [],
          {...productsResponseJson(), 'products': {}},
          {
            ...productsResponseJson(),
            'products': [productJson()..remove('id')],
          },
          {
            ...productsResponseJson(),
            'products': [
              {...productJson(), 'price': 'invalid'},
            ],
          },
          productsResponseJson()..remove('total'),
        ];
        for (final payload in invalidPayloads) {
          when(() => client.get('/products')).thenAnswer(
            (_) async =>
                TccHttpResponse(statusCode: 200, body: jsonEncode(payload)),
          );
          await expectLater(
            service.fetchProducts(),
            throwsA(isA<TccParsingFailure>()),
            reason: 'payload: $payload',
          );
        }
      },
    );

    test('should preserve an empty catalog response', () async {
      when(() => client.get('/products')).thenAnswer(
        (_) async => TccHttpResponse(
          statusCode: 200,
          body: jsonEncode({
            ...productsResponseJson(),
            'products': [],
            'total': 0,
          }),
        ),
      );
      final response = await service.fetchProducts();
      expect(response.products, isEmpty);
      expect(response.total, 0);
    });
  });

  group('details', () {
    test('should request the exact endpoint and parse the response', () async {
      when(() => client.get('/products/7')).thenAnswer(
        (_) async => TccHttpResponse(
          statusCode: 200,
          body: jsonEncode({...productJson(), 'id': 7}),
        ),
      );
      expect(
        await service.fetchProductById(7),
        isA<ProductModel>().having((product) => product.id, 'id', 7),
      );
      verify(() => client.get('/products/7')).called(1);
      verifyNoMoreInteractions(client);
    });

    test('should preserve transport failures', () async {
      const failure = TccNetworkFailure('transport detail');
      when(() => client.get('/products/7')).thenThrow(failure);
      await expectLater(service.fetchProductById(7), throwsA(same(failure)));
    });

    test(
      'should classify unsuccessful HTTP responses before parsing the body',
      () async {
        for (final status in [404, 500]) {
          when(() => client.get('/products/7')).thenAnswer(
            (_) async => TccHttpResponse(statusCode: status, body: 'not-json'),
          );
          await expectLater(
            service.fetchProductById(7),
            throwsA(isA<TccNetworkFailure>()),
          );
        }
      },
    );

    test('should classify malformed JSON as a parsing failure', () async {
      when(() => client.get('/products/7')).thenAnswer(
        (_) async => const TccHttpResponse(statusCode: 200, body: 'not-json'),
      );
      await expectLater(
        service.fetchProductById(7),
        throwsA(isA<TccParsingFailure>()),
      );
    });

    test(
      'should classify invalid payload shapes and field types as parsing failures',
      () async {
        final invalidPayloads = <Object?>[
          null,
          [],
          productJson()..remove('title'),
          {...productJson(), 'price': 'invalid'},
          {...productJson(), 'brand': 42},
        ];
        for (final payload in invalidPayloads) {
          when(() => client.get('/products/7')).thenAnswer(
            (_) async =>
                TccHttpResponse(statusCode: 200, body: jsonEncode(payload)),
          );
          await expectLater(
            service.fetchProductById(7),
            throwsA(isA<TccParsingFailure>()),
            reason: 'payload: $payload',
          );
        }
      },
    );
  });
}
