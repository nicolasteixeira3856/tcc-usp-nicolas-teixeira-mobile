import 'package:tcc_single_package_app/utils/tcc_benchmark_session.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:tcc_single_package_app/utils/tcc_failure.dart';
import 'package:tcc_single_package_app/utils/tcc_http_client.dart';
import 'package:tcc_single_package_app/utils/tcc_http_client_impl.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  setUp(() {
    TccBenchmarkSession.begin('unit_http');
  });
  const base = bool.fromEnvironment('TCC_BENCHMARK_DATA')
      ? 'http://127.0.0.1:8765'
      : 'https://dummyjson.com';
  test(
    'should send the same GET URI without custom query parameters',
    () async {
      final transport = MockClient((request) async {
        expect(request.method, 'GET');
        expect(request.url, Uri.parse('$base/products/7'));
        expect(request.url.queryParameters, isEmpty);
        return http.Response('{"id":7}', 200);
      });
      addTearDown(transport.close);
      final response = await TccHttpClientImpl(transport).get('/products/7');
      expect(response.statusCode, 200);
      expect(response.body, '{"id":7}');
    },
  );

  test(
    'should preserve an unsuccessful response for the service to classify',
    () async {
      final transport = MockClient(
        (_) async => http.Response('not found', 404),
      );
      addTearDown(transport.close);
      final response = await TccHttpClientImpl(
        transport,
      ).get('/products/999999');
      expect(response.statusCode, 404);
      expect(response.body, 'not found');
      expect(response.isSuccess, isFalse);
    },
  );

  test('should convert a transport exception into a network failure', () async {
    final transport = MockClient((_) async {
      throw http.ClientException('transport detail');
    });
    addTearDown(transport.close);
    await expectLater(
      TccHttpClientImpl(transport).get('/products'),
      throwsA(isA<TccNetworkFailure>()),
    );
  });

  test('should accept only the successful HTTP status range', () {
    for (final code in [199, 200, 299, 300, 404, 500]) {
      final response = TccHttpResponse(statusCode: code, body: '');
      expect(response.isSuccess, code == 200 || code == 299, reason: '$code');
    }
  });
}
