import 'dart:convert';
import 'dart:io';

/// Identidade e relógio únicos por processo; ativo apenas no build instrumental.
class TccBenchmarkSession {
  const TccBenchmarkSession._();
  static const enabled = bool.fromEnvironment('TCC_BENCHMARK_INSTRUMENTATION');
  static const controlledData = bool.fromEnvironment('TCC_BENCHMARK_DATA');
  static const snapshotSha256 = String.fromEnvironment('TCC_SNAPSHOT_SHA256');
  static const marker = 'TCC_BENCHMARK_EVENT|';
  static const chunkMarker = 'TCC_BENCHMARK_CHUNK|';
  static final Stopwatch _clock = Stopwatch()..start();
  static String? _runId;
  static String? _clockId;
  static int _sequence = 0;
  static int get nowUs => _clock.elapsedMicroseconds;

  /// O run_id chega pelo Intent Android; nenhum segredo integra esse contrato.
  static void begin(String runId) {
    if (!enabled) return;
    if (!RegExp(r'^[A-Za-z0-9_-]{1,80}$').hasMatch(runId)) {
      throw ArgumentError('run_id de benchmark inválido');
    }
    if (!controlledData ||
        !RegExp(r'^[0-9a-f]{64}$').hasMatch(snapshotSha256)) {
      throw StateError('Benchmark exige dados controlados e hash do snapshot');
    }
    _runId = runId;
    _clockId = '$pid-${DateTime.now().microsecondsSinceEpoch}';
    _sequence = 0;
    emit('session_start', {'controlled_data': controlledData});
  }

  static String? emit(String event, Map<String, Object?> fields) {
    if (!enabled) return null;
    if (_runId == null) {
      throw StateError('Sessão de benchmark não inicializada');
    }
    final record =
        '$marker${jsonEncode({...fields, 'schema_version': 2, 'event': event, 'run_id': _runId, 'pid': pid, 'clock_id': _clockId, 'sequence': ++_sequence, 'monotonic_us': nowUs, 'snapshot_sha256': snapshotSha256})}';
    // O Android observado corta mensagens longas; fragmentos ASCII ficam abaixo
    // de 800 caracteres e são remontados por execução, PID, sequência e parte.
    if (utf8.encode(record).length <= 800) {
      // ignore: avoid_print
      print(record);
    } else {
      final encoded = base64Encode(
        utf8.encode(record.substring(marker.length)),
      );
      final total = (encoded.length / 480).ceil();
      for (var part = 0; part < total; part++) {
        final end = ((part + 1) * 480).clamp(0, encoded.length);
        final chunk = jsonEncode({
          'run_id': _runId,
          'pid': pid,
          'sequence': _sequence,
          'part': part,
          'total': total,
          'payload': encoded.substring(part * 480, end),
        });
        // ignore: avoid_print
        print('$chunkMarker$chunk');
      }
    }
    return record;
  }
}
