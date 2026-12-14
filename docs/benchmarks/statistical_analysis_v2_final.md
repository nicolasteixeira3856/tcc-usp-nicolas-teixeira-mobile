# Resultados estatísticos da campanha final — plano 0017

Este relatório consolidou os cinco indicadores da comparação entre código próprio em pacote único e em múltiplos pacotes. Foram utilizados exclusivamente os arquivos finais de 0012/0023, após as auditorias de cold start, memória e navegação. O piloto, a calibração, o emulador histórico e os aquecimentos não integraram as estimativas principais. A análise não executou builds, comandos no aparelho ou aquisição adicional.

Os valores completos estão no [resumo calculado](../../artifacts/data/refactor/0017/analysis-01/summary.json), nas [observações](../../artifacts/data/refactor/0017/analysis-01/observations.csv), nos [pares, incluindo aquecimentos](../../artifacts/data/refactor/0017/analysis-01/pairs.csv) e nas [médias por sessão](../../artifacts/data/refactor/0017/analysis-01/sessions.csv). O [manifesto combinado](../../artifacts/data/refactor/0023/audit-conditions-01/combined_manifest.json), SHA-256 `c6f1e27e3ef8bfec9d7e659738cbb661c191453cc1c6e67c320e1d40a64e20f7`, identificou os lotes e suas configurações. A [composição dos APKs](../../artifacts/data/refactor/0017/apk-01/apk_analysis.json) foi reconciliada separadamente. A metodologia para a redação consta de [methodology_v2_final.md](methodology_v2_final.md).

## Amostra e estimador

Foram contabilizadas 432 tentativas válidas em 40 sessões completas: 144 observações de aquecimento e 288 observações retidas, correspondentes a 144 pares. Nenhuma observação foi eliminada por magnitude, sinal, dispersão ou conveniência da interpretação. Uma preparação de navegação interrompida antes de qualquer observação permaneceu identificada no histórico e não foi contada como sessão adicional da amostra.

| Coletor | Sessões | Tentativas, com aquecimento | Aquecimentos excluídos, observações | Observações retidas por variante | Pares retidos |
|---|---:|---:|---:|---:|---:|
| Build | 8 | 48 | 16 | 16 | 16 |
| Cold start | 12 | 144 | 48 | 48 | 48 |
| Memória | 8 | 96 | 32 | 32 | 32 |
| Navegação | 12 | 144 | 48 | 48 | 48 |
| Total | 40 | 432 | 144 | 144 | 144 |

O APK foi produzido pelas observações de build; portanto, não correspondeu a um quinto coletor nem acrescentou lançamentos ou sessões à tabela. Foram preservados 48 artefatos universais, incluindo os 16 aquecimentos, e examinados também o par binário de execução e os dois diagnósticos arm64 já disponíveis.

A diferença foi definida como **múltiplos pacotes menos pacote único**. Valores positivos indicaram maior custo medido na variante de múltiplos pacotes. Conforme o [plano analítico congelado](protocol_v2_analysis.md), primeiro se calculou a diferença de cada par; depois, a média das diferenças de cada sessão. A estimativa principal foi a média dessas médias, com peso igual para cada sessão completa. O IC pontual de 95% foi calculado por `média(d_j) ± t(0,975; k−1) × s_d / √k`, com desvio padrão amostral entre as `k` médias de sessão.

As repetições individuais não foram tratadas como unidades independentes para o IC. O intervalo pressupôs médias de sessão aproximadamente normais e independentes, condicionalmente ao ambiente. Esses pressupostos não foram demonstrados pelo pareamento, pelo repouso ou pela reinstalação; a influência observada em memória reforçou a cautela. O mínimo prévio de seis sessões para apresentar IC principal foi atendido em todos os quatro indicadores estocásticos.

