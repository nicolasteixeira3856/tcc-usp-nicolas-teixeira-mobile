import 'package:get_it/get_it.dart';
import 'package:injectable/injectable.dart';
import 'package:tcc_core/tcc_core.dart';

import 'details_feature_di.config.dart';

@InjectableInit(
  initializerName: 'initDetailsFeature',
  ignoreUnregisteredTypes: [TccHttpClient],
)
Future<void> configureDetailsDependencies(GetIt getIt) async {
  getIt.initDetailsFeature();
}
