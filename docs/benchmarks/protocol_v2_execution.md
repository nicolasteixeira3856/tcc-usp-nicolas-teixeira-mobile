# Execução do protocolo 2.0.0

Este roteiro é preparado em 0011 e só autoriza tecnicamente a fase final quando existir o manifesto **congelado** e a execução do plano correspondente tiver sido solicitada. O plano 0011 não inicia 0012–0015. A decisão estatística está no [plano analítico](protocol_v2_analysis.md); os marcos estão no [contrato dos instrumentos](protocol_v2.md).

## Ambiente e preparação

Usar o mesmo host Windows, processador AMD Ryzen 7 5800X3D (8 núcleos/16 threads), plano de energia de alto desempenho e Flutter 3.44.1/Dart 3.12.1 por FVM. O inventário registra versões e condições efetivas; não inventa temperatura do host quando indisponível. Não executar build, teste, análise pesada ou outra coleta concorrente. Aplicativos pessoais podem permanecer abertos; o coletor não os encerra e isso permanece uma limitação do ambiente de uso real.

Antes de cada observação, amostrar carga global do host por 3 s (`GetSystemTimes`). Se exceder 20%, aguardar novas janelas, por no máximo aproximadamente 30 s, fora do intervalo medido. Persistência invalida a tentativa. Registrar todas as janelas. Esse limite é controle operacional, não demonstra ausência de interferência durante toda a medição. `powercfg /getactivescheme` deve corresponder ao GUID congelado; não mudar o plano de energia silenciosamente.

