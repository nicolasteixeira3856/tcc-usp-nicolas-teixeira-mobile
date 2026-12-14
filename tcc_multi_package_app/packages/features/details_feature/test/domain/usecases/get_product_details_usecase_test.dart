import 'package:tcc_core/tcc_core.dart';
import 'package:tcc_details_feature/src/domain/repositories/product_details_repository.dart';
import 'package:tcc_details_feature/src/domain/usecases/get_product_details_usecase.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:result_dart/result_dart.dart';

import '../../testing/product_fixtures.dart';

class MockProductDetailsRepository extends Mock
    implements ProductDetailsRepository {}

void main() {
  late ProductDetailsRepository repository;
  late GetProductDetailsUseCase useCase;

  setUp(() {
    repository = MockProductDetailsRepository();
    useCase = GetProductDetailsUseCase(repository);
  });

  test('should return product details from repository', () async {
    when(
      () => repository.getProductById(1),
    ).thenAnswer((_) async => const Success(tProduct));

    final result = await useCase(1);

    expect(result.getOrThrow(), tProduct);
    verify(() => repository.getProductById(1)).called(1);
  });
  test('should forward the repository failure without replacing it', () async {
    const failure = TccParsingFailure('invalid payload');
    when(
      () => repository.getProductById(7),
    ).thenAnswer((_) async => const Failure(failure));

    final result = await useCase(7);

    expect(result.exceptionOrNull(), same(failure));
    verify(() => repository.getProductById(7)).called(1);
    verifyNoMoreInteractions(repository);
  });
}
