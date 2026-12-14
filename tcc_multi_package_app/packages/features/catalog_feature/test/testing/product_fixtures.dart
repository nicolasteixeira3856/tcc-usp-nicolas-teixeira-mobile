import 'package:tcc_catalog_feature/src/data/models/product_model.dart';
import 'package:tcc_catalog_feature/src/data/models/products_response_model.dart';
import 'package:tcc_catalog_feature/src/domain/entities/product.dart';

const tProduct = Product(
  id: 1,
  title: 'Phone',
  description: 'A simple phone',
  category: 'smartphones',
  price: 199.9,
  rating: 4.7,
  stock: 12,
  brand: 'Tcc Brand',
  thumbnail: 'https://example.com/image.png',
);

const tProductModel = ProductModel(
  id: 1,
  title: 'Phone',
  description: 'A simple phone',
  category: 'smartphones',
  price: 199.9,
  rating: 4.7,
  stock: 12,
  brand: 'Tcc Brand',
  thumbnail: 'https://example.com/image.png',
);

const tProductsResponse = ProductsResponseModel(
  products: [tProductModel],
  total: 1,
  skip: 0,
  limit: 30,
);

Map<String, dynamic> productJson() {
  return {
    'id': 1,
    'title': 'Phone',
    'description': 'A simple phone',
    'category': 'smartphones',
    'price': 199.9,
    'rating': 4.7,
    'stock': 12,
    'brand': 'Tcc Brand',
    'thumbnail': 'https://example.com/image.png',
  };
}

Map<String, dynamic> productsResponseJson() {
  return {
    'products': [productJson()],
    'total': 1,
    'skip': 0,
    'limit': 30,
  };
}
