// GENERATED CODE - DO NOT MODIFY BY HAND
// dart format width=80

// **************************************************************************
// InjectableConfigGenerator
// **************************************************************************

// ignore_for_file: type=lint
// coverage:ignore-file

// ignore_for_file: no_leading_underscores_for_library_prefixes
import 'package:get_it/get_it.dart' as _i174;
import 'package:http/http.dart' as _i519;
import 'package:injectable/injectable.dart' as _i526;
import 'package:tcc_core/src/di/register_module.dart' as _i334;
import 'package:tcc_core/src/http/tcc_http_client.dart' as _i444;
import 'package:tcc_core/src/http/tcc_http_client_impl.dart' as _i664;

extension GetItInjectableX on _i174.GetIt {
  // initializes the registration of main-scope dependencies inside of GetIt
  _i174.GetIt initTccCore({
    String? environment,
    _i526.EnvironmentFilter? environmentFilter,
  }) {
    final gh = _i526.GetItHelper(this, environment, environmentFilter);
    final tccCoreRegisterModule = _$TccCoreRegisterModule();
    gh.lazySingleton<_i519.Client>(() => tccCoreRegisterModule.httpClient);
    gh.lazySingleton<_i444.TccHttpClient>(
      () => _i664.TccHttpClientImpl(gh<_i519.Client>()),
    );
    return this;
  }
}

class _$TccCoreRegisterModule extends _i334.TccCoreRegisterModule {}