As médias por variante na tabela seguinte também receberam peso igual por sessão. Como cada sessão de uma mesma métrica teve o mesmo número de pares retidos, elas coincidiram com as médias das observações dessa variante. A diferença relativa descritiva foi `100 × (média_múltiplos / média_único − 1)`. O denominador foi a média da variante de pacote único; não se calculou média de percentuais por par nem IC adicional para a razão.

## Estimativas principais

| Indicador | Pacote único, média | Múltiplos pacotes, média | Diferença | IC pontual 95% da diferença | Diferença relativa descritiva | Unidade |
|---|---:|---:|---:|---|---:|---|
| Tempo de build | 35,806234 | 36,060123 | +0,253889 | [−0,165128; +0,672906] | +0,709064% | s |
| Cold start do processo | 125,145833 | 125,770833 | +0,625000 | [−3,415914; +4,665914] | +0,499417% | ms |
| TOTAL PSS no catálogo pronto | 246,814016 | 252,389920 | +5,575904 | [−7,361820; +18,513628] | +2,259152% | MB |
| Navegação até callback pós-frame | 12,205292 | 12,575563 | +0,370271 | [−2,012155; +2,752697] | +3,033691% | ms |

Os quatro intervalos incluíram diferenças negativas e positivas. A evidência delimitou a magnitude e a incerteza no cenário estudado; não estabeleceu equivalência, não inferioridade, imperceptibilidade ou ausência de penalidade material. Não foi definida uma margem prática após os resultados. Os ICs foram pontuais por métrica, sem alegação de cobertura simultânea de 95% para o conjunto ou escolha de um indicador vencedor.

No APK universal, foram observados **49.363.818 bytes (49,363818 MB)** para pacote único e **49.448.754 bytes (49,448754 MB)** para múltiplos pacotes. A diferença exata foi **84.936 bytes (0,084936 MB; +0,172061%)**, com pacote único como denominador. O tamanho permaneceu constante dentro de cada variante em todos os 24 builds, incluindo aquecimentos. Não foi produzido teste ou IC sobre essas repetições de tamanho.

## Descrição das observações retidas

Os desvios padrão abaixo foram amostrais e descreveram a dispersão das observações individuais. Eles não substituíram o desvio padrão entre médias de sessão utilizado no IC principal. As medianas, os quartis inclusivos e os extremos foram preservados no resumo calculado; o arredondamento desta tabela foi apenas editorial.

| Indicador | Variante | n | Mediana | Desvio padrão | Mínimo | Máximo | Unidade |
|---|---|---:|---:|---:|---:|---:|---|
| Build | Pacote único | 16 | 35,745182 | 0,524911 | 35,109208 | 36,917238 | s |
| Build | Múltiplos pacotes | 16 | 36,009143 | 0,422571 | 35,475562 | 36,930358 | s |
| Cold start | Pacote único | 48 | 124,000000 | 8,994063 | 103,000000 | 140,000000 | ms |
| Cold start | Múltiplos pacotes | 48 | 121,000000 | 11,836186 | 105,000000 | 152,000000 | ms |
| PSS | Pacote único | 32 | 252,344832 | 31,363667 | 74,971136 | 253,548544 | MB |
| PSS | Múltiplos pacotes | 32 | 252,410880 | 0,562984 | 251,210752 | 253,555712 | MB |
| Navegação | Pacote único | 48 | 11,491000 | 4,738451 | 5,566000 | 24,374000 | ms |
| Navegação | Múltiplos pacotes | 48 | 13,354000 | 4,643965 | 6,491000 | 21,197000 | ms |

Em memória, a média de pacote único foi afetada pela observação `memory-v2-s01 / final-002`, de 74,971136 MB. O [bruto correspondente](../../artifacts/data/benchmark_runs_v2_1/assisted-20260906/final/memory-v2-s01/commands/00255-meminfo.stdout.log) registrou `TOTAL PSS = 73214 KiB`, PID 6136 e o identificador correto do aplicativo. Sua conversão foi `73214 × 1024 / 1.000.000 = 74,971136 MB`. O mesmo relatório Android apresentou `Graphics = 0`; isso documentou a composição reportada naquele instante, sem identificar a causa do valor nem provar ausência física de alocações gráficas.

