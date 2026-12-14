import 'package:result_dart/result_dart.dart';

import '../entities/product.dart';

abstract interface class ProductDetailsRepository {
  AsyncResult<Product> getProductById(int id);
}
