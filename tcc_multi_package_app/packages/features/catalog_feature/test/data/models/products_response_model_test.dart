import 'package:tcc_catalog_feature/src/data/models/products_response_model.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../testing/product_fixtures.dart';

void main() {
  test('should parse products response json into model', () {
    final response = ProductsResponseModel.fromJson(productsResponseJson());

    expect(response, tProductsResponse);
  });
  test('should preserve empty products and pagination metadata', () {
    final json = productsResponseJson()
      ..['products'] = <Map<String, dynamic>>[]
      ..['total'] = 42
      ..['skip'] = 7
      ..['limit'] = 12;

    final response = ProductsResponseModel.fromJson(json);

    expect(response.products, isEmpty);
    expect(response.total, 42);
    expect(response.skip, 7);
    expect(response.limit, 12);
  });
}
