# Plano analítico prévio — protocolo 2.0.0

Documento preparado em 0011 antes dos resultados finais. O manifesto de congelamento identificará seus bytes. Alterações posteriores exigem nova versão e registro do motivo, sem reescrever o plano anterior. O método de 0004 distingue estimação, não inferioridade e equivalência.

## Pergunta e estimandos

A comparação avalia os custos instrumentados de duas implementações funcionalmente equivalentes, com Clean Architecture, que diferem na organização do código próprio em um ou vários pacotes. O efeito reportado é **múltiplos pacotes menos pacote único**; valores positivos indicam maior custo. O escopo de inferência se restringe às condições, host, aparelho, versões e funcionalidades observadas. Não estima o efeito médio em todos os aplicativos Flutter ou aparelhos Android.

Os cinco indicadores principais são duração do comando de build em segundos, tamanho do APK universal em MB decimais, `TotalTime` do cold start em ms, `TOTAL PSS` no catálogo pronto em MB decimais e navegação até callback pós-frame em ms. O build gera os dois primeiros indicadores; não há um sexto indicador de produtividade. RSS, `WaitTime`, leituras tardias de memória, composição de APK, ordem e tendência são diagnósticos explicitamente separados.

## Unidade, pares e sessões

Cada par contém uma execução de cada variante. A ordem alterna deterministicamente, começando por pacote único no primeiro par de cada sessão e incluindo os pares de aquecimento na contagem. Isso controla parcialmente deriva de curto prazo, mas não constitui randomização. Cada execução Android nasce de novo processo com ausência de PID verificada; processos novos não equivalem a novos dispositivos.

A unidade analítica primária é a **média das diferenças pareadas de uma sessão operacional**. Sessões recebem pesos iguais. Para a sessão j, `d_j = média_i(múltiplos_ji − único_ji)`. A estimativa geral é `média_j(d_j)`. O erro padrão é `s_d / raiz(k)`, com desvio padrão amostral entre k sessões completas. O IC pontual de 95% é `média(d_j) ± t_(0,975;k−1) × s_d / raiz(k)`.

