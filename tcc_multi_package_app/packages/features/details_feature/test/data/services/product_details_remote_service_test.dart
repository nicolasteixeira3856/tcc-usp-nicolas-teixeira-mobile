import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:tcc_details_feature/src/data/models/product_model.dart';
import 'package:tcc_details_feature/src/data/services/product_details_remote_service.dart';
import 'package:tcc_core/tcc_core.dart';

import '../../testing/product_fixtures.dart';

class MockTccHttpClient extends Mock implements TccHttpClient {}

void main() {
  late TccHttpClient client;
  late ProductDetailsRemoteService service;

  setUp(() {
    client = MockTccHttpClient();
    service = ProductDetailsRemoteService(client);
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
