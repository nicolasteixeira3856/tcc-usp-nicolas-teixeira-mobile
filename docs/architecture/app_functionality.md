# Funcionamento comum dos aplicativos

As duas variantes implementam o mesmo produto: um catálogo que consulta produtos e abre seus detalhes, sem autenticação ou outras funcionalidades de comércio. Este documento concentra o comportamento compartilhado; as arquiteturas de [pacote único](single_package_architecture.md) e [múltiplos pacotes](multi_package_architecture.md) explicam onde cada responsabilidade está implementada.

A [matriz de paridade de 0007](../parity/parity_matrix.md) relaciona contratos, testes e capturas aos cenários examinados. A consolidação documental de 0008 descreve esse código; não representa uma nova coleta ou equivalência absoluta para qualquer ambiente e entrada.

## Dados JSON e imagens

No build comum, o cliente de produção utiliza `https://dummyjson.com`. Em builds com `TCC_BENCHMARK_DATA=true`, ambas as variantes usam `http://127.0.0.1:8765`, conforme o [contrato de dados controlados](../benchmarks/controlled_inputs.md). O catálogo solicita `GET /products`; o detalhe solicita `GET /products/{id}`. Os serviços não acrescentam query parameters. O cliente próprio não configura cabeçalhos personalizados, timeout, retentativa automática ou cache de respostas. Os metadados de paginação são lidos, mas a aplicação não solicita páginas adicionais.

As fontes correspondentes são o [cliente do pacote único](../../tcc_single_package_app/lib/utils/tcc_http_client_impl.dart), o [cliente do core](../../tcc_multi_package_app/packages/tcc_core/lib/src/http/tcc_http_client_impl.dart), o [serviço combinado](../../tcc_single_package_app/lib/data/services/product_remote_service.dart) e os serviços de [catálogo](../../tcc_multi_package_app/packages/features/catalog_feature/lib/src/data/services/product_remote_service.dart) e [detalhe](../../tcc_multi_package_app/packages/features/details_feature/lib/src/data/services/product_details_remote_service.dart).

| Dado consumido | Conversão e uso observados |
| --- | --- |
| `products`, `total`, `skip`, `limit` | A resposta de catálogo contém a lista e metadados numéricos. A ordem dos produtos é preservada. Somente a lista de entidades segue para a UI. |
| `id` e `stock` | Números convertidos para `int`; identificam o produto e representam o estoque. |
| `price` e `rating` | Números convertidos para `double`; preço e avaliação aparecem no card. |
| `title`, `description`, `category`, `thumbnail` | Strings obrigatórias no modelo; título, descrição, categoria e URL de imagem. |
| `brand` | String opcional no modelo. Ausente ou null torna-se `Sem marca` na entidade. |

O [modelo e sua conversão](../../tcc_single_package_app/lib/data/models/product_model.dart) e o [parsing gerado](../../tcc_single_package_app/lib/data/models/product_model.g.dart) exemplificam o contrato equivalente das variantes. O detalhe faz sua própria consulta pelo ID; o produto exibido no catálogo não é enviado como objeto de dados para a outra tela.

**JSON e imagens percorrem caminhos diferentes.** O JSON passa por `TccHttpClient`, serviço, modelo, repositório, caso de uso e Cubit. As imagens são solicitadas por `Image.network` nos cards e no conteúdo de detalhe, usando `thumbnail`; não passam pelo `TccHttpClient` nem pelo repositório de produtos. Se uma imagem falha, o widget apresenta o placeholder de imagem indisponível; essa falha não transforma o estado de sucesso dos dados em falha de consulta.

## Consulta, parsing e estados

Os serviços verificam o status HTTP antes do parsing. Status entre 200 e 299 seguem para a conversão; demais status são classificados como `TccNetworkFailure`. Exceções do transporte recebem a mesma categoria. JSON malformado e `TypeError` de formato/tipo no bloco `jsonDecode`/`fromJson` viram `TccParsingFailure`. A captura de `TypeError` é restrita a essa fronteira.

O repositório converte modelos em entidades e retorna `Success` ou `Failure`, via `result_dart`. Preserva falhas `TccFailure` e converte `Exception` inesperada em `TccUnexpectedFailure`. Erros de programação fora da fronteira de parsing, como `StateError`, não são escondidos por um tratamento geral novo.

As rotas fornecem callbacks `create` aos `BlocProvider`. A resolução é preguiçosa: a primeira leitura do `BlocBuilder` resolve o Cubit. No catálogo, esse callback chama `loadProducts()`; no detalhe normal, chama `loadProduct(id)`. Essa ordem não garante que um frame de carregamento seja apresentado antes de iniciar o HTTP normal.

| Fluxo | Estados e ações da interface |
| --- | --- |
| Catálogo inicial/em carga | `initial` e `loading` apresentam o componente de carregamento. |
| Catálogo com dados | `success` apresenta cards com imagem, título, categoria, preço e avaliação. |
| Catálogo vazio | `empty` apresenta `Nenhum produto encontrado` e a ação `Recarregar`. |
| Falha do catálogo | `failure` apresenta mensagem e `Tentar novamente`. |
| Detalhe inicial/em carga | `initial` e `loading` apresentam o componente de carregamento. |
| Detalhe com dados | `success` apresenta imagem, título, categoria, marca, estoque, preço e descrição. |
| Falha do detalhe | `failure` apresenta mensagem e `Tentar novamente`. HTTP 404 é falha, não um estado vazio de detalhe. |

