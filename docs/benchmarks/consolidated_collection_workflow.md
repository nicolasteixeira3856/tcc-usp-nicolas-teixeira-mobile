# Coleta concentrada assistida e recuperação

**Estado em 7 set. 2026:** aquisição e auditoria combinada concluídas: **40 sessões, 432 tentativas incluindo aquecimentos e 144 pares retidos**, sem erro identificado na auditoria. As nove sessões restantes de navegação terminaram em `continuation-20260907-recovery01`, com 108 tentativas e 36 pares retidos. O cleanup físico foi conferido, o brilho foi restaurado para 204 e o telefone foi liberado. A continuação 0023 está **Concluída**, com diagnósticos locais de APK e verificações técnicas aprovados; consultar o dossiê. 0012 também está **Concluído**, conforme o dossiê de encerramento. Não há nova coleta prevista nesse calendário.

O modo assistido aprovado substituiu a autorização anterior de controle autônomo de energia e interface: **não iniciar auxiliar de energia, mover mouse, controlar a interface do computador nem aceitar popups pelo agente**. Na aquisição executada, os comandos de coleta e instalação dos dois APKs por ADB couberam ao agente; avisos e telas ficaram com o autor. Este contrato permanece como referência para eventual execução futura autorizada, sem iniciar ou repetir o calendário encerrado. Os scripts, testes e o impedimento da tentativa anterior permanecem no dossiê de 0012, com cópias das fontes anteriores.

## Uma campanha, depois trabalho com arquivos

0012 reúne preparação, validações técnicas necessárias, build, tamanho/composição do APK, cold start, memória, navegação, auditoria de integridade e encerramento. Sua autorização cobre a sequência inteira; não pedir novo input para cada métrica ou sessão. Os planos 0013–0015 auditam arquivos; 0017 analisa e gera gráficos; 0018–0022 trabalham na redação, formatação e entrega. Nenhum deles inicia novas medições isoladas.

Build e tamanho/composição usam o computador, sem exigir telefone. A aquisição física foi concentrada em dois períodos: o checkpoint de 6 set. preserva 31 sessões, incluindo navegação s01–s03; a retomada completou s04–s12 no período seguinte. Não descrever a janela como ininterrupta ou pressupor identidade de caches/ambiente entre dias. Executar uma carga experimental por vez. O telefone já foi liberado após a conferência e o cleanup; diagnósticos, análise, Word e commit não exigem mantê-lo conectado.

O [manifesto 2.0.0](../../artifacts/data/refactor/0011/frozen_manifest.json), seus documentos, configurações, instrumentos e o piloto de 0011 permanecem preservados. A emenda operacional 2.0.1 identificou a coordenação assistida e a parada global antes das primeiras 31 sessões. A [emenda térmica 2.0.2](temperature_0023_amendment.md), autorizada pelo autor e congelada antes da recuperação, retirou somente o piso de 20 °C para navegação s04–s12. Calendário, amostra, aquecimentos, caches, par binário e análise permaneceram como base. Preservar as versões e a diferença térmica entre os períodos; o dossiê de 0023 relaciona seus manifestos. Se um arquivo congelado precisar mudar, preservar a versão anterior e emitir sucessor verificável; não atualizar hashes antigos para ocultar a mudança.

As auditorias 0013–0015 estão concluídas, além de 0012 e 0023. A [auditoria de navegação](navigation_audit_v2.md) confirmou 12 sessões e 48 pares retidos, mantendo os dois períodos identificados. A análise de 0017 consolidou os cinco indicadores, com 40 sessões, 144 pares retidos, cálculos reproduzidos e 52 APKs reconciliados, sem indicação de recoleta. Os [resultados finais](statistical_analysis_v2_final.md) e a [metodologia executada](methodology_v2_final.md) fundamentaram 0018, já concluído no Word. 0019 concluiu Resultados e Discussão no Word, com seis gráficos editáveis, duas tabelas, quatro fontes adicionais e prova de 28 páginas conferida. 0020 concluiu Resumo, Conclusão e referências, com 237 palavras no Resumo, 34 chamadas e vinte fontes reconciliadas. O Word manteve 28 páginas e os objetos editáveis. 0021 concluiu a formatação no Word com 26 páginas, Introdução em 2–3, seis gráficos editáveis e todas as páginas conferidas. O e-mail do orientador permanece como placeholder expressamente autorizado, e o FDE está pendente. 0022 concluiu a auditoria e o pacote local para revisão do orientador: 24 verificações de rastreabilidade e 2.629 comparações na reprodução numérica isolada aprovadas. A auditoria final identifica os arquivos e as pendências acadêmicas. A sequência técnica terminou, sem plano executável ou recoleta indicada; e-mail real, FDE e avaliação acadêmica continuam a cargo do autor e do orientador antes do depósito.