O intervalo pressupõe médias de sessão aproximadamente normais e independentes condicionalmente ao ambiente. Repouso e reinstalação entre sessões não demonstram independência; a mesma máquina, caches persistentes, DVFS e coleta em um período limitado podem manter dependência. Não tratar todos os lançamentos como unidades independentes para produzir intervalos artificialmente estreitos. A construção do IC segue o [NIST](https://www.itl.nist.gov/div898/handbook/eda/section3/eda352.htm), com quantis calculados por [SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.t.html).

## Dimensão e recursos

O registro prévio pilot_design.json, com emenda de controle de carga, fixa metas heurísticas de meia largura do IC: 1 s de build, 10 ms de cold start, 1 MB de PSS e 2 ms de navegação. A emenda preserva parâmetros estatísticos e recomeça o calendário após uma sessão de calibração com aquecimento inválido. São resoluções desejadas de estimação para planejamento, **não margens de relevância prática**, limites perceptivos ou regras institucionais. O sinal ou magnitude do efeito observado não determina a amostra.

O piloto separado terá três sessões por coletor. O tamanho interno permanece fixo: dois pares observados por sessão de build e quatro por sessão Android. A dispersão das médias de diferenças entre sessões estima a variabilidade operacional. Como três sessões são poucas, o planejamento usa o limite superior de 80% do desvio padrão e informa também sensibilidade ao limite de 95%, calculados com qui-quadrado e os pressupostos de normalidade/independência. A fórmula unilateral é documentada pelo [NIST para o desvio padrão](https://www.itl.nist.gov/div898/handbook/prc/section2/prc231.htm). Esses limites são ferramentas aproximadas de planejamento, não garantias da precisão final.

Seleciona-se o menor número de sessões entre oito e doze cuja meia largura t prevista usando o limite superior de 80% satisfaça a meta. Se nenhuma opção satisfizer, adotam-se doze e declara-se a limitação de recursos e a precisão prevista não alcançada. O piso oferece sete graus de liberdade e alguma observação da variação entre sessões; não é número universal recomendado. O teto reserva tempo para os cinco indicadores, análise, redação e Word dentro do prazo do autor. [Lakens (2022)](https://online.ucpress.edu/collabra/article/8/1/33267/120491/Sample-Size-Justification) fundamenta a transparência em justificativas por precisão e recursos e a cautela com estimativas de piloto.

O relatório do piloto e as configurações congeladas apresentarão o cálculo efetivo por métrica, aquecimentos, pares, máximo de tentativas e custo estimado. APK não recebe esse dimensionamento inferencial: é uma propriedade de cada artefato produzido pelos builds programados.

## Elegibilidade, parada e dados ausentes

Pilotos, validações, aquecimentos e histórico de emulador jamais entram na amostra final. Cada sessão tem tentativas fixas, sem reposição automática. Falhas técnicas e lentidões permanecem nos dados brutos. Uma duração alta dentro dos timeouts não autoriza exclusão. Não haverá remoção por desvio padrão, IQR ou preferência pelo sinal da diferença.

A análise primária exige sessão completa, incluindo aquecimentos válidos e todos os pares previstos. Falha de uma variante exclui a sessão inteira da estimação primária; a contraparte válida permanece como dado bruto e na descrição das perdas. Falha de limpeza/restauração ou alteração de código também impede elegibilidade. Todas as sessões programadas devem ser contabilizadas, inclusive as que falharam. Uma eventual interrupção deverá ser registrada, sem criar novos IDs para substituir resultados desfavoráveis.

Com menos de seis sessões completas, apresentar somente descrição, sem IC inferencial principal. Esse piso conservador é uma decisão operacional para evitar inferência sobre pouquíssimos blocos, não garantia de normalidade. Nova coleta após falhas ou precisão insuficiente depende de emenda explícita do protocolo; não se aumenta n durante a inspeção dos resultados. Qualquer revisão que use resultados finais já observados deverá ser identificada como tal.

## Diagnósticos e sensibilidade definidos antecipadamente

- Exibir pares em ordem temporal, diferenças por sessão e aquecimentos identificados. Descrever deriva e diferença entre ordens sem selecionar subconjuntos favoráveis.
- Informar faixa das médias ao remover uma sessão por vez, exclusivamente como diagnóstico de influência; a estimativa principal mantém todas as sessões completas.
- Agregar sessões completas cronologicamente adjacentes em blocos de duas e recalcular o IC com pelo menos três blocos. Se houver número ímpar, informar a última sessão omitida apenas nessa sensibilidade. Isso avalia alguma dependência local, sem demonstrar ausência de autocorrelação.
- Informar também médias/medianas por variante, dispersão e razão descritiva das médias. A razão não terá teste ou IC adicional improvisado. A estimativa absoluta continua principal.
- Descrever pares completos das sessões incompletas como análise de perdas, sem misturá-los ao IC principal.
- No piloto de memória, comparar a segunda leitura após mais 5 s com a principal após 10 s de espera. A consulta anterior pode perturbar o estado; esse diagnóstico não integra a amostra final nem estabelece ausência de drift em qualquer instante.

A revisão do piloto registrou aumento em todas as leituras posteriores observadas. O protocolo mantém o ponto de comparação previamente definido, mas não o interpreta como platô de PSS. A redação deve expor essa limitação e a impossibilidade de separar deriva espontânea e efeito da primeira consulta com esse diagnóstico. Nenhuma observação final foi usada nessa decisão.

## APK e composição

Preservar bytes, SHA-256, ABIs e configuração de cada build. Se o tamanho for constante por variante, reportar a diferença exata observada, sem testes ou IC sobre números repetidos, mesmo que hashes difiram. Se hashes variarem, investigar composição e regiões de empacotamento; constância do tamanho não prova identidade byte a byte. Se tamanhos variarem, descrever amplitude e composição antes de atribuir a diferença à arquitetura. Uma diferença de identidade, licenças ou metadados não prova aumento de código funcional. Essa distinção foi explicitada durante o piloto, antes da coleta final, ao observar tamanho constante e mudanças restritas ao APK Signing Block nos arquivos comparados.

O diagnóstico obrigatório de composição em 0012 usará o primeiro par observado válido da primeira sessão completa, segundo a ordem programada. Comparar entradas ZIP, tamanhos compactados/não compactados, fontes, assets, DEX, bibliotecas, licenças e metadados. Executar separadamente um build `--analyze-size --target-platform=android-arm64` por variante, com as quatro flags instrumentais comuns e release. Esses dois diagnósticos não entram nos tempos principais e não são o complemento incremental de 0016. Não produzir inferência sobre atribuição AOT a pacotes como se fosse tamanho físico exato de biblioteca.

## Relevância prática, multiplicidade e redação

Não foi identificada margem externa defensável comum a estas implementações e fronteiras. Tempo de build depende do fluxo de trabalho; APK depende do formato de distribuição; startup não mede conteúdo pronto; PSS depende do orçamento de memória e aparelho; navegação termina em callback, sem provar percepção do usuário. Portanto, não fixar percentuais arbitrários, não inferioridade, TOST ou equivalência.

Os quatro indicadores estocásticos receberão IC **pontuais** de 95%, sem alegação de cobertura simultânea de 95% para o conjunto. Não haverá teste global, seleção de uma métrica vencedora ou conclusão “sem penalidade material” a partir de IC contendo zero. A conclusão descreverá magnitudes e incerteza de cada indicador, com limites do único cenário. Composição e diagnósticos não criarão novas hipóteses confirmatórias após observar resultados.

Todos os cálculos preservam precisão até a apresentação. MB é bytes/1.000.000; PSS bruto em KiB é multiplicado por 1024 antes dessa divisão. As bibliotecas e o [script analítico](../../artifacts/scripts/analyze_protocol_v2.py) serão identificados pelo manifesto. Gráficos finais editáveis pertencem a 0017; os diagnósticos do piloto não os substituem.
