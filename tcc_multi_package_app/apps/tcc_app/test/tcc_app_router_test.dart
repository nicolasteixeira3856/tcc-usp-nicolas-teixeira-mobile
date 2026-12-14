import 'package:flutter_test/flutter_test.dart';
import 'package:tcc_app/router.dart';

void main() {
  test('should create router with catalog as initial route', () {
    final router = createTccAppRouter();

    expect(router.routeInformationProvider.value.uri.path, '/');

    router.dispose();
  });

  test('should expose Material 3 theme from design system', () {
    expect(tccAppTheme.useMaterial3, isTrue);
  });
}
