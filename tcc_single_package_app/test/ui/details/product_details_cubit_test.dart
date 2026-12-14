import 'dart:async';

import 'package:bloc_test/bloc_test.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';
import 'package:result_dart/result_dart.dart';
import 'package:tcc_single_package_app/domain/usecases/get_product_details_usecase.dart';
import 'package:tcc_single_package_app/ui/details/product_details_cubit.dart';
import 'package:tcc_single_package_app/ui/details/product_details_state.dart';
import 'package:tcc_single_package_app/utils/tcc_failure.dart';

import '../../testing/product_fixtures.dart';

class MockGetProductDetailsUseCase extends Mock
    implements GetProductDetailsUseCase {}

void main() {
  late GetProductDetailsUseCase useCase;

  setUp(() {
    useCase = MockGetProductDetailsUseCase();
  });

  blocTest<ProductDetailsCubit, ProductDetailsState>(
    'should emit loading and success when product details are fetched',
    setUp: () {
      when(() => useCase(1)).thenAnswer((_) async => const Success(tProduct));
    },
    build: () => ProductDetailsCubit(useCase),
    act: (cubit) => cubit.loadProduct(1),
    expect: () => [
      const ProductDetailsState(status: ProductDetailsStatus.loading),
      const ProductDetailsState(
        status: ProductDetailsStatus.success,
        product: tProduct,
      ),
    ],
  );

  blocTest<ProductDetailsCubit, ProductDetailsState>(
    'should emit loading and failure when product details request fails',
    setUp: () {
      when(
        () => useCase(1),
      ).thenAnswer((_) async => const Failure(TccNetworkFailure('network')));
    },
    build: () => ProductDetailsCubit(useCase),
    act: (cubit) => cubit.loadProduct(1),
    expect: () => [
      const ProductDetailsState(status: ProductDetailsStatus.loading),
      const ProductDetailsState(
        status: ProductDetailsStatus.failure,
        message: 'Não foi possível carregar o produto. Tente novamente.',
      ),
    ],
  );
  blocTest<ProductDetailsCubit, ProductDetailsState>(
    'should clear the failure and recover after retrying the same request',
    setUp: () {
      var attempts = 0;
      when(() => useCase(1)).thenAnswer((_) async {
        attempts += 1;
        return attempts == 1
            ? const Failure(TccNetworkFailure('internal transport detail'))
            : const Success(tProduct);
      });
    },
    build: () => ProductDetailsCubit(useCase),
    act: (cubit) async {
      await cubit.loadProduct(1);
      await cubit.loadProduct(1);
    },
    expect: () => [
      const ProductDetailsState(status: ProductDetailsStatus.loading),
      const ProductDetailsState(
        status: ProductDetailsStatus.failure,
        message: 'Não foi possível carregar o produto. Tente novamente.',
      ),
      const ProductDetailsState(status: ProductDetailsStatus.loading),
      const ProductDetailsState(
        status: ProductDetailsStatus.success,
        product: tProduct,
      ),
    ],
    verify: (_) => verify(() => useCase(1)).called(2),
  );

  for (final fails in [false, true]) {
    test(
      'should ignore a ${fails ? 'failure' : 'success'} result after close',
      () async {
        final responseReady = Completer<void>();
        when(() => useCase(1)).thenAnswer((_) async {
          await responseReady.future;
          return fails
              ? const Failure(TccNetworkFailure('internal transport detail'))
              : const Success(tProduct);
        });
        final cubit = ProductDetailsCubit(useCase);

        final request = cubit.loadProduct(1);
        expect(cubit.state.status, ProductDetailsStatus.loading);
        await cubit.close();

        final completion = expectLater(request, completes);
        responseReady.complete();
        await completion;
        expect(
          cubit.state,
          const ProductDetailsState(status: ProductDetailsStatus.loading),
        );
      },
    );
  }
}
