import 'package:tcc_catalog_feature/src/data/models/products_response_model.dart';
import 'package:tcc_catalog_feature/src/data/repositories/product_repository_impl.dart';
import 'package:tcc_catalog_feature/src/data/services/product_remote_service.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:tcc_core/tcc_core.dart';

import '../../testing/product_fixtures.dart';

class MockProductRemoteService extends Mock implements ProductRemoteService {}

void main() {
  late ProductRemoteService service;
  late ProductRepositoryImpl repository;

  setUp(() {
    service = MockProductRemoteService();
    repository = ProductRepositoryImpl(service);
  });

  test('should return products when service succeeds', () async {
    when(
      () => service.fetchProducts(),
    ).thenAnswer((_) async => tProductsResponse);

    final result = await repository.getProducts();

    expect(result.getOrThrow(), [tProduct]);
  });

  test('should return failure when service fails', () async {
    when(
      () => service.fetchProducts(),
    ).thenThrow(const TccNetworkFailure('network'));

    final result = await repository.getProducts();

    expect(result.exceptionOrNull(), const TccNetworkFailure('network'));
  });
  test('should preserve an empty catalog as a successful result', () async {
    when(() => service.fetchProducts()).thenAnswer(
      (_) async => const ProductsResponseModel(
        products: [],
        total: 0,
        skip: 0,
        limit: 30,
      ),
    );

    final result = await repository.getProducts();

    expect(result.getOrThrow(), isEmpty);
    verify(() => service.fetchProducts()).called(1);
  });
  test('should preserve the catalog parsing failure', () async {
    const failure = TccParsingFailure('invalid payload');
    when(() => service.fetchProducts()).thenThrow(failure);

    final result = await repository.getProducts();

    expect(result.exceptionOrNull(), same(failure));
  });

  test('should map an unexpected catalog exception into a failure', () async {
    when(() => service.fetchProducts()).thenThrow(Exception('unexpected'));

    final result = await repository.getProducts();

    expect(result.exceptionOrNull(), isA<TccUnexpectedFailure>());
  });

  test(
    'should keep programming errors outside the catalog parsing boundary visible',
    () async {
      final error = StateError('programming error');
      when(() => service.fetchProducts()).thenThrow(error);

      await expectLater(repository.getProducts(), throwsA(same(error)));
    },
  );
}