A [auditoria de memória](memory_audit_v2.md) confirmou prontidão, imagens visíveis decodificadas e espera de aproximadamente dez segundos antes da consulta. A observação não foi erro de unidade ou de transcrição e não apresentou uma condição de invalidação prevista identificada. Por isso, foi conservada. A revisão dirigida desse extremo também reconciliou o total e os componentes do relatório Android. O par apresentou diferença de +176,239616 MB e contribuiu para a diferença média de +43,857152 MB na primeira sessão, enquanto as demais médias de sessão ficaram entre −0,338432 e +0,852992 MB. Essa influência tornou fortemente incerta a aproximação normal das médias com apenas oito sessões. O IC t de PSS foi mantido como aproximação condicional prevista, cuja cobertura nominal não é garantida por esses dados; não se atribuiu a diferença exclusivamente à organização em pacotes, ao coletor de lixo ou ao sistema gráfico.

## Precisão e sensibilidades previstas

O piloto fixou metas heurísticas de meia largura para dimensionamento, sem interpretá-las como tolerâncias práticas ou limiares perceptivos. A precisão obtida foi confrontada com essas metas após a conclusão do calendário, sem alteração de `n`.

| Indicador | Meta prévia de meia largura | Meia largura final | Meta atingida na análise final |
|---|---:|---:|---|
| Build | 1 s | 0,419017 s | Sim |
| Cold start | 10 ms | 4,040914 ms | Sim |
| PSS | 1 MB | 12,937724 MB | Não |
| Navegação | 2 ms | 2,382426 ms | Não |

A limitação de precisão foi especialmente pronunciada em PSS. Metas alcançadas não provaram relevância prática; metas não alcançadas não autorizaram reposição seletiva ou ampliação oportunista da amostra. O dimensionamento usou um piloto de três sessões por métrica e restrição prévia de oito a doze sessões finais; sua incerteza já havia sido reconhecida no relatório do piloto.

Foram executadas as duas sensibilidades pré-especificadas. A primeira retirou uma sessão por vez somente para descrever influência. A segunda agregou sessões completas cronologicamente adjacentes em blocos de duas e recalculou o IC com no mínimo três blocos. Nenhuma sessão foi omitida por quantidade ímpar; a estimativa principal continuou utilizando todas as sessões completas.

| Indicador | Faixa da média ao retirar uma sessão por vez | Blocos adjacentes | IC 95% na sensibilidade por blocos | Unidade |
|---|---|---:|---|---|
| Build | [+0,163136; +0,372959] | 4 | [−0,506344; +1,014122] | s |
| Cold start | [−0,500000; +1,431818] | 6 | [−5,095387; +6,345387] | ms |
| PSS | [+0,107154; +6,420809] | 4 | [−11,600700; +22,752508] | MB |
| Navegação | [−0,024455; +1,190773] | 6 | [−2,091704; +2,832246] | ms |

A retirada diagnóstica da primeira sessão de memória produziu +0,107154 MB. Esse número não foi adotado como resultado alternativo principal e não justificou descartar a sessão. Os intervalos em blocos também incluíram zero, sem estabelecer equivalência nem eliminar dependência residual. Em navegação, o bloco formado por s03 e s04 atravessou os períodos de aquisição; ele foi conservado conforme a regra de adjacência cronológica, mas sua interpretação como avaliação de dependência local ficou limitada pela interrupção entre esses períodos.

## Ordem, evolução temporal e condições de navegação

Os pares foram mantidos em ordem temporal nos derivados. A primeira variante alternou deterministicamente entre pares, incluindo aquecimentos; não houve randomização. A comparação descritiva por ordem foi realizada sem teste adicional e sem exclusão de uma das ordens.

