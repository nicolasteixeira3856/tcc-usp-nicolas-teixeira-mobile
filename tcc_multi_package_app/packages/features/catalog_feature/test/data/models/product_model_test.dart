import 'package:tcc_catalog_feature/src/data/models/product_model.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../testing/product_fixtures.dart';

void main() {
  test('should parse product json into model', () {
    final model = ProductModel.fromJson(productJson());

    expect(model, tProductModel);
  });

  test('should map product model into entity', () {
    final entity = tProductModel.toEntity();

    expect(entity, tProduct);
  });
  test('should use the same fallback when brand is absent or null', () {
    final withoutBrand = productJson()..remove('brand');
    final nullBrand = productJson()..['brand'] = null;

    for (final json in [withoutBrand, nullBrand]) {
      final model = ProductModel.fromJson(json);
      expect(model.brand, isNull);
      expect(model.toEntity().brand, 'Sem marca');
    }
  });

  test(
    'should convert integer price and rating into decimal domain values',
    () {
      final json = productJson()
        ..['price'] = 200
        ..['rating'] = 4;

      final entity = ProductModel.fromJson(json).toEntity();

      expect(entity.price, 200.0);
      expect(entity.rating, 4.0);
      expect(entity.price, isA<double>());
      expect(entity.rating, isA<double>());
    },
  );
}
