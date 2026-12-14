import 'dart:convert';

import 'package:injectable/injectable.dart';
import 'package:tcc_core/tcc_core.dart';

import '../models/product_model.dart';

@lazySingleton
class ProductDetailsRemoteService {
  const ProductDetailsRemoteService(this._httpClient);

  final TccHttpClient _httpClient;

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
