import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:get_it/get_it.dart';
import 'package:go_router/go_router.dart';
import 'package:tcc_navigation_contracts/tcc_navigation_contracts.dart';

import '../ui/catalog_screen.dart';
import '../ui/product_list_cubit.dart';

List<GoRoute> buildCatalogRoutes(GetIt getIt) {
  return [
    GoRoute(
      name: TccRoutes.catalog,
      path: TccPaths.catalog,
      builder: (context, state) {
        return BlocProvider(
          create: (_) => getIt<ProductListCubit>()..loadProducts(),
          child: const CatalogScreen(),
        );
      },
    ),
  ];
}
