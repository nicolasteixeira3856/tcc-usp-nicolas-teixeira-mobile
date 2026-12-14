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
import 'package:tcc_single_package_app/data/repositories/product_repository_impl.dart'
    as _i242;
import 'package:tcc_single_package_app/data/services/product_remote_service.dart'
    as _i462;
import 'package:tcc_single_package_app/di/register_module.dart' as _i135;
import 'package:tcc_single_package_app/domain/repositories/product_repository.dart'
    as _i768;
import 'package:tcc_single_package_app/domain/usecases/get_product_details_usecase.dart'
    as _i267;
import 'package:tcc_single_package_app/domain/usecases/get_products_usecase.dart'
    as _i902;
import 'package:tcc_single_package_app/ui/catalog/product_list_cubit.dart'
    as _i708;
import 'package:tcc_single_package_app/ui/details/product_details_cubit.dart'
    as _i647;
import 'package:tcc_single_package_app/utils/tcc_http_client.dart' as _i916;
import 'package:tcc_single_package_app/utils/tcc_http_client_impl.dart'
    as _i654;

extension GetItInjectableX on _i174.GetIt {
  // initializes the registration of main-scope dependencies inside of GetIt
  _i174.GetIt init({
    String? environment,
    _i526.EnvironmentFilter? environmentFilter,
  }) {
    final gh = _i526.GetItHelper(this, environment, environmentFilter);
    final registerModule = _$RegisterModule();
    gh.lazySingleton<_i519.Client>(() => registerModule.httpClient);
    gh.lazySingleton<_i916.TccHttpClient>(
      () => _i654.TccHttpClientImpl(gh<_i519.Client>()),
    );
    gh.lazySingleton<_i462.ProductRemoteService>(
      () => _i462.ProductRemoteService(gh<_i916.TccHttpClient>()),
    );
    gh.lazySingleton<_i768.ProductRepository>(
      () => _i242.ProductRepositoryImpl(gh<_i462.ProductRemoteService>()),
    );
    gh.factory<_i267.GetProductDetailsUseCase>(
      () => _i267.GetProductDetailsUseCase(gh<_i768.ProductRepository>()),
    );
    gh.factory<_i902.GetProductsUseCase>(
      () => _i902.GetProductsUseCase(gh<_i768.ProductRepository>()),
    );
    gh.factory<_i708.ProductListCubit>(
      () => _i708.ProductListCubit(gh<_i902.GetProductsUseCase>()),
    );
    gh.factory<_i647.ProductDetailsCubit>(
      () => _i647.ProductDetailsCubit(gh<_i267.GetProductDetailsUseCase>()),
    );
    return this;
  }
}

class _$RegisterModule extends _i135.RegisterModule {}
