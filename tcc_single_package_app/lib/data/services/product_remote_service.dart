import 'dart:convert';

import 'package:injectable/injectable.dart';

import '../../utils/tcc_failure.dart';
import '../../utils/tcc_http_client.dart';
import '../models/product_model.dart';
import '../models/products_response_model.dart';

@lazySingleton
class ProductRemoteService {
  const ProductRemoteService(this._httpClient);

  final TccHttpClient _httpClient;

  Future<ProductsResponseModel> fetchProducts() async {
    final response = await _httpClient.get('/products');
    if (!response.isSuccess) {
      throw TccNetworkFailure(
        'A listagem retornou status ${response.statusCode}.',
      );
    }

    try {
      final json = jsonDecode(response.body) as Map<String, dynamic>;
      return ProductsResponseModel.fromJson(json);
    } on Exception catch (error) {
      throw TccParsingFailure('Nao foi possivel ler a listagem: $error');
    } on TypeError catch (error) {
      throw TccParsingFailure('Nao foi possivel ler a listagem: $error');
    }
  }

  Future<ProductModel> fetchProductById(int id) async {
    final response = await _httpClient.get('/products/$id');
    if (!response.isSuccess) {
      throw TccNetworkFailure(
        'O detalhe retornou status ${response.statusCode}.',
      );
    }

    try {
      final json = jsonDecode(response.body) as Map<String, dynamic>;
      return ProductModel.fromJson(json);
    } on Exception catch (error) {
      throw TccParsingFailure('Nao foi possivel ler o detalhe: $error');
    } on TypeError catch (error) {
      throw TccParsingFailure('Nao foi possivel ler o detalhe: $error');
    }
  }
}
