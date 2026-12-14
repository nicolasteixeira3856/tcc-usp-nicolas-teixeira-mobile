import 'package:result_dart/result_dart.dart';

import '../entities/product.dart';

abstract interface class ProductRepository {
  AsyncResult<List<Product>> getProducts();

  AsyncResult<Product> getProductById(int id);
}
