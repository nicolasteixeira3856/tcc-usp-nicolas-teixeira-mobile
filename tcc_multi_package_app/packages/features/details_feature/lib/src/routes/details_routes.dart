import 'package:tcc_core/tcc_core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:get_it/get_it.dart';
import 'package:go_router/go_router.dart';
import 'package:tcc_design_system/tcc_design_system.dart';
import 'package:tcc_navigation_contracts/tcc_navigation_contracts.dart';

import '../ui/product_details_cubit.dart';
import '../ui/product_details_screen.dart';

List<GoRoute> buildDetailsRoutes(GetIt getIt) {
  return [
    GoRoute(
      name: TccRoutes.productDetails,
      path: TccPaths.productDetails,
      builder: (context, state) {
        final id = int.tryParse(
          state.pathParameters[TccPathParameters.productId] ?? '',
        );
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
  ];
}
