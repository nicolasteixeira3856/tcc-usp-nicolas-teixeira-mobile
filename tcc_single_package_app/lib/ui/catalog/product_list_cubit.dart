import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:injectable/injectable.dart';

import '../../domain/usecases/get_products_usecase.dart';
import 'product_list_state.dart';

@injectable
class ProductListCubit extends Cubit<ProductListState> {
  ProductListCubit(this._getProductsUseCase) : super(const ProductListState());

  final GetProductsUseCase _getProductsUseCase;

  Future<void> loadProducts() async {
    emit(const ProductListState(status: ProductListStatus.loading));

    final result = await _getProductsUseCase();
    if (isClosed) return;

    result.fold(
      (products) {
        emit(
          ProductListState(
            status: products.isEmpty
                ? ProductListStatus.empty
                : ProductListStatus.success,
            products: products,
          ),
        );
      },
      (_) {
        emit(
          const ProductListState(
            status: ProductListStatus.failure,
            message: 'Não foi possível carregar os produtos. Tente novamente.',
          ),
        );
      },
    );
  }
}
