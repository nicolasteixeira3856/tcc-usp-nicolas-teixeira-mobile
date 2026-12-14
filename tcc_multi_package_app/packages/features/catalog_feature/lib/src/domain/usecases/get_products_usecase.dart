import 'package:injectable/injectable.dart';
import 'package:result_dart/result_dart.dart';

import '../entities/product.dart';
import '../repositories/product_repository.dart';

@injectable
class GetProductsUseCase {
  const GetProductsUseCase(this._repository);

  final ProductRepository _repository;

  AsyncResult<List<Product>> call() {
    return _repository.getProducts();
  }
}
