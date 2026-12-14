# Auditoria de memória — plano 0014

Concluída em 6 set. 2026, exclusivamente por arquivos da campanha assistida 2.0.1. Foram conferidas **oito sessões, 96 tentativas, 32 observações de aquecimento excluídas e 32 pares retidos (64 observações)**. Nenhuma observação inválida, sessão incompleta deste indicador ou lacuna de aquisição foi encontrada. Os 3.032 registros de comandos foram reconciliados.

Cada valor foi reextraído do `TOTAL PSS` no `dumpsys meminfo` integral e relacionado ao PID, APK, marcador de sucesso do catálogo, imagens visíveis decodificadas e confirmação pós-frame. O auditor verificou que a recepção do marcador no host precedeu a espera; não subtraiu relógios monotônicos de processos distintos. Calendário, ordem, aquecimentos, ambiente e registros de ausência de streaming foram conferidos com os hashes do congelamento e do checkpoint.

A espera registrada variou de 10,000614 a 10,001385 segundos. O intervalo do início dessa espera ao comando `meminfo` variou de 10,140418 a 10,217235 segundos. O segundo intervalo inclui o trabalho do coletor após a espera; não representa o instante exato da amostragem interna do Android. A espera fixa comprova cumprimento do protocolo, não um plateau ou estabilização empírica demonstrada por série temporal.

Os CSV preservam KiB e bytes: `bytes = KiB × 1024`; `MB = bytes / 1.000.000`. Não há conversão por simples mudança de rótulo de MiB. Diferenças múltiplos menos único e médias por sessão são derivados de conferência. As oito sessões são elegíveis e atendem ao mínimo de seis do plano analítico para a inferência em 0017; nenhuma inferência foi feita aqui.

PSS é uma leitura proporcional da memória do processo naquele estado, não pico, heap Dart ou memória exclusiva de um pacote. O mesmo aparelho e os mesmos artefatos delimitam a generalização. Prontidão controlada e espera fixa não eliminam toda variabilidade de sistema, coleta de lixo ou temperatura. A auditoria não comprova equivalência, isolamento físico ou ausência de penalidade material.

Dossiê e reprodução. Registro comum de lacunas. Não houve aquisição; a campanha global permanece pausada.
