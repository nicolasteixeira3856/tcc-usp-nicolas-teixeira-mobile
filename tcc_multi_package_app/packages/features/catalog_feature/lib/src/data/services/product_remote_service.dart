import 'dart:convert';

import 'package:injectable/injectable.dart';
import 'package:tcc_core/tcc_core.dart';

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
}
