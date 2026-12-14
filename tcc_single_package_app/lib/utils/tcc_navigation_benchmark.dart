import 'tcc_benchmark_session.dart';

/// Intervalo no mesmo Stopwatch, sem inferir prontidão a partir de um rótulo.
class TccNavigationBenchmark {
  const TccNavigationBenchmark._();
  static const enabled =
      TccBenchmarkSession.enabled &&
      bool.fromEnvironment('TCC_NAVIGATION_BENCHMARK');
  static const marker = TccBenchmarkSession.marker;
  static int? _productId;
  static int? _startUs;

  /// Última ação antes de pushNamed; não imprime dentro da janela.
  static void start({required int productId}) {
    if (!enabled) return;
    if (_startUs != null) {
      TccBenchmarkSession.emit('navigation_invalid', {
        'reason': 'overlapping_start',
      });
    }
    _productId = productId;
    _startUs = TccBenchmarkSession.nowUs;
  }

  /// Callback pós-frame do carregamento, antes de loadProduct.
  static String? completeFirstFrame({required int productId}) {
    if (!enabled || _startUs == null) return null;
    final endUs = TccBenchmarkSession.nowUs;
    final startUs = _startUs!;
    final expectedProduct = _productId;
    _startUs = null;
    _productId = null;
    if (expectedProduct != productId) {
      return TccBenchmarkSession.emit('navigation_invalid', {
        'reason': 'product_mismatch',
      });
    }
    return TccBenchmarkSession.emit('navigation_complete', {
      'product_id': productId,
      'start_monotonic_us': startUs,
      'first_frame_monotonic_us': endUs,
      'navigation_latency_us': endUs - startUs,
      'boundary': 'details_loading_post_frame_callback',
    });
  }
}
