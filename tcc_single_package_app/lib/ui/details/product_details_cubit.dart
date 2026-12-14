import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:injectable/injectable.dart';

import '../../domain/usecases/get_product_details_usecase.dart';
import 'product_details_state.dart';

@injectable
class ProductDetailsCubit extends Cubit<ProductDetailsState> {
  ProductDetailsCubit(this._getProductDetailsUseCase)
    : super(const ProductDetailsState());

  final GetProductDetailsUseCase _getProductDetailsUseCase;

  Future<void> loadProduct(int id) async {
    emit(const ProductDetailsState(status: ProductDetailsStatus.loading));

    final result = await _getProductDetailsUseCase(id);
    if (isClosed) return;

    result.fold(
      (product) => emit(
        ProductDetailsState(
          status: ProductDetailsStatus.success,
          product: product,
        ),
      ),
      (_) => emit(
        const ProductDetailsState(
          status: ProductDetailsStatus.failure,
          message: 'Não foi possível carregar o produto. Tente novamente.',
        ),
      ),
    );
  }
}
