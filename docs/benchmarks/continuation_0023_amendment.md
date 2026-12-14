# Emenda de continuidade 0023 — versão 1.0.0

Decisão operacional registrada em 7 set. 2026, **depois dos dados das primeiras 31 sessões e antes das nove restantes**. O motivo é a disponibilidade do autor, que solicitou descanso em 6 set. e autorizou a retomada em 7 set. Não houve seleção motivada por direção dos efeitos, significância ou precisão.

O protocolo instrumental permanece **2.0.1**, com sua base científica 2.0.0 preservada. Esta emenda acrescenta coordenação e proveniência entre períodos, sem substituir configuração, calendário, coletor ou binários. A data/hora UTC e os hashes desta versão constam no manifesto de continuidade, congelado antes de qualquer observação restante. Hash é verificação de integridade, não assinatura ou aprovação acadêmica do autor.

## Origem e posições

A campanha `assisted-20260906` permanece `interrupted_review_required`, com erro `CampaignError:campaign_cancel_requested`, código de saída 1 e cancelamento preservado. Seu manifesto tem SHA-256 `744be10cbe029964c4354a8452976bc5dcb588f8a5e9abe5f5987a51f23a6066`. As 31 sessões completas e 324 tentativas foram verificadas no checkpoint de 0012 e novamente na entrada de 0023.

Somente `navigation-v2-s04` a `navigation-v2-s12` são permitidas. O descanso iniciado na sessão 04 anterior não consumiu observação ou executor; nenhum arquivo de lote dessa posição existia. Seu descanso será executado integralmente. Cada sessão mantém dois pares de aquecimento excluídos e quatro pares retidos. Nenhuma posição anterior pode ser reutilizada ou substituída.

A nova raiz é `artifacts/data/benchmark_runs_v2_1/continuation-20260907/`. O invocador `artifacts/scripts/continue_campaign_0023.py` utiliza o executor congelado `session_0012.py` e as funções de coordenação serial de `campaign_0012.py`, sem executar o calendário completo deste último. Recusa destino existente, evidência anterior nas posições restantes, alteração de fontes e tentativa de continuação automática. Não apaga travas alheias ou o cancelamento original. Subprocessos sintéticos verificam os caminhos de cancelamento, timeout, persistência e primeira falha.

## Períodos e condições

Navegação 01–03 pertence ao período iniciado em 6 set. 2026; 04–12 pertence à retomada em 7 set. O intervalo exato entre sessões será calculado dos horários registrados no manifesto combinado. Não se apresenta a janela como ininterrupta. O uso do aparelho e os caches no intervalo não foram monitorados; não se pressupõe igualdade do estado de caches ou ausência de atividades entre dias.

O preflight de retomada identificou o mesmo serial `XXXXXXXXXXX`, modelo SM-S948B, Android 16/API 36 e fingerprint configurado. Registrou uptime de 4.296.515,93 segundos, boot count 30 e boot ID no recibo. O uptime é compatível com ausência de reinício recente, mas não substitui um registro contínuo do intervalo. Bateria estava em 65%, temperatura em 20,4 °C, USB ativo e estado térmico 0. Condições serão verificadas novamente por sessão e observação conforme a configuração congelada.

O brilho inicial estava em **204**, divergente do valor interno **163** usado na campanha anterior. O autor autorizou explicitamente ajustar somente o brilho via ADB para 163 e restaurar 204 ao encerrar a etapa física. O comando e a leitura posterior de 163 foram registrados. Esses valores internos não são percentuais do controle de brilho. Modo manual 0 e opção preexistente de tela ligada durante carga 15 não foram modificados. Nenhuma observação ocorreu sob brilho divergente.

O autor mantém telas e aceita avisos de instalação. Não há auxiliar de energia, movimento de mouse, controle de GUI ou aceite automático de popups. O espelhamento estava ausente no preflight e será conferido pelo executor. Os mesmos APKs são reinstalados por sessão; aviso humano permanece dentro do timeout congelado de 120 s. Descanso prévio de 60 s, aquecimentos, marcos, espera, ordem e limites ambientais permanecem intactos. Testes, diagnósticos e auditoria pesada não concorrem com a medição física.

## Parada, cleanup e análise

A primeira falha, invalidez, cancelamento ou timeout encerra toda a continuidade, preservando estados, observações e logs. Não há reposição automática. Uma preparação impedida não autoriza pular de métrica. Serão encerrados apenas processos e encaminhamentos próprios e restaurado o brilho autorizado. A liberação do telefone exige conferência de arquivos físicos, ausência de processos/encaminhamentos próprios e leitura de restauração.

O manifesto combinado aponta para os 31 lotes antigos e nove novos em seus caminhos originais, identificando períodos e hashes. Os APKs ARM64 de `--analyze-size` são diagnósticos locais e não substituem os universais nem o par runtime. A auditoria e os diagnósticos usam sucessores de leitura, preservando os scripts congelados e o estado interrompido original.

A análise primária mantém diferenças pareadas médias por sessão, peso igual por sessão e IC pontuais de 95% do plano preservado. A pausa pode introduzir variabilidade ou efeito de período; pareamento não demonstra independência entre sessões. Não se acrescentam margem prática, TOST, não inferioridade ou hipótese nova. Não se exclui o primeiro período por conveniência. Qualquer comparação adicional entre períodos será exploratória e não substituirá a análise principal. IC amplo ou resultado desfavorável não determina recoleta.

## Evidências

Plano 0023, checkpoint anterior, preflight inicial, ajuste autorizado e preflight válido e [dossiê de 0023](../../artifacts/data/refactor/0023/).