| Indicador | Diferença média quando pacote único foi primeiro | Pares nessa ordem | Diferença média quando múltiplos pacotes foi primeiro | Pares nessa ordem | Unidade |
|---|---:|---:|---:|---:|---|
| Build | +0,018815 | 8 | +0,488963 | 8 | s |
| Cold start | +1,791667 | 24 | −0,541667 | 24 | ms |
| PSS | −0,109184 | 16 | +11,260992 | 16 | MB |
| Navegação | −0,602667 | 24 | +1,343208 | 24 | ms |

A observação extrema de PSS ocorreu em um par iniciado por múltiplos pacotes e influenciou também o resumo dessa ordem. A diferença entre ordens não isolou um efeito causal da sequência. No cold start, as cinco primeiras médias de diferenças de sessão foram negativas e, posteriormente, houve predominância de valores positivos. Em build e navegação, as diferenças entre sessões mudaram de sinal. Esses padrões descreveram a sequência observada; não demonstraram independência, ausência de deriva ou um mecanismo térmico específico, nem motivaram ajuste retrospectivo do estimador.

As três primeiras sessões de navegação foram adquiridas sob 2.0.1, com temperaturas de bateria entre 21,4 e 22,0 °C. As nove restantes foram adquiridas em outro período sob a [emenda 2.0.2](temperature_0023_amendment.md), entre 18,7 e 20,9 °C. As faixas reuniram as leituras antes e depois das tentativas, incluindo aquecimentos. A emenda retirou somente o piso de 20 °C após uma preparação interrompida a 19,2 °C e antes das nove sessões restantes; o teto de 35 °C e o estado térmico permitido foram mantidos.

A separação temporal e a mudança de condição foram preservadas no [relatório de navegação](navigation_audit_v2.md) e nos campos de período, protocolo e configuração dos derivados. As primeiras três diferenças de sessão foram negativas; na continuação, os sinais variaram. Período, temperatura, caches persistentes e uso entre períodos não foram isolados experimentalmente entre si. Não se atribuiu à temperatura uma diferença causal nem se realizou inferência adicional separando os períodos após observar os resultados.

## Composição do APK e builds

A auditoria de composição reabriu 52 APKs e reconciliou integralmente payloads e regiões do contêiner. O total foi decomposto em regiões disjuntas, sem somar simultaneamente conteúdo compactado e não compactado. As 67 entradas de cada build universal coincidiram, em conteúdo, payload compactado e cabeçalhos locais, com o APK de execução da mesma variante. Os 24 builds de cada variante tiveram 24 hashes distintos; as diferenças perante o respectivo binário de execução ficaram no APK Signing Block. A análise não realizou verificação criptográfica das assinaturas e não afirmou identidade byte a byte dos APKs inteiros.

| Região do APK universal | Pacote único, bytes no APK | Múltiplos pacotes, bytes no APK | Diferença, bytes |
|---|---:|---:|---:|
| Motor Flutter | 32.888.708 | 32.888.708 | 0 |
| Código Dart AOT | 16.009.580 | 16.091.500 | +81.920 |
| Assets Flutter | 122.340 | 125.356 | +3.016 |
| Código Android DEX | 235.441 | 235.438 | −3 |
| Manifesto e tabela de recursos | 9.090 | 9.088 | −2 |
| Cabeçalhos locais ZIP | 66.379 | 66.384 | +5 |
| Demais payloads e regiões | 32.280 | 32.280 | 0 |
| Total | 49.363.818 | 49.448.754 | +84.936 |

O acréscimo de AOT no universal foi localizado em `libapp.so` de `armeabi-v7a` (+16.384 bytes) e `x86_64` (+65.536 bytes). O tamanho de `libapp.so` em `arm64-v8a` permaneceu igual entre variantes, com hashes de conteúdo diferentes. Assim, a diferença de tamanho universal não foi transportada como se fosse a diferença física de AOT na ABI do aparelho.

