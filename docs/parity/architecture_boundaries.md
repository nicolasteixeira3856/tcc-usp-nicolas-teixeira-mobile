# Fronteiras arquiteturais e diferenças aceitas

Esta tabela descreve o código próprio das duas variantes após a paridade de 0007, conferido em 0008. Complementa o escopo aprovado, a [matriz de paridade](parity_matrix.md) e as arquiteturas de [pacote único](../architecture/single_package_architecture.md) e [múltiplos pacotes](../architecture/multi_package_architecture.md). O [produto é descrito uma única vez](../architecture/app_functionality.md).

As diferenças aceitas são de organização, propriedade dos tipos e composição. Elas não autorizam alterar API, payload, semântica de produto, estados ou apresentação em apenas uma variante. Nem todas as declarações Dart são idênticas: a paridade avalia contratos e comportamento, respeitando as fronteiras escolhidas.

## Responsabilidades e contraparte

| Responsabilidade | Pacote único | Múltiplos pacotes | Diferença aceita e limite |
| --- | --- | --- | --- |
| Unidade de organização | Um pacote de aplicação com todo o código próprio em `lib/`. | Host e cinco pacotes próprios, em seis membros de um Pub Workspace. | Fronteiras de pacotes integrados ao mesmo build; não são aplicativos instaláveis separados. |
| Bootstrap | `main()` chama `configureDependencies()` e `TccSinglePackageApp`. | `main()` chama `configureTccAppDependencies()` e `TccMultiPackageApp`. | Ambos inicializam binding, registram DI e executam `MaterialApp.router`; a composição pertence ao executável. |
| Contêiner de DI | `getIt = GetIt.instance`, com inicializador local gerado. | `tccAppGetIt = GetIt.instance`, recebido por core, catálogo e detalhe. | Um contêiner padrão por aplicativo; não existem contêineres isolados por feature. |
| Registros de DI | Centralizados em `lib/di/`. | Registros da infraestrutura no core; registros de cada feature junto de seu código, agregados core → catálogo → detalhe. | O host registra ambas as features antes de `runApp`; registro não é download nem consulta HTTP. |
| Cliente JSON e falhas | Contrato, implementação e falhas em `lib/utils/`. | Equivalentes em `tcc_core`. | O core é Dart puro. `http.Client` e `TccHttpClient` são lazy singletons compartilhados pelos fluxos dentro de cada aplicativo. |
| Serviço e repositório | `ProductRemoteService` e `ProductRepository`/`ProductRepositoryImpl` reúnem listagem e detalhe. | Catálogo mantém sua parte; detalhe usa `ProductDetailsRemoteService` e `ProductDetailsRepository`/`ProductDetailsRepositoryImpl`. | A fronteira separa contratos e objetos. Serviços e repositórios são lazy singletons nas duas variantes, mas a quantidade/identidade de declarações não é igual. |
| Entidades e modelos | Um `Product` e um `ProductModel` usados pelos dois fluxos; modelo de resposta da lista em Data. | Cada feature declara seu `Product` e `ProductModel`; a resposta de lista pertence ao catálogo. | São tipos Dart distintos com campos e mapeamentos equivalentes; duplicar declarações não comprova uma diferença específica de bytes no artefato. |
| Casos de uso, Cubits e States | Organizados em diretórios Domain e UI do aplicativo. | Pertencem às camadas internas da respectiva feature. | Casos de uso e Cubits são factories; estados e tratamento de respostas têm a mesma semântica de produto. |
| Rotas | Nomes e composição no `router.dart`; telas usam navegação nomeada. | Features exportam rotas, agregadas pelo host; constantes em `tcc_navigation_contracts`. | O catálogo passa o ID em `pathParameters`, sem importar a implementação ou enviar a entidade à feature de detalhe. |
| Tema e componentes | Tema e widgets Tcc em `lib/widgets/`. O card recebe `Product`. | `tcc_design_system` contém tema e componentes. O card recebe campos e callback. | API de widget diferente preserva a propriedade dos tipos; o design system não depende das entidades das features. |
| Retorno de navegação | A rota compõe o callback e o entrega ao scaffold local. | A rota de detalhe compõe o callback e o entrega ao design system. | O scaffold não conhece `go_router`; preserva AppBar/retorno do sistema e recuperação de entrada direta. |
| Imagens | `Image.network` nos widgets de card e detalhe. | `Image.network` no card do design system e no detalhe da feature. | A URL vem dos dados; a solicitação de imagem não passa pelo cliente JSON ou repositório em nenhuma variante. |
| Instrumentação de navegação | Helper `TccNavigationBenchmark` em `lib/utils/`. | Helper e sessão exportados por `tcc_core`, separados dos nomes de rotas. | Mesmo relógio/envelope v2, flags e sequência; sem campo de pré-carga. O core permanece Dart puro. |
| Ferramentas de desenvolvimento | Ferramentas de geração/teste no pubspec do aplicativo. | Melos na raiz, membros com `resolution: workspace` e ferramentas locais. | Resolução e automação de desenvolvimento não são carregamento de funcionalidades no dispositivo. |

