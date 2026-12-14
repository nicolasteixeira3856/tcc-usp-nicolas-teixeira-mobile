import 'package:get_it/get_it.dart';
import 'package:injectable/injectable.dart';

import 'tcc_core_di.config.dart';

@InjectableInit(initializerName: 'initTccCore')
Future<void> configureTccCoreDependencies(GetIt getIt) async {
  getIt.initTccCore();
}
