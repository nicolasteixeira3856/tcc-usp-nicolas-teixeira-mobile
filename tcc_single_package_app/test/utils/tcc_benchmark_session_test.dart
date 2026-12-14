import 'dart:async';
import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:tcc_single_package_app/utils/tcc_benchmark_session.dart';

void main() {
  test(
    'should preserve long Unicode events in bounded identifiable chunks',
    () {
      TccBenchmarkSession.begin('unit_chunks');
      final lines = <String>[];
      final record = runZoned(
        () => TccBenchmarkSession.emit('long_event', {'text': 'ação' * 600}),
        zoneSpecification: ZoneSpecification(
          print: (self, parent, zone, line) => lines.add(line),
        ),
      );
      if (!TccBenchmarkSession.enabled) {
        expect(record, isNull);
        expect(lines, isEmpty);
        return;
      }
      expect(lines.length, greaterThan(1));
      final parts = <String>[];
      for (var i = 0; i < lines.length; i++) {
        expect(utf8.encode(lines[i]).length, lessThanOrEqualTo(800));
        expect(lines[i], startsWith(TccBenchmarkSession.chunkMarker));
        final chunk =
            jsonDecode(
                  lines[i].substring(TccBenchmarkSession.chunkMarker.length),
                )
                as Map<String, dynamic>;
        expect(chunk['part'], i);
        expect(chunk['total'], lines.length);
        expect(chunk['run_id'], 'unit_chunks');
        expect(chunk['sequence'], 2);
        parts.add(chunk['payload'] as String);
      }
      expect(
        utf8.decode(base64Decode(parts.join())),
        record!.substring(TccBenchmarkSession.marker.length),
      );
    },
  );
}