Os +3.016 bytes de assets Flutter foram localizados na entrada `assets/flutter_assets/NOTICES.Z`: 112.107 e 115.123 bytes compactados. Os tamanhos da entrada após a descompactação ZIP foram 114.043 e 117.529 bytes; isso ainda correspondeu ao arquivo `NOTICES.Z`, não necessariamente ao texto descomprimido de todas as licenças. Não se interpretou esse acréscimo como código funcional. Não foram encontradas outras bibliotecas nativas além de `libflutter.so` e `libapp.so`. O [CSV de entradas](../../artifacts/data/refactor/0017/apk-01/apk_entries.csv) e o [CSV por categoria](../../artifacts/data/refactor/0017/apk-01/runtime_composition.csv) preservaram a decomposição completa e os hashes.

Os dois diagnósticos arm64, adquiridos anteriormente com `--analyze-size`, permaneceram separados do APK universal e das durações principais de build. Seus APKs tiveram 17.120.856 e 17.123.872 bytes. Ambos tiveram `libapp.so` de 5.112.720 bytes, com conteúdo diferente entre variantes; dentro de cada variante, o conteúdo AOT arm64 do diagnóstico coincidiu com o do binário de execução.

| Atribuição AOT do diagnóstico arm64 | Pacote único | Múltiplos pacotes | Unidade |
|---|---:|---:|---|
| Arquivo AOT | 5.112.720 | 5.112.720 | bytes |
| Total atribuído na árvore | 5.070.528 | 5.078.544 | bytes |
| Residual não atribuído | 42.192 | 34.176 | bytes |
| Código próprio atribuído | 51.248 | 56.558 | bytes |

A árvore de atribuição utilizou valores explícitos ou a soma de descendentes quando o valor do nó não estava disponível, sem dupla contagem de pais e filhos. O residual foi declarado, sem atribuição presumida a padding, metadados ou código próprio. A atribuição interna não correspondeu a uma mensuração física isolada de cada pacote. A proximidade dos totais e a presença de um motor comum não demonstraram causalidade exclusiva de tree shaking ou superioridade arquitetural geral.

## Verificação e alcance das conclusões

O [script de análise](../../artifacts/scripts/analyze_campaign_0017.py) verificou 1.846 fontes efetivamente consumidas. Foram reextraídos o tempo em nanossegundos dos recibos de build, `TotalTime` das saídas Android, PSS em KiB dos relatórios integrais e latências em microssegundos dos eventos de navegação. Os resultados principais, razões e sensibilidades coincidiram exatamente com o cálculo canônico e com a análise preliminar de 0023. As verificações independentes usaram uma implementação vetorizada separada da fórmula, e os 19 testes cobriram unidades, pareamento, elegibilidade, pesos de sessão, limites inferenciais e preservação de saídas anteriores.

Todas as conversões preservaram os números originais: `MB = bytes / 1.000.000`; para PSS, `bytes = KiB × 1024`. A análise utilizou NumPy 2.5.2 e SciPy 1.18.1, conforme o ambiente congelado. Os arquivos de agosto e os manifestos anteriores permaneceram históricos.

Os resultados descreveram estas duas implementações, este host, este aparelho, a versão fixada de Flutter e as janelas instrumentadas. Build não mediu produtividade; APK não mediu instalação ou memória; cold start não mediu catálogo pronto; PSS não mediu platô, pico ou memória de pacote; navegação não mediu apresentação física, rasterização concluída, fim da animação ou disponibilidade remota. A influência em memória, os dois períodos de navegação, a alternância determinística e as poucas sessões condicionaram as conclusões. Nenhuma aquisição adicional foi identificada como indispensável pelas auditorias e análises; não se propôs recoleta em razão de sinal desfavorável ou intervalo amplo.

Este relatório fornece números e limites para 0018/0019. A [planilha editável](../../artifacts/charts/refactor-0017/outputs/plan-0017/Analise_benchmarks_0017.xlsx), a prova Word, os dez ensaios de edição e a revisão visual das cinco páginas completam a verificação documental. As figuras no Word contêm tabelas internas de valores; o dataset completo e as fórmulas de análise permanecem no XLSX principal.
