import 'package:tcc_single_package_app/data/models/products_response_model.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:tcc_single_package_app/data/repositories/product_repository_impl.dart';
import 'package:tcc_single_package_app/data/services/product_remote_service.dart';
import 'package:tcc_single_package_app/utils/tcc_failure.dart';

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

  test('should return product details when service succeeds', () async {
    when(
      () => service.fetchProductById(1),
    ).thenAnswer((_) async => tProductModel);

    final result = await repository.getProductById(1);

    expect(result.getOrThrow(), tProduct);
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
  test('should preserve the details network failure', () async {
    const failure = TccNetworkFailure('network');
    when(() => service.fetchProductById(7)).thenThrow(failure);

    final result = await repository.getProductById(7);

    expect(result.exceptionOrNull(), same(failure));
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