Para execução Android: aparelho físico SM-S948B, serial explícito `XXXXXXXXXXX`, Android 16/API 36, ABI arm64-v8a, fingerprint congelada, resolução física 1080×2340 e densidade 450. Confirmar USB autorizado, tela desperta e desbloqueada. Exigir USB energizado, bateria de pelo menos 20%, temperatura de bateria entre 20 e 35 °C e status térmico reportado 0 antes e após cada observação. Esses limites são escolhas de controle de ambiente; status 0 não prova ausência de DVFS ou throttling não reportado. A documentação da [Thermal API](https://developer.android.com/games/optimize/adpf/thermal) registra limitações do status em alguns dispositivos; aqui não foi validado thermal headroom e essa limitação deve acompanhar os resultados.

Conferir configurações observadas de brilho 136, modo de brilho manual 0 e escala de fonte 1,0. Os ajustes mínimo/máximo de refresh foram reportados como `null`: registrar essa condição, sem afirmar taxa de atualização fixa. Não modificar configurações pessoais para satisfazer preflight. A configuração temporária de manter a tela ativa durante USB é restaurada ao valor encontrado no começo de cada lote. Credenciais de desbloqueio dependem do autor.

Para memória/navegação, exigir layout congelado: tela lógica 384×832, DPR 2,8125, escala de texto 1, lista no topo, mesmos IDs e retângulos de imagens visíveis. O JSON preserva valores exatos, inclusive viewport. Uma divergência não é corrigida removendo observações de uma variante.

## Sessões, ordem e caches

O calendário congelado enumera todos os IDs de sessão de cada métrica. Executá-los na ordem registrada. Antes de cada sessão, reservar 60 s sem atividades experimentais. O script de calendário registra início/fim dessa pausa. O coletor cria pasta exclusiva; arquivo de trava impede dois lotes ativos pelo entrypoint. Uma trava residual exige conferir o processo proprietário antes de removê-la.

Cada sessão já executa seu preflight dentro do coletor. Para inventário avulso, usar fase `validation` com ID diagnóstico próprio e `--preflight-only`, fora do calendário final. Não consumir um ID final apenas para preflight: sua pasta exclusiva impediria executar depois a sessão completa com o mesmo ID. Antes da coleta final, conferir novamente o manifesto congelado; validação técnica avulsa não o substitui.

Em cada sessão Android, instalar os dois APKs com `adb install -r` e conferir SHA-256 do `base.apk` instalado. Reinstalação preserva dados; não usar `pm clear`, desinstalação, reboot, limpeza global de logcat ou flush de caches. Avisos de instalação do Google Play exigem confirmação manual do autor; não desativar verificações de segurança. Uma falha de preparação anterior à primeira observação não deve ser escondida nem confundida com uma observação medida.

Os binários de execução são o par identificado na validação 0010 e mantido em todos os pilotos de 0011, com fontes ainda idênticas. Os novos builds de 0011 mantiveram os tamanhos e conteúdos de todas as entradas ZIP por variante, apesar de hashes de arquivo distintos; o dossiê delimita diferenças no APK Signing Block. Em 0012, preparar um manifesto de distribuição local desse **par congelado**, preservando sua origem, em vez de afirmar que uma cópia veio do último build cronometrado. Conferir fontes, flags, ABIs e bytes. Novos builds pertencem à métrica build/APK e não substituem automaticamente os binários dos testes Android. A execução fica condicionada a um binário fixo por variante, sem estimar variabilidade entre binários produzidos em compilações distintas.

Os hashes dos binários de execução devem coincidir com os congelados. Os APKs locais são preservados e ignorados pelo Git; transferir esses arquivos junto de seus hashes ao reproduzir em outra máquina. O checkout Git sozinho não contém os binários. Divergência exige investigação e emenda, sem assumir equivalência só pelo nome do arquivo ou alterar um hash para aceitar o que estiver disponível.

O servidor HTTP comum carrega o snapshot verificado em RAM a cada sessão. Usa 127.0.0.1:8765 e `adb reverse`, `no-store` e fechamento da conexão. Não há retorno automático à Internet. DNS/TLS da API pública não entram neste cenário. Caches de páginas, filesystem, Gradle/Pub globais, SO Android e serviços do sistema permanecem; não são controlados como aparelho recém-iniciado. ImageCache e objetos Dart recomeçam com o processo; o transporte normal e a UI consomem respostas HTTP reais do snapshot. Logs preservam quais recursos foram servidos.

Cada sessão de build tem um par de aquecimento e dois observados; cada sessão Android tem dois pares de aquecimento e quatro observados. Todos os aquecimentos ficam fora da análise principal. A ordem alterna incluindo aquecimentos: único/múltiplos, múltiplos/único, e assim por diante. Os pares retidos são balanceados quanto à primeira variante. Aquecimento não estabelece independência ou estabilização universal.

## Janelas e parâmetros

Todos os indicadores usam **release** instrumentado. Não é necessário profile para obter os eventos validados. Os APKs principais são universais, com `--target-platform=android-arm,android-arm64,android-x64` e verificação de `armeabi-v7a`, `arm64-v8a`, `x86_64`. A presença dessas ABIs no APK não significa que o Android físico executa as três.

O build mede somente o retorno do comando FVM `flutter build apk --release --no-pub` com as ABIs explícitas e as quatro definições instrumentais. Antes de cada tentativa, `flutter clean` e `flutter pub get --offline` são registrados fora da janela; caches globais/Gradle/SO permanecem. O modo offline é explícito para Pub; não há bloqueio global de rede ou imposição de `--offline` ao Gradle. Não afirmar ausência absoluta de consultas externas a partir da falta de mensagens de download. Não equivale a build incremental ou compilação inteiramente sem caches. Limite do comando: 900 s.

As quatro definições comuns são `TCC_BENCHMARK_DATA=true`, `TCC_BENCHMARK_INSTRUMENTATION=true`, `TCC_NAVIGATION_BENCHMARK=true` e `TCC_SNAPSHOT_SHA256` com o hash do manifesto real. Instrumentação e dados controlados estão presentes em ambas as variantes e podem ter custo; não extrapolar como binário de produção sem instrumentação.

Android: timeout de inicialização 30 s; encerramento/ausência de PID 5 s; prontidão do catálogo 30 s após o início da espera do coletor; navegação 8 s; intervalo de consulta 0,25 s. `am start -W` deve retornar `TotalTime` positivo, processo único e sessão correta; warnings/estado warm invalidam. Cold start fecha nessa fronteira, sem aguardar catálogo completo.

Memória e navegação aguardam **10 s a partir da recepção da prontidão pelo host**, seguidos das verificações ADB. Não se alega leitura exatamente 10 s após o último pixel. A prontidão exige catálogo em sucesso, imagens visíveis decodificadas e confirmação pós-frame. Perda de prontidão/PID invalida. PSS é lido uma vez por observação final. A segunda leitura após mais 5 s existe somente no piloto e é proibida na configuração final.

O piloto encontrou PSS maior nas 24 leituras posteriores observadas, com aumento médio de aproximadamente 0,95 MB e 0,79 MB nas duas variantes. Não demonstrou platô. A janela mantida de 10 s define memória pontual após prontidão sob espera comum, não equilíbrio, mínimo consumo ou ausência de deriva. A própria consulta anterior pode perturbar o estado. Essa limitação acompanha os resultados; não se escolhe outro instante após observar o sinal da diferença.

Na navegação, o toque usa a geometria registrada do produto 1. O cronômetro interno mede de antes de `pushNamed` ao callback pós-frame do detalhe em carregamento. Toque ADB, resposta de rede, rasterização final, percepção física e fim da animação não são esse estimando. A requisição de detalhe deve começar depois da janela.

## Comandos de continuidade

Depois de concluir e verificar 0011, o plano **0012** poderá executar somente build/APK:

```powershell
python -B artifacts/scripts/execute_frozen_sessions.py --metric build
```

Os planos **0013**, **0014** e **0015** usarão, respectivamente, `cold-start`, `memory` e `navigation`, com um manifesto real de APKs de 0012:

```powershell
python -B artifacts/scripts/execute_frozen_sessions.py --metric cold-start --serial XXXXXXXXXXX --prepared-from CAMINHO_REAL_DO_MANIFESTO_DE_0012.json
```

O caminho acima é um marcador explícito, não um arquivo já existente. Preparar e conferir o manifesto em 0012 antes de usá-lo. A interface também aceita `--output-root` sob `artifacts/data`; seus registros devem ser versionados. O calendário não executa outras métricas automaticamente.

Falhas de observação permanecem e o calendário segue o número fixo de tentativas, sem substituição. Falha de setup ou conectividade interrompe para diagnóstico. Ao retomar, registrar emenda operacional e executar somente IDs restantes do calendário original, com repouso de 60 s documentado; nunca apagar a pasta ou substituir sessão já tentada. Se a falha exigir alterar código/configuração congelados, criar nova versão e decidir quais lotes precisam ser repetidos. Não encerrar processos pessoais, reconfigurar credenciais ou ocultar falhas para obter um lote válido.

## Diagnóstico de composição e complementos

0012 deve produzir a decomposição do APK universal e dois builds separados de análise de tamanho com `--analyze-size --target-platform=android-arm64`, um por variante, mesmas quatro definições, release e `--no-pub`. Registrar preparação e artefatos próprios, fora dos tempos principais. Esse diagnóstico já integra a interpretação do indicador APK.

Nenhum benchmark complementar de 0016 foi selecionado: build incremental adicionaria estado de edição/cache; ciclos de memória e frames acrescentariam outros estimandos. A decisão antecede os resultados definitivos e preserva o orçamento para os cinco indicadores obrigatórios. Não reabrir a seleção motivada por um resultado favorável.
