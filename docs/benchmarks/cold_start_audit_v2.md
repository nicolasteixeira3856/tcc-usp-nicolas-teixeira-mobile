# Auditoria de cold start — plano 0013

Concluída em 6 set. 2026, exclusivamente sobre arquivos da campanha assistida 2.0.1. Não houve acesso ao aparelho nem aquisição.

Foram reconciliadas **12 sessões, 144 tentativas, 48 observações de aquecimento excluídas e 48 pares retidos (96 observações)**. Não houve invalidação, sessão incompleta deste indicador ou lacuna de aquisição identificada. Os 3.828 registros de comandos foram conferidos.

O auditor reextraiu `TotalTime` dos brutos de `am start -W` e confrontou os valores com os JSON, a ausência prévia de PID, `Status: ok`, `LaunchState: COLD`, identidade do APK, sequência, condições ambientais e ausência de streaming registrada antes/depois. Os hashes do congelamento e do checkpoint anterior permaneceram iguais. `WaitTime` foi preservado apenas como diagnóstico.

As 12 sessões listadas em `audit.json` são elegíveis para a análise previamente especificada. `pairs.csv` contém a diferença múltiplos menos único; `sessions.csv` contém médias por sessão para conferência. A disponibilidade de 12 sessões supera o mínimo de seis do plano analítico; não demonstra independência entre dispositivos ou precisão suficiente para qualquer afirmação. A inferência fica em 0017.

O indicador mede inicialização fria do processo com caches preservados; não mede aparelho recém-iniciado, catálogo pronto ou conteúdo remoto disponível. Repetições no mesmo aparelho e ordem alternada determinística não são amostragem de aparelhos nem randomização. As condições registradas não eliminam processos externos não observados. Nenhuma alegação de equivalência ou ausência de penalidade material é autorizada por esta auditoria.

Dossiê e fontes. Registro comum de lacunas. A campanha global permanece pausada; esta conclusão não encerra 0012.