## Coordenação necessária em 0012

| Recurso | Contrato de implementação e verificação |
|---|---|
| Execução serial | Coordenar os coletores existentes por comandos sequenciais ou invocador simples. Respeitar exclusividade e travas de lote. Não lançar calendários em paralelo nem exigir um orquestrador complexo, GUI ou auxiliar de energia. |
| Registro persistente | Salvar campanha, protocolo/emenda, comandos, horários, processos próprios, sessão/tentativa, etapas completas, pendentes e erro. Usar gravações atômicas nas transições; a retomada não depende apenas da conversa. |
| Instalação por ADB | Instalar somente o par binário previsto. Quando o comando aguardar aceite, avisar o autor pelo chat antes do timeout. Registrar aviso, resposta e resultado efetivo; a mensagem de aceite não substitui a verificação da instalação. |
| Avisos ao autor | Informar início dos blocos, andamento relevante e ação humana necessária. Nas transições bem-sucedidas, continuar sem novo input. Não usar mouse, screenshots contínuos ou ferramentas de GUI para acompanhar a coleta. |
| Parada global | O primeiro impedimento ou observação inválida impede a próxima tentativa, sessão ou métrica. Preservar os arquivos, registrar o erro e encerrar a campanha. |
| Encerramento | Encerrar somente recursos próprios em sucesso, erro ou cancelamento. Restaurar somente alterações temporárias realmente feitas e registrar seu resultado. Não iniciar ou exigir um guard de energia nesta retomada. |

O executor preservado de 0011 continua depois de `failed_observations` e não satisfaz a parada global solicitada. Esse comportamento foi corrigido e validado nos sucessores `artifacts/scripts/session_0012.py` e `artifacts/scripts/campaign_0012.py`, congelados antes dos dados finais; consultar as evidências no dossiê assistido. Preservar os executores congelados. Qualquer correção posterior exige sucessor identificável e verificação pertinente; não repetir piloto ou validações de energia/GUI sem necessidade do modo vigente.

## Responsabilidades no modo assistido

O autor acompanha a tela do computador e do celular. Quando houver necessidade de desbloqueio, autorização de depuração, encerramento de espelhamento ou aceite de instalação, o agente informa a ação pelo chat. Não há autorização nesta retomada para o agente controlar janelas, mover o mouse, acionar Running Devices, inserir credenciais ou aceitar popups. Também não se iniciam scripts para impedir suspensão ou bloqueio do computador.

A ausência dessas automações não é um bloqueio técnico do modo assistido. Os comandos de benchmark, verificações por leitura, instalações por ADB e interações instrumentais previstas nos coletores continuam no escopo. Preservar as configurações preexistentes e aplicar somente os controles explicitamente definidos no protocolo sucessor. Não declarar que o autor corrigiu brilho, bloqueio ou outro estado sem verificar a condição necessária à coleta.

## Instalações, avisos e espelhamento

Tratar cada instalação durante a preparação, com prazo finito registrado. O agente pode iniciar `adb install` e acompanhar o resultado. Se houver espera de confirmação, avisar no chat qual variante está sendo instalada e que o aceite precisa ser feito pelo autor no aparelho ou na interface que ele escolher. A campanha aguarda somente dentro do prazo definido; aceites humanos não são uma autorização nova para coletar cada métrica.

Depois do aceite, conferir o código de saída e os hashes da instalação. Não reiniciar instalações indefinidamente nem substituir o APK congelado por conveniência. Se o prazo terminar, a instalação falhar ou o autor não conseguir resolver o aviso, interromper toda a campanha e registrar a etapa e a ação necessária. Autenticação ou alteração de proteção global ficam fora da automação.

**Conferir a ausência de streaming antes dos aquecimentos e medições**, por leitura dos sinais disponíveis. Se o espelhamento estiver ativo, informar o autor, aguardar seu encerramento dentro da preparação e conferir novamente. Não acionar a GUI para fechá-lo. Minimizar ou esconder uma aba não comprova que o streaming terminou; falta de evidência de encerramento impede aquela preparação.

