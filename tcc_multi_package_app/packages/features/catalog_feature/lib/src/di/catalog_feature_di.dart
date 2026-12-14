import 'package:get_it/get_it.dart';
import 'package:injectable/injectable.dart';
import 'package:tcc_core/tcc_core.dart';

import 'catalog_feature_di.config.dart';

@InjectableInit(
  initializerName: 'initCatalogFeature',
  ignoreUnregisteredTypes: [TccHttpClient],
)
Future<void> configureCatalogDependencies(GetIt getIt) async {
  getIt.initCatalogFeature();
}
