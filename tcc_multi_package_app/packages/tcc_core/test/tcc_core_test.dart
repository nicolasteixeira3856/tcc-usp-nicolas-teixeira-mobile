import 'package:test/test.dart';
import 'package:tcc_core/tcc_core.dart';

void main() {
  test('should identify success http response', () {
    const response = TccHttpResponse(statusCode: 200, body: '{}');

    expect(response.isSuccess, isTrue);
  });

  test('should identify failure http response', () {
    const response = TccHttpResponse(statusCode: 500, body: '{}');

    expect(response.isSuccess, isFalse);
  });

  test('should compare failures by message', () {
    expect(
      const TccNetworkFailure('network'),
      const TccNetworkFailure('network'),
    );
  });
}
