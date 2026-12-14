import 'package:flutter/services.dart';
import 'package:tcc_core/tcc_core.dart';
import 'package:flutter/material.dart';

import 'di/tcc_app_di.dart';
import 'router.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (TccBenchmarkSession.enabled) {
    final runId = await const MethodChannel(
      'br.usp.tcc/benchmark',
    ).invokeMethod<String>('runId');
    TccBenchmarkSession.begin(runId ?? '');
  }
  await configureTccAppDependencies();
  runApp(const TccMultiPackageApp());
}

class TccMultiPackageApp extends StatelessWidget {
  const TccMultiPackageApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      title: 'TCC Catálogo',
      theme: tccAppTheme,
      routerConfig: createTccAppRouter(),
    );
  }
}
