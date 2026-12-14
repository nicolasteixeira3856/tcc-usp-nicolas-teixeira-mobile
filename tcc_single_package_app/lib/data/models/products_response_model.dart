import 'package:equatable/equatable.dart';
import 'package:json_annotation/json_annotation.dart';

import 'product_model.dart';

part 'products_response_model.g.dart';

@JsonSerializable()
class ProductsResponseModel extends Equatable {
  const ProductsResponseModel({
    required this.products,
    required this.total,
    required this.skip,
    required this.limit,
  });

  final List<ProductModel> products;
  final int total;
  final int skip;
  final int limit;

  factory ProductsResponseModel.fromJson(Map<String, dynamic> json) {
    return _$ProductsResponseModelFromJson(json);
  }

  Map<String, dynamic> toJson() => _$ProductsResponseModelToJson(this);

  @override
  List<Object?> get props => [products, total, skip, limit];
}
