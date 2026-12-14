import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';

import 'di/injection.dart';
import 'ui/catalog/catalog_screen.dart';
import 'ui/catalog/product_list_cubit.dart';
import 'ui/details/product_details_cubit.dart';
import 'ui/details/product_details_screen.dart';
import 'utils/tcc_navigation_benchmark.dart';
import 'widgets/tcc_app_scaffold.dart';
import 'widgets/tcc_error_view.dart';

class TccRoutes {
  const TccRoutes._();

  static const catalog = 'catalog';
  static const productDetails = 'product-details';
}

GoRouter createRouter() {
  return GoRouter(
    initialLocation: '/',
    routes: [
      GoRoute(
        name: TccRoutes.catalog,
        path: '/',
        builder: (context, state) {
          return BlocProvider(
            create: (_) => getIt<ProductListCubit>()..loadProducts(),
            child: const CatalogScreen(),
          );
        },
      ),
      GoRoute(
        name: TccRoutes.productDetails,
        path: '/products/:id',
        builder: (context, state) {
          final id = int.tryParse(state.pathParameters['id'] ?? '');
          void onBack() {
            if (context.canPop()) {
              context.pop();
            } else {
              context.goNamed(TccRoutes.catalog);
            }
          }

          if (id == null) {
            return TccAppScaffold(
              title: 'Detalhe do produto',
              canPop: true,
              onBack: onBack,
              body: TccErrorView(
                title: 'Produto invalido',
                retryLabel: 'Voltar ao catalogo',
                retryIcon: Icons.view_list_outlined,
                onRetry: () => context.goNamed(TccRoutes.catalog),
              ),
            );
          }

          return BlocProvider(
            create: (_) {
              final cubit = getIt<ProductDetailsCubit>();
              if (!TccNavigationBenchmark.enabled) {
                cubit.loadProduct(id);
              }
              return cubit;
            },
            child: ProductDetailsScreen(productId: id, onBack: onBack),
          );
        },
      ),
    ],
  );
}
