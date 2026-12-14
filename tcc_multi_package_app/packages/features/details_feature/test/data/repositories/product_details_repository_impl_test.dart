import 'package:tcc_details_feature/src/data/repositories/product_details_repository_impl.dart';
import 'package:tcc_details_feature/src/data/services/product_details_remote_service.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:tcc_core/tcc_core.dart';

import '../../testing/product_fixtures.dart';

class MockProductDetailsRemoteService extends Mock
    implements ProductDetailsRemoteService {}

void main() {
  late ProductDetailsRemoteService service;
  late ProductDetailsRepositoryImpl repository;

  setUp(() {
    service = MockProductDetailsRemoteService();
    repository = ProductDetailsRepositoryImpl(service);
  });

  test('should return product details when service succeeds', () async {
    when(
      () => service.fetchProductById(1),
    ).thenAnswer((_) async => tProductModel);

    final result = await repository.getProductById(1);

    expect(result.getOrThrow(), tProduct);
  });

  test('should return failure when service fails', () async {
    when(
      () => service.fetchProductById(1),
    ).thenThrow(const TccNetworkFailure('network'));

    final result = await repository.getProductById(1);

    expect(result.exceptionOrNull(), const TccNetworkFailure('network'));
  });
  test('should preserve the details parsing failure', () async {
    const failure = TccParsingFailure('invalid payload');
    when(() => service.fetchProductById(7)).thenThrow(failure);

    final result = await repository.getProductById(7);

    expect(result.exceptionOrNull(), same(failure));
  });

  test('should map an unexpected details exception into a failure', () async {
    when(() => service.fetchProductById(7)).thenThrow(Exception('unexpected'));

    final result = await repository.getProductById(7);

    expect(result.exceptionOrNull(), isA<TccUnexpectedFailure>());
  });

  test(
    'should keep programming errors outside the details parsing boundary visible',
    () async {
      final error = StateError('programming error');
      when(() => service.fetchProductById(7)).thenThrow(error);

      await expectLater(repository.getProductById(7), throwsA(same(error)));
    },
  );
}
