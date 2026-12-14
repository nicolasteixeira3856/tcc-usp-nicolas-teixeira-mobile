// GENERATED CODE - DO NOT MODIFY BY HAND
// dart format width=80

// **************************************************************************
// InjectableConfigGenerator
// **************************************************************************

// ignore_for_file: type=lint
// coverage:ignore-file

// ignore_for_file: no_leading_underscores_for_library_prefixes
import 'package:get_it/get_it.dart' as _i174;
import 'package:injectable/injectable.dart' as _i526;
import 'package:tcc_catalog_feature/src/data/repositories/product_repository_impl.dart'
    as _i666;
import 'package:tcc_catalog_feature/src/data/services/product_remote_service.dart'
    as _i504;
import 'package:tcc_catalog_feature/src/domain/repositories/product_repository.dart'
    as _i984;
import 'package:tcc_catalog_feature/src/domain/usecases/get_products_usecase.dart'
    as _i538;
import 'package:tcc_catalog_feature/src/ui/product_list_cubit.dart' as _i420;
import 'package:tcc_core/tcc_core.dart' as _i343;

extension GetItInjectableX on _i174.GetIt {
  // initializes the registration of main-scope dependencies inside of GetIt
  _i174.GetIt initCatalogFeature({
    String? environment,
    _i526.EnvironmentFilter? environmentFilter,
  }) {
    final gh = _i526.GetItHelper(this, environment, environmentFilter);
    gh.lazySingleton<_i504.ProductRemoteService>(
      () => _i504.ProductRemoteService(gh<_i343.TccHttpClient>()),
    );
    gh.lazySingleton<_i984.ProductRepository>(
      () => _i666.ProductRepositoryImpl(gh<_i504.ProductRemoteService>()),
    );
    gh.factory<_i538.GetProductsUseCase>(
      () => _i538.GetProductsUseCase(gh<_i984.ProductRepository>()),
    );
    gh.factory<_i420.ProductListCubit>(
      () => _i420.ProductListCubit(gh<_i538.GetProductsUseCase>()),
    );
    return this;
  }
}