As fontes centrais para a propriedade e o ciclo dos objetos são a [DI gerada do pacote único](../../tcc_single_package_app/lib/di/injection.config.dart), o [compositor do host](../../tcc_multi_package_app/apps/tcc_app/lib/di/tcc_app_di.dart) e os registros gerados de [core](../../tcc_multi_package_app/packages/tcc_core/lib/src/di/tcc_core_di.config.dart), [catálogo](../../tcc_multi_package_app/packages/features/catalog_feature/lib/src/di/catalog_feature_di.config.dart) e [detalhe](../../tcc_multi_package_app/packages/features/details_feature/lib/src/di/details_feature_di.config.dart). Esses arquivos são evidência de leitura; não foram editados para ajustar a descrição.

## Declarações, imports e direção das setas

Na vista estática, **A → B significa que A depende de B**. Data importa Domain para implementar contratos e produzir entidades; UI importa Domain; o caso de uso não importa a implementação concreta de Data. Os arquivos de Domain usam bibliotecas Dart externas, mas não importam Data, UI ou Flutter.

O [pubspec do host](../../tcc_multi_package_app/apps/tcc_app/pubspec.yaml) declara dependências nos cinco pacotes próprios. Seus arquivos `lib/` importam diretamente quatro deles: catálogo, detalhe, core e design system. `tcc_navigation_contracts` está declarado e é usado diretamente nos testes do host, sem import direto no `lib/` atual.

As duas features declaram e importam os três pacotes compartilhados. Não há dependência direta de catálogo para detalhe ou no sentido inverso. O design system depende de Flutter; core e contratos não dependem de Flutter. A [API de contratos](../../tcc_multi_package_app/packages/tcc_navigation_contracts/lib/tcc_navigation_contracts.dart) exporta `TccRoutes`, `TccPaths` e `TccPathParameters`; não há classe própria de argumentos no fluxo atual.

Um diagrama de sequência descreve chamadas entre objetos resolvidos, não imports. Quando o caso de uso chama o repositório concreto sob o tipo do contrato, isso não cria uma aresta estática Domain → Data. A [coleção de diagramas](../architecture/architecture_diagrams.md) separa as duas perspectivas.

## Quatro mecanismos distintos

| Mecanismo | O que acontece neste código |
| --- | --- |
| Dependência estática | Pubspecs e imports definem referências entre pacotes/arquivos integrados ao build. |
| Resolução preguiçosa de objetos | `lazySingleton` adia a instanciação até a primeira resolução e reutiliza a instância; `factory` cria por resolução. `BlocProvider` também resolve seu Cubit na primeira leitura. |
| Carregamento de dados | `loadProducts`/`loadProduct` iniciam a consulta JSON; `Image.network` busca as imagens por sua própria infraestrutura. |
| Entrega de código de funcionalidade | Não há mecanismo implementado de download de pacote, import adiado, `loadLibrary()` ou componente Android dinâmico. |

A observação de nomes, registros e fontes não demonstra carregamento sob demanda, sandbox, processos/isolates por funcionalidade, isolamento físico de falhas ou ganho de desempenho. Em particular, “lazy” na DI não significa que o código da feature ainda não exista no aplicativo.

## Paridade e limites do registro

As versões externas, assets e identificação dos APKs têm evidência própria em 0007. IDs Android distintos permitem distinguir as instalações; avisos legais adicionais associados às ferramentas do workspace são uma diferença documentada na [matriz de paridade](parity_matrix.md). Nenhum desses fatos autoriza atribuir toda diferença de bytes às fronteiras do código próprio.

A propriedade dos tipos permite discutir organização e acoplamento com apoio em código e literatura. Não produz resultados medidos de manutenção, testabilidade, expansão ou contenção de falhas. Os cinco indicadores e as condições para interpretá-los permanecem no método.

O [controle de JSON e imagens de 0009](../benchmarks/controlled_inputs.md) foi implementado nos dois clientes de infraestrutura, com a mesma flag/base HTTP e política Android restrita ao loopback. Não mudou DI, propriedade de pacotes ou camadas. O servidor fornece os mesmos bytes e as imagens continuam por `Image.network`; o fluxo de transporte foi atualizado no mesmo lote. A emissão de prontidão foi implementada em 0010 e o congelamento permanece em 0011. O probe visual fica nos widgets/design system, recebe callback da feature e não adiciona dependência entre design system e core. O bootstrap instrumental inicia a sessão antes da DI por um canal Android simétrico.
