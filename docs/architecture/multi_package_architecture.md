# Arquitetura da variante de múltiplos pacotes

A variante [tcc_multi_package_app](../../tcc_multi_package_app/) contém um aplicativo host e cinco pacotes próprios: duas funcionalidades e três pacotes compartilhados. São seis membros do Dart Pub Workspace, integrados ao build do mesmo aplicativo. O `pubspec.yaml` da raiz organiza o workspace e suas ferramentas; não representa um segundo aplicativo executado em produção.

Esta descrição foi conferida no código consolidado após 0007, durante 0008. O [funcionamento comum](app_functionality.md) concentra a descrição do produto. A [tabela de fronteiras](../parity/architecture_boundaries.md) distingue as responsabilidades e diferenças aceitas em relação ao pacote único.

## Pacotes e interfaces usadas

| Pacote e fonte | Responsabilidade observada |
| --- | --- |
| [tcc_app](../../tcc_multi_package_app/apps/tcc_app/pubspec.yaml) | Bootstrap, tema, composição da DI e agregação das rotas. |
| [tcc_catalog_feature](../../tcc_multi_package_app/packages/features/catalog_feature/pubspec.yaml) | Camadas Data, Domain e UI do catálogo. O [barrel público](../../tcc_multi_package_app/packages/features/catalog_feature/lib/tcc_catalog_feature.dart) exporta `configureCatalogDependencies` e `buildCatalogRoutes`. |
| [tcc_details_feature](../../tcc_multi_package_app/packages/features/details_feature/pubspec.yaml) | Camadas Data, Domain e UI do detalhe. O [barrel público](../../tcc_multi_package_app/packages/features/details_feature/lib/tcc_details_feature.dart) exporta `configureDetailsDependencies` e `buildDetailsRoutes`. |
| [tcc_core](../../tcc_multi_package_app/packages/tcc_core/pubspec.yaml) | HTTP, falhas e registro da infraestrutura. Dart puro, com `equatable`, `get_it`, `http` e `injectable`; sem dependência do Flutter SDK. |
| [tcc_design_system](../../tcc_multi_package_app/packages/tcc_design_system/pubspec.yaml) | Tema e componentes Tcc. Depende do Flutter, sem importar entidades, repositórios ou rotas das features. |
| [tcc_navigation_contracts](../../tcc_multi_package_app/packages/tcc_navigation_contracts/pubspec.yaml) | Nomes, caminhos e parâmetro de rota. A instrumentação de 0010 pertence ao core. Dart puro, sem dependências externas de execução declaradas. |

Cada membro declara `resolution: workspace`; a raiz lista os seis membros e contém a dependência de desenvolvimento Melos. Os comandos de geração, formatação, análise e testes estão no [pubspec da raiz](../../tcc_multi_package_app/pubspec.yaml). Melos coordena essas tarefas de desenvolvimento; não atua como carregador de funcionalidades no aplicativo.

O host declara dependências nos cinco pacotes próprios. Seus arquivos `lib/` importam diretamente catálogo, detalhe, core e design system. `tcc_navigation_contracts` está declarado no host e é importado diretamente por seus testes, mas não por seu `lib/` atual. Essa diferença entre declaração e uso deve permanecer explícita na vista de dependências.

Ambas as features declaram e importam core, design system e contratos de navegação. Não há import de uma feature pela outra, nem import de `src/` de outro pacote no código de produção auditado. A navegação transporta o ID por contrato de rota; a feature de detalhe resolve seus próprios dados, em vez de receber o modelo ou a entidade do catálogo.

## Camadas internas e direção de dependência

Cada feature possui entidades, contrato de repositório e caso de uso em Domain; modelos, serviço e repositório concreto em Data; telas, Cubit e State em UI. Os arquivos de Domain não importam Data, UI ou Flutter, embora utilizem bibliotecas Dart como `equatable`, `result_dart` e `injectable`.

Data referencia Domain para implementar os contratos e converter os modelos. UI referencia Domain; o Cubit recebe um caso de uso. Na execução, esse caso de uso chama o repositório concreto fornecido pela DI sob o tipo de contrato. A chamada não representa uma dependência estática de Domain para Data.

Catálogo e detalhe têm classes `Product` e `ProductModel` próprias, de tipos Dart distintos, com campos e mapeamentos equivalentes. O catálogo usa `ProductRepository`/`ProductRemoteService`; o detalhe usa `ProductDetailsRepository`/`ProductDetailsRemoteService`. O [card do design system](../../tcc_multi_package_app/packages/tcc_design_system/lib/src/tcc_product_card.dart) recebe campos e callback, mantendo sua independência desses tipos de domínio.

## Bootstrap e DI compartilhada

