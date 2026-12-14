import 'package:test/test.dart';
import 'package:tcc_navigation_contracts/tcc_navigation_contracts.dart';

void main() {
  test('should expose catalog route contract', () {
    expect(TccRoutes.catalog, 'catalog');
    expect(TccPaths.catalog, '/');
  });

  test('should expose product details route contract', () {
    expect(TccRoutes.productDetails, 'product-details');
    expect(TccPaths.productDetails, '/products/:id');
    expect(TccPathParameters.productId, 'id');
  });
}
