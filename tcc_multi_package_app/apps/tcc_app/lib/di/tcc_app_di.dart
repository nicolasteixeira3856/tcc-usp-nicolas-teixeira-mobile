import 'package:tcc_catalog_feature/tcc_catalog_feature.dart';
import 'package:tcc_details_feature/tcc_details_feature.dart';
import 'package:get_it/get_it.dart';
import 'package:tcc_core/tcc_core.dart';

final tccAppGetIt = GetIt.instance;

Future<void> configureTccAppDependencies() async {
  await configureTccCoreDependencies(tccAppGetIt);
  await configureCatalogDependencies(tccAppGetIt);
  await configureDetailsDependencies(tccAppGetIt);
}
