import 'package:injectable/injectable.dart';
import 'package:result_dart/result_dart.dart';
import 'package:tcc_core/tcc_core.dart';

import '../../domain/entities/product.dart';
import '../../domain/repositories/product_details_repository.dart';
import '../services/product_details_remote_service.dart';

@LazySingleton(as: ProductDetailsRepository)
class ProductDetailsRepositoryImpl implements ProductDetailsRepository {
  const ProductDetailsRepositoryImpl(this._service);

  final ProductDetailsRemoteService _service;

  @override
  AsyncResult<Product> getProductById(int id) async {
    try {
      final product = await _service.fetchProductById(id);
      return Success(product.toEntity());
    } on TccFailure catch (failure) {
      return Failure(failure);
    } on Exception catch (error) {
      return Failure(
        TccUnexpectedFailure('Erro inesperado no detalhe: $error'),
      );
    }
  }
}
