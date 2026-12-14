import 'package:injectable/injectable.dart';
import 'package:result_dart/result_dart.dart';

import '../entities/product.dart';
import '../repositories/product_details_repository.dart';

@injectable
class GetProductDetailsUseCase {
  const GetProductDetailsUseCase(this._repository);

  final ProductDetailsRepository _repository;

  AsyncResult<Product> call(int id) {
    return _repository.getProductById(id);
  }
}
