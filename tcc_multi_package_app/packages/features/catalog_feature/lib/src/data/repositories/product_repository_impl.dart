import 'package:injectable/injectable.dart';
import 'package:result_dart/result_dart.dart';
import 'package:tcc_core/tcc_core.dart';

import '../../domain/entities/product.dart';
import '../../domain/repositories/product_repository.dart';
import '../services/product_remote_service.dart';

@LazySingleton(as: ProductRepository)
class ProductRepositoryImpl implements ProductRepository {
  const ProductRepositoryImpl(this._service);

  final ProductRemoteService _service;

  @override
  AsyncResult<List<Product>> getProducts() async {
    try {
      final response = await _service.fetchProducts();
      return Success(
        response.products.map((model) => model.toEntity()).toList(),
      );
    } on TccFailure catch (failure) {
      return Failure(failure);
    } on Exception catch (error) {
      return Failure(
        TccUnexpectedFailure('Erro inesperado na listagem: $error'),
      );
    }
  }
}
