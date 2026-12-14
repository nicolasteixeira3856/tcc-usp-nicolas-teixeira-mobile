package br.usp.tcc.singlepackage

import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        // Somente o bootstrap instrumental consulta esta identidade pública da execução.
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "br.usp.tcc/benchmark")
            .setMethodCallHandler { call, result ->
                if (call.method == "runId") result.success(intent.getStringExtra("tcc_run_id"))
                else result.notImplemented()
            }
    }
}
