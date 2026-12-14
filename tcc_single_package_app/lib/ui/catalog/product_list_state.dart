import 'package:equatable/equatable.dart';

import '../../domain/entities/product.dart';

enum ProductListStatus { initial, loading, success, empty, failure }

class ProductListState extends Equatable {
  const ProductListState({
    this.status = ProductListStatus.initial,
    this.products = const [],
    this.message,
  });

  final ProductListStatus status;
  final List<Product> products;
  final String? message;

  ProductListState copyWith({
    ProductListStatus? status,
    List<Product>? products,
    String? message,
  }) {
    return ProductListState(
      status: status ?? this.status,
      products: products ?? this.products,
      message: message,
    );
  }

  @override
  List<Object?> get props => [status, products, message];
}