O espelhamento transmite vídeo e utiliza um codificador no aparelho. Por inferência técnica, pode disputar processamento, USB e condições térmicas. Registrar seu estado e os horários das intervenções humanas pertinentes; depois cumprir preflight, descanso e aquecimentos previstos. Espelhamento ou interação inesperada durante uma observação invalida a janela e interrompe a campanha. [Documentação Android de dispositivos e espelhamento](https://developer.android.com/studio/run/device).

## Parada e retomada de campanha interrompida

Espera ambiental limitada e aceite humano solucionável na preparação são estados previstos. Timeout, instalação malsucedida, perda do dispositivo, bloqueio que impeça prosseguir, divergência de hashes, falha instrumental ou observação inválida exigem **parada da campanha inteira**. Não seguir para outra métrica para ocultar o impedimento. Não medir enquanto se aguarda uma intervenção que pertence à preparação.

Preservar dados parciais, inválidos e aquecimentos. Registrar, no mínimo:

- campanha, versão/emenda, métrica, sessão, par, variante e última transição concluída;
- comando, saída, timeout, stdout/stderr e horários; aviso ao autor e resposta, sem conteúdo pessoal alheio;
- erro observado, causa confirmada ou hipótese explicitamente separada;
- tentativas consumidas, sessões completas, sessão interrompida e tarefas não iniciadas;
- recursos próprios encerrados, configurações realmente alteradas/restauradas e restauração pendente;
- ação concreta necessária, responsável e comando/input para retomada.

Retomar somente depois de resolver o impedimento e repetir o preflight. Não sobrescrever lotes nem reiniciar tentativas consumidas. A sessão parcialmente executada permanece excluída da inferência primária; marcar suas posições restantes como não executadas e seguir apenas sessões futuras previstas, conforme a emenda de recuperação. Preparação que falhou antes de qualquer observação pode receber novo registro de preparação para o mesmo lugar no calendário, preservando o erro. Se restarem menos sessões completas que o mínimo analítico, registrar a limitação descritiva prevista ou justificar separadamente uma recoleta; não criar reposições implícitas.

Se a conclusão depender de ação humana indispensável ainda pendente, usar `pending_review/` com ação, motivo e responsável. Outros bloqueios objetivos ficam registrados como `Bloqueado`. 0012 e 0023 estão concluídos, com aquisição, auditoria, diagnósticos e documentação aprovados. Os registros das campanhas interrompidas continuam com seus estados históricos.

## Recoleta posterior concentrada

Uma auditoria ou análise pode revelar dados faltantes, invalidez instrumental, erro de configuração ou incerteza que mereça discussão. Primeiro distinguir erro de extração/cálculo, corrigível nos arquivos existentes, de insuficiência que exige nova aquisição. Incerteza ampla e achado desfavorável são resultados possíveis; não repetir apenas para reduzir um IC até ele excluir zero, obter significância ou favorecer uma variante.

Todos os achados ficam em um registro comum, inicialmente no dossiê de 0012, com métrica, evidência, causa, impacto, correção sem aparelho possível ou não e pendência de decisão. Completar as auditorias independentes de **todas** as métricas antes de propor nova campanha. Suspender apenas conclusões dependentes dos dados comprometidos; continuar verificações de arquivos e tarefas editoriais independentes autorizadas.

O registro comum incorporou os resultados de 0017: os cinco indicadores foram examinados e não se identificou necessidade objetiva de aquisição adicional. A leitura PSS de 74,971136 MB foi confirmada nos brutos e conservada; sua influência e a cobertura incerta do IC condicional são limitações analíticas, não critérios retrospectivos de invalidação. As metas heurísticas de precisão de PSS e navegação não foram atingidas. Isso e a inclusão de zero nos quatro ICs não motivaram reposição, aumento de amostra ou nova campanha. As diferenças térmicas e temporais da navegação permaneceram documentadas.

Se uma nova aquisição for necessária, criar **um único plano de recoleta consolidada** com o próximo número livre; 0023 já identifica a continuação executada. Esse plano agrupa todas as métricas afetadas, inclusive diagnósticos e validações físicas necessárias, e torna-se dependência dos planos afetados mesmo que tenha número maior. Atualizar índice, mensagem de continuidade e mapa de dados antes da execução. Não criar agora uma recoleta sem problema conhecido, nem reabrir 0016.

Antes dos novos dados, justificar motivo, escopo, novos lotes, número máximo de tentativas, parada, uso ou exclusão dos dados anteriores e análise apropriada. Preservar a amostra anterior; marcar decisões tomadas após seus resultados como tais. Mudança de código, protocolo, cenário ou aparelho exige versão e avaliação de comparabilidade. Uma extensão amostral posterior não herda automaticamente o caráter confirmatório do plano inicial. Autorizar esse único plano cobre a campanha necessária; identificar atuação humana somente quando indispensável para realizá-la.

O registro da reorganização e a correspondência dos planos anteriores estão no dossiê desta revisão.

**Histórico da interrupção e recuperação em 7 set. 2026:** a primeira preparação de s04 parou a 19,2 °C, antes de instalação ou observação. O erro e seu cleanup foram preservados. Após a decisão do autor de prosseguir no ambiente frio e o congelamento da emenda 2.0.2, o sucessor admitiu exclusivamente essa preparação comprovadamente vazia, em nova raiz; outras tentativas consumidas continuaram recusadas. As nove sessões terminaram e o telefone foi liberado. Não permanece pendência de aquecimento ou nova aquisição, e os registros anteriores não foram convertidos em sucesso.
