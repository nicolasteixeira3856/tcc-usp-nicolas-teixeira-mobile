import 'package:tcc_catalog_feature/tcc_catalog_feature.dart';
import 'package:tcc_details_feature/tcc_details_feature.dart';
import 'package:go_router/go_router.dart';
import 'package:tcc_design_system/tcc_design_system.dart';

import 'di/tcc_app_di.dart';

final tccAppTheme = TccTheme.light();

GoRouter createTccAppRouter() {
  return GoRouter(
    initialLocation: '/',
    routes: [
      ...buildCatalogRoutes(tccAppGetIt),
      ...buildDetailsRoutes(tccAppGetIt),
    ],
  );
}
