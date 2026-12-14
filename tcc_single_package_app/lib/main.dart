import 'package:flutter/services.dart';
import 'utils/tcc_benchmark_session.dart';
import 'package:flutter/material.dart';

import 'di/injection.dart';
import 'router.dart';
import 'widgets/tcc_theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  if (TccBenchmarkSession.enabled) {
    final runId = await const MethodChannel(
      'br.usp.tcc/benchmark',
    ).invokeMethod<String>('runId');
    TccBenchmarkSession.begin(runId ?? '');
  }
  await configureDependencies();
  runApp(const TccSinglePackageApp());
}

class TccSinglePackageApp extends StatelessWidget {
  const TccSinglePackageApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      title: 'TCC Catálogo',
      theme: TccTheme.light(),
      routerConfig: createRouter(),
    );
  }
}