O [main](../../tcc_multi_package_app/apps/tcc_app/lib/main.dart) inicializa o binding, aguarda `configureTccAppDependencies()` e executa `TccMultiPackageApp`. O [compositor de DI](../../tcc_multi_package_app/apps/tcc_app/lib/di/tcc_app_di.dart) utiliza uma única referência a `GetIt.instance` por aplicativo e chama, em ordem:

1. `configureTccCoreDependencies(tccAppGetIt)`;
2. `configureCatalogDependencies(tccAppGetIt)`;
3. `configureDetailsDependencies(tccAppGetIt)`.

Os registros das duas funcionalidades existem antes de `runApp`. Cada hook chama seu inicializador gerado: [initTccCore](../../tcc_multi_package_app/packages/tcc_core/lib/src/di/tcc_core_di.config.dart), [initCatalogFeature](../../tcc_multi_package_app/packages/features/catalog_feature/lib/src/di/catalog_feature_di.config.dart) e [initDetailsFeature](../../tcc_multi_package_app/packages/features/details_feature/lib/src/di/details_feature_di.config.dart). As anotações das features declaram `TccHttpClient` entre os tipos externos ao seu gerador; a resolução efetiva usa o registro fornecido pelo core nesse mesmo contêiner.

| Componente | Política observada |
| --- | --- |
| `http.Client` e `TccHttpClient` → `TccHttpClientImpl` | `lazySingleton` no core, compartilhados pelas duas funcionalidades. |
| Serviço e repositório de cada feature | `lazySingleton` próprios da feature; não são o mesmo objeto de repositório entre catálogo e detalhe. |
| Caso de uso e Cubit de cada feature | `factory`; nova instância a cada resolução. |

Os registros não fazem HTTP. As rotas retornam `BlocProvider` com callbacks `create`; a primeira leitura pelo `BlocBuilder` resolve o Cubit e suas dependências. No modo normal, o callback também inicia a carga da funcionalidade. A flag de benchmark adia a consulta do detalhe até o callback pós-frame, conforme o [documento funcional](app_functionality.md#instrumentação-existente-e-próximas-etapas).

O [router do host](../../tcc_multi_package_app/apps/tcc_app/lib/router.dart) agrega as rotas públicas das duas features. A política de retorno é composta nas rotas; o design system recebe apenas o callback, sem depender de `go_router`.

## Entrega e interpretação

Dependência de pacote, registro na DI, instanciação de objeto e consulta de dados são mecanismos distintos. O protótipo usa imports comuns e pacotes integrados ao build; não implementa `deferred imports`, `loadLibrary()`, entrega dinâmica Android ou download de funcionalidades. Fronteiras de pacotes não criam processos, isolates ou proteção física de memória e falhas.

A organização descrita não comprova menor APK, menor memória, maior velocidade ou esforço humano de expansão. O método delimita as afirmações, e a [paridade de 0007](../parity/parity_matrix.md) identifica as verificações realizadas. O controle HTTP de dados e imagens de 0009 está descrito abaixo. Os marcos de 0010 estão descritos abaixo e no contrato v2.

Consulte as vistas de [organização](../../artifacts/diagrams/multi_package_architecture.mmd), [dependências estáticas](../../artifacts/diagrams/multi_package_dependencies.mmd), [bootstrap](../../artifacts/diagrams/bootstrap_flow.mmd) e [requisições](../../artifacts/diagrams/product_request_flow.mmd), reunidas com seus derivados no [índice de diagramas](architecture_diagrams.md).

## Transporte controlado de 0009

A seleção de origem fica em `TccHttpClientImpl`: `TCC_BENCHMARK_DATA=true` escolhe loopback HTTP 127.0.0.1:8765, e o padrão mantém DummyJSON HTTPS. O [contrato comum](../benchmarks/controlled_inputs.md) define snapshot, hashes, reescrita de imagens, servidor e caches. Serviços, modelos, repositórios, casos de uso, Cubits, DI gerada e `Image.network` permanecem no percurso. Não foram introduzidas fronteiras de pacote nem assets de benchmark no APK. O [fluxo de consultas](../../artifacts/diagrams/product_request_flow.mmd) representa as duas origens selecionáveis. A prontidão e o preflight foram implementados em 0010; piloto e congelamento permanecem em 0011.

## Instrumentação de 0010

No build instrumental, `main` lê o run_id do Intent por MethodChannel e inicia `TccBenchmarkSession` antes da DI. Sessão, relógio e marcador de navegação ficam em utils no pacote único e em `tcc_core` no workspace, mantendo o core Dart puro. `TccCatalogProbe` fica nos widgets/design system e recebe callback da feature, sem adicionar dependência do design system no core. O probe observa as imagens reais e confirma prontidão pós-frame. Nomes de rotas permanecem em router/contratos. Não mudaram dependências, DI gerada, entidades ou regras de produto. O [contrato v2](../benchmarks/protocol_v2.md) e a [vista instrumental](../../artifacts/diagrams/benchmark_instrumentation.mmd) detalham as condições e limites.
