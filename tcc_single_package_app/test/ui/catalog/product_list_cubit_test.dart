import 'dart:async';

import 'package:bloc_test/bloc_test.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:result_dart/result_dart.dart';
import 'package:tcc_single_package_app/domain/usecases/get_products_usecase.dart';
import 'package:tcc_single_package_app/ui/catalog/product_list_cubit.dart';
import 'package:tcc_single_package_app/ui/catalog/product_list_state.dart';
import 'package:tcc_single_package_app/utils/tcc_failure.dart';

import '../../testing/product_fixtures.dart';

class MockGetProductsUseCase extends Mock implements GetProductsUseCase {}

void main() {
  late GetProductsUseCase useCase;

  setUp(() {
    useCase = MockGetProductsUseCase();
  });

  blocTest<ProductListCubit, ProductListState>(
    'should emit loading and success when products are fetched',
    setUp: () {
      when(() => useCase()).thenAnswer((_) async => const Success([tProduct]));
    },
    build: () => ProductListCubit(useCase),
    act: (cubit) => cubit.loadProducts(),
    expect: () => [
      const ProductListState(status: ProductListStatus.loading),
      const ProductListState(
        status: ProductListStatus.success,
        products: [tProduct],
      ),
    ],
  );

  blocTest<ProductListCubit, ProductListState>(
    'should emit loading and empty when products list is empty',
    setUp: () {
      when(() => useCase()).thenAnswer((_) async => const Success([]));
    },
    build: () => ProductListCubit(useCase),
    act: (cubit) => cubit.loadProducts(),
    expect: () => [
      const ProductListState(status: ProductListStatus.loading),
      const ProductListState(status: ProductListStatus.empty),
    ],
  );

  blocTest<ProductListCubit, ProductListState>(
    'should emit loading and failure when products request fails',
    setUp: () {
      when(
        () => useCase(),
      ).thenAnswer((_) async => const Failure(TccNetworkFailure('network')));
    },
    build: () => ProductListCubit(useCase),
    act: (cubit) => cubit.loadProducts(),
    expect: () => [
      const ProductListState(status: ProductListStatus.loading),
      const ProductListState(
        status: ProductListStatus.failure,
        message: 'Não foi possível carregar os produtos. Tente novamente.',
      ),
    ],
  );
  blocTest<ProductListCubit, ProductListState>(
    'should clear the failure and recover after retrying the same request',
    setUp: () {
      var attempts = 0;
      when(() => useCase()).thenAnswer((_) async {
        attempts += 1;
        return attempts == 1
            ? const Failure(TccNetworkFailure('internal transport detail'))
            : const Success([tProduct]);
      });
    },
    build: () => ProductListCubit(useCase),
    act: (cubit) async {
      await cubit.loadProducts();
      await cubit.loadProducts();
    },
    expect: () => [
      const ProductListState(status: ProductListStatus.loading),
      const ProductListState(
        status: ProductListStatus.failure,
        message: 'Não foi possível carregar os produtos. Tente novamente.',
      ),
      const ProductListState(status: ProductListStatus.loading),
      const ProductListState(
        status: ProductListStatus.success,
        products: [tProduct],
      ),
    ],
    verify: (_) => verify(() => useCase()).called(2),
  );

  for (final fails in [false, true]) {
    test(
      'should ignore a ${fails ? 'failure' : 'success'} result after close',
      () async {
        final responseReady = Completer<void>();
        when(() => useCase()).thenAnswer((_) async {
          await responseReady.future;
          return fails
              ? const Failure(TccNetworkFailure('internal transport detail'))
              : const Success([tProduct]);
        });
        final cubit = ProductListCubit(useCase);

        final request = cubit.loadProducts();
        expect(cubit.state.status, ProductListStatus.loading);
        await cubit.close();

        final completion = expectLater(request, completes);
        responseReady.complete();
        await completion;
        expect(
          cubit.state,
          const ProductListState(status: ProductListStatus.loading),
        );
      },
    );
  }
}
