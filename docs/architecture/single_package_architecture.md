# Arquitetura da variante de pacote único

A variante [tcc_single_package_app](../../tcc_single_package_app/) reúne o código próprio em um pacote de aplicação Flutter, com separação interna em Domain, Data e UI. Usa dependências externas: “pacote único” delimita a distribuição do código próprio e não significa ausência de camadas ou modularidade lógica. Esta descrição foi conferida no código consolidado após 0007, durante a revisão documental de 0008.

O [funcionamento comum](app_functionality.md) é a referência única de telas, dados e recuperação. A [tabela de fronteiras](../parity/architecture_boundaries.md) compara as responsabilidades com a variante de múltiplos pacotes.

## Organização e dependências de código

| Local | Responsabilidade e fonte representativa |
| --- | --- |
| `lib/domain/` | [Product](../../tcc_single_package_app/lib/domain/entities/product.dart), [ProductRepository](../../tcc_single_package_app/lib/domain/repositories/product_repository.dart) e casos de uso. O contrato reúne listagem e detalhe. |
| `lib/data/` | Modelos JSON, [ProductRemoteService](../../tcc_single_package_app/lib/data/services/product_remote_service.dart) e [ProductRepositoryImpl](../../tcc_single_package_app/lib/data/repositories/product_repository_impl.dart). O repositório converte modelos em entidades. |
| `lib/ui/` | Telas, Cubits e States de catálogo e detalhe. [ProductListCubit](../../tcc_single_package_app/lib/ui/catalog/product_list_cubit.dart) e [ProductDetailsCubit](../../tcc_single_package_app/lib/ui/details/product_details_cubit.dart) recebem casos de uso. |
| `lib/widgets/` | [Tema](../../tcc_single_package_app/lib/widgets/tcc_theme.dart) e componentes Tcc reutilizados no aplicativo. O [card](../../tcc_single_package_app/lib/widgets/tcc_product_card.dart) recebe a entidade `Product`. |
| `lib/utils/` | Contrato/implementação HTTP, falhas e marcador de navegação. O [cliente HTTP](../../tcc_single_package_app/lib/utils/tcc_http_client_impl.dart) transporta JSON; imagens têm o caminho descrito no documento funcional. |
| `lib/di/`, `main.dart` e `router.dart` | Composição das dependências, inicialização do aplicativo e rotas nomeadas. |

A seta **A → B**, na vista de dependências, significa que A referencia tipos ou funções de B. UI referencia o domínio; modelos e repositório de Data também referenciam o domínio. `ProductRepositoryImpl` importa e implementa `ProductRepository`; o contrato não importa sua implementação. Os arquivos de Domain não importam Data, UI ou Flutter. Eles utilizam bibliotecas Dart externas, como `equatable`, `result_dart` e as anotações de `injectable`.

O percurso de uma chamada é outra perspectiva: o caso de uso chama o objeto recebido sob o tipo `ProductRepository`, e a DI fornece uma instância de `ProductRepositoryImpl`. Isso não inverte a direção dos imports. O serviço remoto depende do contrato `TccHttpClient`, cuja implementação concreta é composta em DI. Router e arquivos gerados de composição conhecem os tipos necessários para montar esse conjunto.

## Bootstrap e ciclo dos objetos

Em [main.dart](../../tcc_single_package_app/lib/main.dart), `main()` inicializa o binding do Flutter, aguarda `configureDependencies()` e chama `runApp`. `TccSinglePackageApp` constrói `MaterialApp.router` com `TccTheme.light()` e `createRouter()`.

[configureDependencies](../../tcc_single_package_app/lib/di/injection.dart) usa `GetIt.instance` e chama o inicializador gerado `init()`. O [arquivo gerado](../../tcc_single_package_app/lib/di/injection.config.dart), lido junto das anotações, registra:

| Registro | Política observada |
| --- | --- |
| `http.Client` e `TccHttpClient` → `TccHttpClientImpl` | `lazySingleton`; instância criada na primeira resolução e reutilizada nesse contêiner. |
| `ProductRemoteService` e `ProductRepository` → `ProductRepositoryImpl` | `lazySingleton`; os dois fluxos usam o mesmo serviço e repositório quando resolvidos. |
| `GetProductsUseCase` e `GetProductDetailsUseCase` | `factory`; uma instância a cada resolução. |
| `ProductListCubit` e `ProductDetailsCubit` | `factory`; criados para o respectivo provider de rota. |

Registrar essas construções não executa consultas HTTP. O [router](../../tcc_single_package_app/lib/router.dart) fornece callbacks `create` aos `BlocProvider`; com a resolução preguiçosa padrão, a primeira leitura pelo `BlocBuilder` resolve o Cubit e suas dependências. No catálogo, esse callback também chama `loadProducts()`. No detalhe normal, chama `loadProduct(id)`. Quando o provider sai da árvore, ele fecha o Cubit que criou; os registros compartilhados permanecem no contêiner.

A flag `TCC_NAVIGATION_BENCHMARK` altera o instante de início da consulta do detalhe, não o registro dos pacotes ou a entrega de código. O [documento funcional](app_functionality.md#instrumentação-existente-e-próximas-etapas) descreve a ordem do callback e do HTTP, sem presumir um frame de carregamento visível antes da rede no modo normal.

## Limites da comparação e vistas

O código das funcionalidades integra o build do mesmo aplicativo. Não há mecanismo próprio de download de funcionalidades, import adiado, processo por funcionalidade ou isolamento físico de falhas. A criação tardia de um objeto pela DI não é carregamento de código pela rede.

A comparação com [múltiplos pacotes](multi_package_architecture.md) preserva Clean Architecture e o produto. Compartilhamento de classes, composição da DI e fronteiras de código são observações da implementação; não demonstram desempenho, testabilidade superior ou esforço humano de expansão. Os limites de inferência estão no método aprovado.

As vistas de [organização](../../artifacts/diagrams/single_package_architecture.mmd), [dependências estáticas](../../artifacts/diagrams/single_package_dependencies.mmd), [bootstrap](../../artifacts/diagrams/bootstrap_flow.mmd) e [requisições](../../artifacts/diagrams/product_request_flow.mmd) separam contornos, imports e chamadas. Os derivados renderizados ficam no [índice de diagramas](architecture_diagrams.md).

## Transporte controlado de 0009

A seleção de origem fica em `TccHttpClientImpl`: `TCC_BENCHMARK_DATA=true` escolhe loopback HTTP 127.0.0.1:8765, e o padrão mantém DummyJSON HTTPS. O [contrato comum](../benchmarks/controlled_inputs.md) define snapshot, hashes, reescrita de imagens, servidor e caches. Serviços, modelos, repositórios, casos de uso, Cubits, DI gerada e `Image.network` permanecem no percurso. Não foram introduzidas fronteiras de pacote nem assets de benchmark no APK. O [fluxo de consultas](../../artifacts/diagrams/product_request_flow.mmd) representa as duas origens selecionáveis. A prontidão e o preflight foram implementados em 0010; piloto e congelamento permanecem em 0011.

## Instrumentação de 0010

No build instrumental, `main` lê o run_id do Intent por MethodChannel e inicia `TccBenchmarkSession` antes da DI. Sessão, relógio e marcador de navegação ficam em utils no pacote único e em `tcc_core` no workspace, mantendo o core Dart puro. `TccCatalogProbe` fica nos widgets/design system e recebe callback da feature, sem adicionar dependência do design system no core. O probe observa as imagens reais e confirma prontidão pós-frame. Nomes de rotas permanecem em router/contratos. Não mudaram dependências, DI gerada, entidades ou regras de produto. O [contrato v2](../benchmarks/protocol_v2.md) e a [vista instrumental](../../artifacts/diagrams/benchmark_instrumentation.mmd) detalham as condições e limites.
