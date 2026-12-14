# Emenda operacional 2.0.1 — campanha assistida de 0012

Decisão anterior às observações finais, em 6 set. 2026. O autor aprovou a retomada integral do plano 0012 com presença no computador e atendimento dos avisos no aparelho. A instrução substitui a tentativa de operação remota autônoma. O [protocolo 2.0.0](protocol_v2_execution.md), seu [manifesto](../../artifacts/data/refactor/0011/frozen_manifest.json), o piloto e a interrupção anterior permanecem preservados.

## Alterações operacionais

- O autor mantém computador e aparelho disponíveis e confirma os avisos de instalação. O agente instala os dois APKs pelo ADB e pede atuação humana no chat quando necessário. Cada instalação mantém o prazo de 120 s, com aviso antes do comando e verificação do hash instalado depois. Espera resolvida nesse prazo é preparação normal; não consome uma observação.
- Nenhum auxiliar de energia, movimento de mouse, controle da interface do computador ou aceite automatizado de aviso integra esta campanha. O executor apenas lê as condições de tela e a opção Android de permanecer ligado durante carga, sem alterá-las.
- O calendário executa as quatro sequências em série: build/APK, cold start, memória e navegação. A autorização de 0012 cobre todas, sem nova aprovação por métrica. Composição ZIP e os dois diagnósticos de tamanho serão feitos fora das medições, no mesmo plano.
- Uma primeira observação inválida interrompe a sessão e a campanha inteira, preservando a tentativa e excluindo a sessão incompleta da inferência primária. O executor anterior podia continuar após observação inválida; essa conduta não é usada aqui. Não há reposição, alteração de margem ou coleta adicional por resultado desfavorável.
- O sucessor `session_0012.py` monitora cancelamento e vida do processo coordenador durante comandos, com consultas a cada 0,25 s. A espera do subprocesso retorna quando ele termina, sem arredondar o tempo para múltiplos de 0,25 s. O cronômetro continua cobrindo o retorno do comando completo; o monitoramento pode acrescentar custo de coordenação comum às variantes, que não deve ser declarado nulo.
- Antes dos aquecimentos e antes/depois de cada observação Android, o executor exige ausência da classe `com.android.tools.screensharing.Main`. O filtro grava somente o cabeçalho e eventual processo do espelhamento, sem inventário de aplicativos pessoais. Essa verificação não demonstra ausência de toda carga de fundo.
- Mantém-se o repouso de 60 s antes de cada sessão. Não se acrescenta outro repouso de 60 s depois de instalar: o agente não abre nem opera o espelhamento. Os aquecimentos e demais controles ambientais continuam obrigatórios.
- Arquivos exclusivos, trava por lote, estado do calendário, cancelamento e encerramento de processos próprios impedem execução concorrente ou repetição silenciosa. O coordenador recusa reaproveitar um diretório de campanha existente. Uma retomada após falha exige revisão dos registros e das posições consumidas; não acontece automaticamente.

## Brilho e ambiente

O inventário desta retomada leu `screen_brightness=163` e modo manual `0`. O piloto e o protocolo 2.0.0 registravam 136; a tentativa remota anterior leu 51. São valores internos de configuração, não percentuais da interface. A documentação de [`Settings.System.SCREEN_BRIGHTNESS`](https://developer.android.com/reference/android/provider/Settings.System#SCREEN_BRIGHTNESS), consultada em 6 set. 2026, documenta a escala de 1 a 255. Não se presume uma conversão linear para a porcentagem exibida pela Samsung nem para luminância física.

A campanha final fixa o valor atual **163** nas duas variantes, sem alterar a preferência do aparelho. O modo manual, escala de fonte, densidade, resolução, identidade e demais configurações conferidas permanecem iguais aos valores de 0011. O brilho final passa a ser condição explícita desta campanha; não foi atribuído retroativamente ao piloto. Uma mudança durante a execução deve ser identificada e examinada, não aceita regravando as configurações congeladas.

O piloto continua sendo suporte instrumental e de planejamento, excluído da análise final. O brilho diferente e a coordenação nova podem afetar condições térmicas ou temporais; não se afirma identidade absoluta de ambiente ou variabilidade. Mantêm-se o dimensionamento previamente decidido, os limites térmicos e a apresentação dos intervalos obtidos, mesmo que a precisão real seja menor que a projetada.

## Desenho científico preservado

Permanecem os cinco indicadores, as janelas, unidades, arquitetura/código, snapshot, flags, três ABIs dos APKs principais e **o mesmo par binário de execução de 0010/0011**. O manifesto de distribuição de 0012 referencia esses arquivos locais, com hashes e origem; não afirma que vieram dos novos builds cronometrados.

Mantêm-se 8 sessões de build, 12 de cold start, 8 de memória e 12 de navegação: **432 tentativas incluindo aquecimentos e 144 pares retidos planejados**. A primeira variante alterna deterministicamente nos pares. Não há randomização nova, aumento amostral ou promoção de dados da validação à amostra final.

Permanece o [plano analítico](protocol_v2_analysis.md): médias de diferenças pareadas por sessão, sessões com peso igual, IC t pontuais e diagnósticos de sensibilidade prévios. Não há margem prática, TOST, não inferioridade ou afirmação de ausência de penalidade material. O analisador original aceita a nova configuração pelo manifesto correspondente; seu código e cálculos permanecem preservados.

## Validação e liberação

A liberação exige testes dirigidos dos sucessores e uma validação separada de cada sequência com um par de aquecimento e um par observado, cobrindo as duas variantes. Os quatro lotes usam fase `validation`, IDs próprios e não ampliam o piloto estatístico nem a amostra final. O build confirma o comando e a preservação dos artefatos; o Android confirma instalação, hashes, ausência de streaming, prontidão e marcos pertinentes. Não se repete integralmente o piloto.

As [configurações sucessoras](protocol_v2_1/) inicialmente têm status de preparação. Somente após as verificações será produzido o manifesto 2.0.1, vinculando esses arquivos, fontes e testes dos sucessores, emenda, validações, análise original, snapshot e par binário. O recibo de congelamento é a fonte do estado; este texto, isoladamente, não afirma liberação nem sucesso de medições.

Os lotes finais ficam em `artifacts/data/benchmark_runs_v2_1/assisted-20260906/final/`, com IDs do calendário preservados e raiz distinta do histórico. Os scripts originais congelados não são modificados. O [dossiê assistido](../../artifacts/data/refactor/0012/assisted-preparation/) reúne comandos, estado, testes, validação e inventário de entregáveis.
