abstract interface class TccHttpClient {
  Future<TccHttpResponse> get(String path);
}

class TccHttpResponse {
  const TccHttpResponse({required this.statusCode, required this.body});

  final int statusCode;
  final String body;

  bool get isSuccess => statusCode >= 200 && statusCode < 300;
}
