import '../benchmark/tcc_benchmark_session.dart';
import 'package:http/http.dart' as http;
import 'package:injectable/injectable.dart';

import '../failures/tcc_failure.dart';
import 'tcc_http_client.dart';

@LazySingleton(as: TccHttpClient)
class TccHttpClientImpl implements TccHttpClient {
  const TccHttpClientImpl(this._client);

  // Apenas builds de benchmark usam o snapshot HTTP versionado de 0009.
  static const _benchmarkData = bool.fromEnvironment('TCC_BENCHMARK_DATA');
  static const _baseUrl = _benchmarkData
      ? 'http://127.0.0.1:8765'
      : 'https://dummyjson.com';

  final http.Client _client;

  @override
  Future<TccHttpResponse> get(String path) async {
    final uri = Uri.parse('$_baseUrl$path');

    try {
      TccBenchmarkSession.emit('http_start', {'path': path});
      final response = await _client.get(uri);
      TccBenchmarkSession.emit('http_end', {
        'path': path,
        'status': response.statusCode,
        'body_bytes': response.bodyBytes.length,
        'advertised_sha256': response.headers['x-tcc-body-sha256'],
      });
      return TccHttpResponse(
        statusCode: response.statusCode,
        body: response.body,
      );
    } on Exception catch (error) {
      TccBenchmarkSession.emit('http_error', {'path': path});
      throw TccNetworkFailure('Nao foi possivel acessar a API: $error');
    }
  }
}
