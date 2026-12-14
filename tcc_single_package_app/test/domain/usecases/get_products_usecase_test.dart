import 'package:tcc_single_package_app/utils/tcc_failure.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:result_dart/result_dart.dart';
import 'package:tcc_single_package_app/domain/repositories/product_repository.dart';
import 'package:tcc_single_package_app/domain/usecases/get_products_usecase.dart';

import '../../testing/product_fixtures.dart';

class MockProductRepository extends Mock implements ProductRepository {}

void main() {
  late ProductRepository repository;
  late GetProductsUseCase useCase;

  setUp(() {
    repository = MockProductRepository();
    useCase = GetProductsUseCase(repository);
  });

  test('should return products from repository', () async {
    when(
      () => repository.getProducts(),
    ).thenAnswer((_) async => const Success([tProduct]));

    final result = await useCase();

    expect(result.getOrThrow(), [tProduct]);
    verify(() => repository.getProducts()).called(1);
  });
  test('should forward the repository failure without replacing it', () async {
    const failure = TccParsingFailure('invalid payload');
    when(
      () => repository.getProducts(),
    ).thenAnswer((_) async => const Failure(failure));

    final result = await useCase();

    expect(result.exceptionOrNull(), same(failure));
    verify(() => repository.getProducts()).called(1);
    verifyNoMoreInteractions(repository);
  });
}
