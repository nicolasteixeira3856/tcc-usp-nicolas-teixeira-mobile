import 'package:tcc_core/tcc_core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:tcc_design_system/tcc_design_system.dart';

import '../domain/entities/product.dart';
import 'product_details_cubit.dart';
import 'product_details_state.dart';

class ProductDetailsScreen extends StatefulWidget {
  const ProductDetailsScreen({
    required this.productId,
    required this.onBack,
    super.key,
  });

  final int productId;
  final VoidCallback onBack;

  @override
  State<ProductDetailsScreen> createState() => _ProductDetailsScreenState();
}

class _ProductDetailsScreenState extends State<ProductDetailsScreen> {
  @override
  void initState() {
    super.initState();
    if (TccNavigationBenchmark.enabled) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) {
          return;
        }
        TccNavigationBenchmark.completeFirstFrame(productId: widget.productId);
        context.read<ProductDetailsCubit>().loadProduct(widget.productId);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return TccAppScaffold(
      title: 'Detalhe do produto',
      canPop: true,
      onBack: widget.onBack,
      body: BlocBuilder<ProductDetailsCubit, ProductDetailsState>(
        builder: (context, state) {
          return AnimatedSwitcher(
            duration: const Duration(milliseconds: 180),
            child: switch (state.status) {
              ProductDetailsStatus.initial ||
              ProductDetailsStatus.loading => const TccLoadingView(),
              ProductDetailsStatus.failure => TccErrorView(
                title: 'Nao foi possivel carregar o produto',
                message: state.message,
                onRetry: () => context.read<ProductDetailsCubit>().loadProduct(
                  widget.productId,
                ),
              ),
              ProductDetailsStatus.success => _ProductDetailsContent(
                product: state.product!,
              ),
            },
          );
        },
      ),
    );
  }
}

class _ProductDetailsContent extends StatelessWidget {
  const _ProductDetailsContent({required this.product});

  final Product product;

  @override
  Widget build(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;

    return ListView(
      key: const ValueKey('product-details'),
      padding: const EdgeInsets.all(16),
      children: [
        Hero(
          tag: 'product-image-${product.id}',
          child: ClipRRect(
            borderRadius: BorderRadius.circular(8),
            child: Image.network(
              product.thumbnail,
              height: 220,
              fit: BoxFit.cover,
              errorBuilder: (_, _, _) {
                return const SizedBox(
                  height: 220,
                  child: ColoredBox(
                    color: Color(0xFFE7EEF0),
                    child: Icon(Icons.image_not_supported_outlined, size: 40),
                  ),
                );
              },
            ),
          ),
        ),
        const SizedBox(height: 16),
        Text(product.title, style: textTheme.headlineSmall),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 4,
          children: [
            Chip(label: Text(product.category)),
            Chip(label: Text(product.brand)),
            Chip(label: Text('${product.stock} em estoque')),
          ],
        ),
        const SizedBox(height: 16),
        Text(
          '\$${product.price.toStringAsFixed(2)}',
          style: textTheme.titleLarge,
        ),
        const SizedBox(height: 12),
        Text(product.description, style: textTheme.bodyLarge),
      ],
    );
  }
}
