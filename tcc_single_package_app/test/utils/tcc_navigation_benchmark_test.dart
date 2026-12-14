import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:tcc_single_package_app/utils/tcc_navigation_benchmark.dart';
import 'package:tcc_single_package_app/utils/tcc_benchmark_session.dart';

void main() {
  setUp(() {
    TccBenchmarkSession.begin('unit_navigation');
  });
  Map<String, dynamic> decode(String value) =>
      jsonDecode(value.substring(TccNavigationBenchmark.marker.length))
          as Map<String, dynamic>;
  test('should ignore completion without a matching start', () {
    expect(TccNavigationBenchmark.completeFirstFrame(productId: 1), isNull);
  });
  test(
    'should correlate the product and use one monotonic clock without preload claims',
    () {
      TccNavigationBenchmark.start(productId: 1);
      final line = TccNavigationBenchmark.completeFirstFrame(productId: 1);
      if (!TccNavigationBenchmark.enabled) {
        expect(line, isNull);
        return;
      }
      final event = decode(line!);
      expect(event['event'], 'navigation_complete');
      expect(event['product_id'], 1);
      expect(event['run_id'], 'unit_navigation');
      expect(event['clock_id'], isNotEmpty);
      expect(event['pid'], greaterThan(0));
      expect(
        event['navigation_latency_us'],
        event['first_frame_monotonic_us'] - event['start_monotonic_us'],
      );
      expect(event['navigation_latency_us'], greaterThanOrEqualTo(0));
      expect(event.containsKey('data_preloaded'), isFalse);
      expect(TccNavigationBenchmark.completeFirstFrame(productId: 1), isNull);
    },
  );
  test(
    'should reject a mismatched product and consume the pending interval',
    () {
      TccNavigationBenchmark.start(productId: 1);
      final line = TccNavigationBenchmark.completeFirstFrame(productId: 2);
      if (TccNavigationBenchmark.enabled) {
        expect(decode(line!)['event'], 'navigation_invalid');
      } else {
        expect(line, isNull);
      }
      expect(TccNavigationBenchmark.completeFirstFrame(productId: 1), isNull);
    },
  );
}
