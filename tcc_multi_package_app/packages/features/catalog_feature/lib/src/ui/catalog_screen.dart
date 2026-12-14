import 'package:tcc_core/tcc_core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import 'package:tcc_design_system/tcc_design_system.dart';
import 'package:tcc_navigation_contracts/tcc_navigation_contracts.dart';

import 'product_list_cubit.dart';
import 'product_list_state.dart';

class CatalogScreen extends StatelessWidget {
  const CatalogScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return TccAppScaffold(
      title: 'Catalogo de produtos',
      body: BlocBuilder<ProductListCubit, ProductListState>(
        builder: (context, state) {
          TccBenchmarkSession.emit('catalog_state', {
            'status': state.status.name,
          });
          return AnimatedSwitcher(
            duration: const Duration(milliseconds: 180),
            child: switch (state.status) {
              ProductListStatus.initial ||
              ProductListStatus.loading => const TccLoadingView(),
              ProductListStatus.empty => TccEmptyStateView(
                onRetry: context.read<ProductListCubit>().loadProducts,
              ),
              ProductListStatus.failure => TccErrorView(
                title: 'Nao foi possivel carregar os produtos',
                message: state.message,
                onRetry: context.read<ProductListCubit>().loadProducts,
              ),
              ProductListStatus.success => _catalog(context, state),
            },
          );
        },
      ),
    );
  }

  Widget _catalog(BuildContext context, ProductListState state) {
    Widget buildList(TccCatalogProbeState? probe) => ListView.separated(
      key: const ValueKey('product-list'),
      padding: const EdgeInsets.all(16),
      itemCount: state.products.length,
      separatorBuilder: (_, _) => const SizedBox(height: 12),
      itemBuilder: (context, index) {
        final product = state.products[index];
        return TccProductCard(
          id: product.id,
          title: product.title,
          category: product.category,
          price: product.price,
          rating: product.rating,
          thumbnail: product.thumbnail,
          imageKey: probe?.imageKey(product.id),
          imageFrameBuilder: probe?.imageFrame(product.id),
          onImageError: probe == null
              ? null
              : () => probe.imageError(product.id),
          onTap: () {
            TccNavigationBenchmark.start(productId: product.id);
            context.pushNamed(
              TccRoutes.productDetails,
              pathParameters: {
                TccPathParameters.productId: product.id.toString(),
              },
            );
          },
        );
      },
    );
    if (!TccBenchmarkSession.enabled) return buildList(null);
    return TccCatalogProbe(
      thumbnails: {
        for (final product in state.products) product.id: product.thumbnail,
      },
      onEvent: (event, fields) {
        TccBenchmarkSession.emit(event, fields);
      },
      builder: (context, probe) => buildList(probe),
    );
  }
}
