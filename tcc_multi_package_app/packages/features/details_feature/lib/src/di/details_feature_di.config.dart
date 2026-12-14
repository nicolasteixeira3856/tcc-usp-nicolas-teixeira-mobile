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
import 'package:tcc_core/tcc_core.dart' as _i343;
import 'package:tcc_details_feature/src/data/repositories/product_details_repository_impl.dart'
    as _i145;
import 'package:tcc_details_feature/src/data/services/product_details_remote_service.dart'
    as _i25;
import 'package:tcc_details_feature/src/domain/repositories/product_details_repository.dart'
    as _i673;
import 'package:tcc_details_feature/src/domain/usecases/get_product_details_usecase.dart'
    as _i1022;
import 'package:tcc_details_feature/src/ui/product_details_cubit.dart' as _i338;

extension GetItInjectableX on _i174.GetIt {
  // initializes the registration of main-scope dependencies inside of GetIt
  _i174.GetIt initDetailsFeature({
    String? environment,
    _i526.EnvironmentFilter? environmentFilter,
  }) {
    final gh = _i526.GetItHelper(this, environment, environmentFilter);
    gh.lazySingleton<_i25.ProductDetailsRemoteService>(
      () => _i25.ProductDetailsRemoteService(gh<_i343.TccHttpClient>()),
    );
    gh.lazySingleton<_i673.ProductDetailsRepository>(
      () => _i145.ProductDetailsRepositoryImpl(
        gh<_i25.ProductDetailsRemoteService>(),
      ),
    );
    gh.factory<_i1022.GetProductDetailsUseCase>(
      () =>
          _i1022.GetProductDetailsUseCase(gh<_i673.ProductDetailsRepository>()),
    );
    gh.factory<_i338.ProductDetailsCubit>(
      () => _i338.ProductDetailsCubit(gh<_i1022.GetProductDetailsUseCase>()),
    );
    return this;
  }
}