A carga e a retentativa emitem um novo estado loading, limpando conteúdo e mensagem anteriores. O retry repete a mesma operação e conserva o ID no detalhe. As mensagens públicas são **“Não foi possível carregar os produtos. Tente novamente.”** e **“Não foi possível carregar o produto. Tente novamente.”**, respectivamente; não exibem classes ou detalhes internos das exceções.

Após a espera do caso de uso, os Cubits verificam `isClosed` antes de emitir a resposta. Isso evita emissão após o descarte de uma tela que tinha uma carga pendente; não cancela HTTP nem estabelece uma política para cargas concorrentes. Os [Cubits de catálogo](../../tcc_single_package_app/lib/ui/catalog/product_list_cubit.dart) e [detalhe](../../tcc_single_package_app/lib/ui/details/product_details_cubit.dart) mostram esse comportamento, espelhado nas features.

## Navegação e retorno

O catálogo ocupa `/`, com nome `catalog`. O toque no card chama `pushNamed(product-details)` com o parâmetro `id`, para `/products/:id`, preservando o catálogo na pilha. Na variante de múltiplos pacotes, nomes, caminhos e chave do parâmetro estão em [tcc_route_contracts.dart](../../tcc_multi_package_app/packages/tcc_navigation_contracts/lib/src/tcc_route_contracts.dart).

A rota aceita o segmento quando `int.tryParse` produz um inteiro; zero e negativos continuam sujeitos à consulta. Um segmento não interpretável como inteiro apresenta `Produto invalido`, sem criar o Cubit ou buscar o detalhe. Sua ação `Voltar ao catalogo` usa `goNamed(catalog)`. Ausência do segmento e URLs desconhecidas não receberam uma política geral nova.

A AppBar e o retorno do sistema usam a política composta na rota: `pop` quando há página anterior; `goNamed(catalog)` em entrada direta sem pilha. O scaffold recebe o callback e utiliza `PopScope` para a recuperação quando o pop não acontece, sem repeti-lo depois de um pop bem-sucedido. O retorno empilhado conserva o catálogo existente; o retorno de uma entrada direta cria o catálogo e inicia sua consulta. A ação explícita do erro garante o destino catálogo, sem prometer nova consulta quando essa página já existe.

Os [testes de navegação do pacote único](../../tcc_single_package_app/test/router_navigation_test.dart), os [testes do host modular](../../tcc_multi_package_app/apps/tcc_app/test/tcc_app_navigation_test.dart) e o [contrato de navegação](../parity/navigation_behavior.md) detalham os cenários. O [fluxo de navegação](../../artifacts/diagrams/product_navigation.mmd) representa decisões e recuperação, não dependências estáticas.

## Apresentação

As telas utilizam Material 3, `TccTheme`, componentes Tcc e `AnimatedSwitcher` de 180 ms para mudanças de estado. O tema define `FadeUpwardsPageTransitionsBuilder` para Android; cards e detalhes contêm `Hero` com tag derivada do ID. A presença de Hero não garante que a imagem de destino esteja pronta durante toda navegação.

Os componentes têm a mesma apresentação nos cenários verificados. O card local recebe `Product`; o card do design system recebe seus campos e callback, evitando dependência na entidade de uma feature. Essa diferença de API está na [tabela de fronteiras](../parity/architecture_boundaries.md), e os componentes/medidas estão no [inventário](../parity/component_inventory.md). Não se deduz igualdade de binários a partir da equivalência visual.

## Instrumentação existente e próximas etapas

A instrumentação v2 exige `TCC_BENCHMARK_INSTRUMENTATION=true`, dados controlados, SHA do snapshot e run_id recebido no bootstrap Android. A navegação exige também `TCC_NAVIGATION_BENCHMARK=true`. O catálogo inicia o relógio imediatamente antes de `pushNamed`; o provider de detalhe resolve o Cubit sem consultar dados. O callback pós-frame encerra o intervalo e só então chama `loadProduct(id)`. O campo histórico `data_preloaded` foi retirado dos eventos novos; nenhuma pré-carga do detalhe é alegada.

No catálogo em sucesso, `TccCatalogProbe` observa a decodificação das imagens realmente visíveis e confirma estado/geometria em um frame subsequente. O coletor exige o marcador completo, confere dados/PID, aguarda estabilização e revalida antes da memória ou toque. Erros, timeout e perda de estado preservam a tentativa como inválida. Isso não altera o Cubit, as regras do produto ou a apresentação normal.

O snapshot `dummyjson-v1` mantém 30 produtos, detalhe do produto 1 e 84 imagens. Somente thumbnails usadas pelo produto são carregadas; não há precache de galerias ou de toda a lista. No modo normal, permanecem a API pública e as imagens originais. O [contrato v2](../benchmarks/protocol_v2.md) documenta HTTP, fragmentação dos eventos Android, unidades e arquivos; o dossiê de 0010 contém validações técnicas, sem substituir piloto/congelamento de 0011.

As vistas de [requisições](../../artifacts/diagrams/product_request_flow.mmd), [bootstrap](../../artifacts/diagrams/bootstrap_flow.mmd) e [instrumentação](../../artifacts/diagrams/benchmark_instrumentation.mmd) distinguem o produto e as observações separadas. O callback não comprova apresentação física, fim de rasterização ou de animação. A instrumentação nova não valida retroativamente os lotes históricos.
