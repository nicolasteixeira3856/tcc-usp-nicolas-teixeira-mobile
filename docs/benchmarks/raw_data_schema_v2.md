# Dicionário bruto v2

Relacionado ao [contrato de execução](protocol_v2.md). Todos os arquivos usam UTF-8; números são preservados sem arredondamento editorial. Valores ausentes são `null`, nunca zero fabricado. Falhas podem deixar campos opcionais ausentes, com `valid=false` e causa. A versão identifica significados distintos do esquema histórico.

| Arquivo/campo | Semântica |
|---|---|
| `batch.json` | `schema_version=2`, `protocol_version`, `phase` (validation/pilot/final), `batch_id`, métrica, UTC inicial/final, status e configuração integral/SHA. |
| `code_sha256` / `git_head` | Mapa caminho→SHA das fontes e instrumentos usados; HEAD é contexto adicional. |
| `snapshot_sha256` | SHA do manifesto de entradas, que por sua vez lista e verifica cada corpo. |
| `flutter`, `host`, `device` | Versões reais, sistema/CPU do host, serial/modelo/Android/ABIs, emulador e referências às saídas de resolução, densidade, energia e temperatura quando disponíveis. |
| `environment` | Política allowlist, nomes mantidos, número de variáveis descartadas; não contém valores. |
| `installed_apps` / `prepared_apps.json` | Caminho/SHA do APK instalado, fonte/flags/modo e caminho/SHA/bytes do artefato preparado. |
| `observation-<run_id>.json` | Cópia individual da observação também incluída no manifesto do lote. |
| `variant`, `pair_id`, `order_in_pair`, `warmup` | Variante, par dentro da fase, posição determinística e exclusão por aquecimento. Pares alternados não são randomizados. |
| `valid`, `invalid_reasons`, `included_in_final` | Resultado técnico da tentativa, causas e inclusão final. Desde 0011, `included_in_final` exige fase final, ausência de aquecimento e **sessão inteira completa**, incluindo aquecimentos válidos; uma contraparte inválida impede inclusão da sessão. Não é decisão de equivalência. |
| `command_index_start/end` | Intervalo inclusivo dos comandos pertencentes à observação, incluindo preparação e encerramento. |
| `absence_before_start`, `pid`, `apk_sha256` | Ausência confirmada de ambos os processos, PID posterior e binário correspondente à variante. |
| `device_condition_logs` | Referências a bateria/estado térmico antes da observação; não fabricam temperaturas ausentes. |
| `readiness`, `events` | Envelope e conteúdo descritos no protocolo. `events` pode faltar numa tentativa abortada; saídas logcat completas permanecem nos arquivos de comandos. |
| `commands/NNNNN-*.json` | argv completo, cwd, UTC, timeout, PID criado no host, exit code, elapsed_ns e hashes/referências a stdout/stderr integrais. |
| `server-requests.jsonl` | Sequência/UTC, endpoint, status, comprimento e hash dos corpos efetivamente servidos. É log do lote; correlacionar janelas UTC e comandos, sem tratá-lo como log autenticado por PID do app. |

| Métrica | Campos e unidades |
|---|---|
| Build/APK | `build_seconds = elapsed_ns / 1e9`; `bytes` inteiro; `artifact_mb = bytes / 1e6`; SHA separado. |
| Cold start | `total_time_ms` obrigatório, `this_time_ms` e `wait_time_ms` opcionais, `launch_state_reported` opcional. Os mesmos dados aparecem como diagnóstico na memória/navegação. |
| Memória | `total_pss_kib` obrigatório; `total_pss_bytes = total_pss_kib × 1024`; `total_pss_mb = total_pss_bytes / 1e6`. RSS tem campos equivalentes opcionais. `source_unit_label`, `interpreted_unit` e `parser` preservam a interpretação. |
| Navegação | `navigation_latency_us`, conversão `navigation_latency_ms = us / 1000`, início/fim/HTTP posterior em microssegundos do mesmo Stopwatch e `clock_id`. |

Os antigos `artifact_mb` e `total_pss_mb`, onde calculados por divisores 1024, significam MiB no histórico. Não foram renomeados nem recalculados em seus arquivos. O novo nome em schema 2 expressa MB decimal e exige sempre a leitura da versão. PSS, RSS, APK e heap Dart são grandezas distintas.

## Extensões do congelamento de 0011

As observações de 0010 conservam seus campos e estados originais; não atribuir os controles seguintes retroativamente a elas.

| Campo/arquivo | Semântica adicional |
|---|---|
| `batch_id` / `session_ids` | ID único da sessão operacional; configuração final enumera calendário fixo. Não é um novo dispositivo nem prova de independência. |
| `freeze_manifest_sha256` | SHA do manifesto congelado conferido antes da sessão final. O manifesto vincula configurações, fontes, snapshot, evidência piloto e plano analítico. |
| `session_complete` | Todas as tentativas previstas e aquecimentos válidos, sem falhas de sessão/limpeza/restauração. |
| `primary_session_eligible` | Observação retida pertencente a sessão completa. Pode ser verdadeira em piloto sem jamais tornar `included_in_final` verdadeiro. |
| `host.processor` | Nome, núcleos e processadores lógicos do host. `host_preflight_condition` e `host_condition` registram carga, janelas, UTC e GUID de energia. |
| `samples` / `cpu_percent` | Amostras de 3 s do `GetSystemTimes`; até aproximadamente 30 s para aguardar carga ≤20%, fora da janela da métrica. Não mede exclusividade durante toda a observação. |
| `device_preflight_condition`, `environment_before/after` | Bateria em %, temperatura de bateria em °C (valor Android/10), alimentação USB booleana e status térmico inteiro. Campos brutos permanecem nos logs. |
| `expected_device`, `expected_layout`, `runtime_apk_sha256` | Valores congelados de identidade/configurações, geometria/IDs e binários de execução. Ausência desses campos no rascunho de 0010 não comprova esse controle no passado. |
| `artifact.abis` | Lista ordenada de ABIs realmente encontradas nas entradas `lib/<abi>/*.so` do APK universal. |
| `memory_sample_at_utc` | UTC do host após a leitura principal de PSS; não é timestamp exato de amostragem no kernel. |
| `memory_later_diagnostic` | Exclusivo do piloto: espera adicional, UTC e segunda extração de PSS/RSS; não integra a amostra final. |
| `final-<metric>-execution.json` | Calendário executado, pausas de 60 s, comandos, tentativas/interrupções, sem reposição automática. |
| `analysis_<metric>.json` | Fontes por hash, pares, médias de sessão, diferença múltiplos−único, IC t pontual condicional, sensibilidade por blocos e dimensionamento quando piloto. |

O plano analítico usa segundos, ms e MB como unidades finais. Microssegundos, ns, bytes, KiB e rótulos originais continuam disponíveis. Valores nulos/ausentes em falhas não são preenchidos com médias, zero ou o valor da contraparte.
