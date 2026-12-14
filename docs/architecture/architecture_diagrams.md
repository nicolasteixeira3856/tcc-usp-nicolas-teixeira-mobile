# Diagramas de arquitetura

Estas vistas descrevem o código das duas variantes após a paridade de 0007, a consolidação de 0008 e os controles de 0009/0010. Ambas usam Clean Architecture; diferem na organização do código próprio em pacote único ou múltiplos pacotes. As figuras separam organização, dependência de código e execução. Não representam resultados medidos, processos independentes ou entrega de código sob demanda.

O [registro canônico](../../artifacts/diagrams/architecture_registry.json) relaciona cada fonte Mermaid aos arquivos de código examinados. O manifesto de renderização registra hashes, ferramentas, dimensões e prévias. A [tabela de fronteiras](../parity/architecture_boundaries.md) explica as responsabilidades observadas; o guia de exportação reúne reprodução e aplicação posterior no Word.

| Perspectiva | Fonte editável | Saídas |
|---|---|---|
| Organização do pacote único | [Mermaid](../../artifacts/diagrams/single_package_architecture.mmd) | [SVG](../../artifacts/diagrams/single_package_architecture.svg) · [PNG](../../artifacts/diagrams/single_package_architecture.png) |
| Organização dos múltiplos pacotes | [Mermaid](../../artifacts/diagrams/multi_package_architecture.mmd) | [SVG](../../artifacts/diagrams/multi_package_architecture.svg) · [PNG](../../artifacts/diagrams/multi_package_architecture.png) |
| Dependências internas selecionadas do pacote único | [Mermaid](../../artifacts/diagrams/single_package_dependencies.mmd) | [SVG](../../artifacts/diagrams/single_package_dependencies.svg) · [PNG](../../artifacts/diagrams/single_package_dependencies.png) |
| Dependências entre os pacotes próprios | [Mermaid](../../artifacts/diagrams/multi_package_dependencies.mmd) | [SVG](../../artifacts/diagrams/multi_package_dependencies.svg) · [PNG](../../artifacts/diagrams/multi_package_dependencies.png) |
| Bootstrap e primeira consulta | [Mermaid](../../artifacts/diagrams/bootstrap_flow.mmd) | [SVG](../../artifacts/diagrams/bootstrap_flow.svg) · [PNG](../../artifacts/diagrams/bootstrap_flow.png) |
| Consulta JSON e obtenção de imagens | [Mermaid](../../artifacts/diagrams/product_request_flow.mmd) | [SVG](../../artifacts/diagrams/product_request_flow.svg) · [PNG](../../artifacts/diagrams/product_request_flow.png) |
| Marcos instrumentais de 0010 | [Mermaid](../../artifacts/diagrams/benchmark_instrumentation.mmd) | [SVG](../../artifacts/diagrams/benchmark_instrumentation.svg) · [PNG](../../artifacts/diagrams/benchmark_instrumentation.png) |
| Navegação e recuperação comuns, preservadas de 0007 | [Mermaid](../../artifacts/diagrams/product_navigation.mmd) | [SVG](../../artifacts/diagrams/product_navigation.svg) · [PNG](../../artifacts/diagrams/product_navigation.png) |

## Organização do código

Na [vista de pacote único](../../artifacts/diagrams/single_package_architecture.svg), o contorno externo identifica o pacote próprio e seu código Dart em `lib/`. Os grupos internos são responsabilidades, sem fronteiras de pacotes próprios: composição, camadas do produto e apoio local. Não há setas visíveis nesta perspectiva; as ligações invisíveis do Mermaid servem apenas ao posicionamento. `widgets/` contém tema e componentes; `utils/` contém HTTP, falhas e marcador. A [descrição da variante](single_package_architecture.md) detalha os caminhos.

Na [vista de múltiplos pacotes](../../artifacts/diagrams/multi_package_architecture.svg), o contorno externo identifica o workspace. O host, as duas features e os três compartilhados são seis pacotes próprios distintos. Os grupos `packages/features` e `packages / compartilhados` organizam a leitura e não criam pacotes adicionais. O host compõe DI, tema e rotas; cada feature mantém Domain, Data e UI, com exports de rotas e DI. Core e contratos são Dart puro; design system depende de Flutter. A [descrição da variante](multi_package_architecture.md) registra barrels e composição.

Legendas candidatas: `Figura N. Organização do código próprio na variante de pacote único` e `Figura N. Organização do código próprio na variante de múltiplos pacotes`.

## Dependências de código

Na [vista interna do pacote único](../../artifacts/diagrams/single_package_dependencies.svg), `A → B` significa que arquivos do grupo A importam elementos do grupo B. UI e Dados dependem de Domínio; UI também usa widgets e utils. Dados usa a abstração HTTP de utils. O card local usa `Product`, por isso existe `widgets → Domínio`. A vista agrega seis relações principais; exclui composição em `main.dart`, `router.dart` e DI, dependências externas e detalhes por arquivo. Não é um grafo completo de todos os imports. Domain não passa a depender de Data porque a DI fornece a implementação do repositório.

Na [vista entre pacotes](../../artifacts/diagrams/multi_package_dependencies.svg), cada seta contínua combina dependência declarada em `pubspec.yaml` e import direto observado no código de produção em `lib/`, incluindo arquivos gerados. O tracejado `tcc_app → tcc_navigation_contracts` representa dependência declarada sem import direto no `lib/` do host. Os testes do host importam esse pacote, mas estão fora do recorte da figura. São **11 relações declaradas e dez relações de importação de código próprio**. Dependências externas e ferramentas do workspace não estão desenhadas.

Catálogo e detalhe importam core, design system e contratos; não importam um ao outro. Os compartilhados não importam features. A disposição lateral reduz sobreposições, mas alguns segmentos ainda se cruzam: cruzamentos sem nó não significam junção, nova dependência ou comunicação entre features. Seguir a origem e a ponta de cada seta. A ligação tracejada desta figura não significa HTTP; sua legenda é específica desta perspectiva.

Legendas candidatas: `Figura N. Dependências internas selecionadas da variante de pacote único` e `Figura N. Dependências declaradas e importadas entre pacotes próprios`.

## Bootstrap e execução

O [fluxo de bootstrap](../../artifacts/diagrams/bootstrap_flow.svg) compara **percursos alternativos de dois executáveis**. Não descreve duas configurações executadas pelo mesmo `main`. Cada variante prepara o binding por `WidgetsFlutterBinding.ensureInitialized()`; no build instrumental, lê o run_id por MethodChannel e inicia a sessão. Em seguida aguarda seu registro de dependências. O pacote único usa `configureDependencies()` e `getIt.init()`. O host usa `configureTccAppDependencies()`, que registra core, catálogo e detalhe, nessa ordem, no mesmo `GetIt.instance`.

Registrar dependências antecede `runApp`. Na rota de catálogo, `BlocProvider` fornece `ProductListCubit`; o primeiro acesso resolve a factory do Cubit e do caso de uso, com resolução dos objetos lazy necessários. Cliente HTTP, serviços e repositórios são lazy singletons; não fazem uma consulta por serem registrados. `loadProducts()` inicia a consulta JSON. Setas desta vista significam próxima etapa de execução, sem representar imports. O código das features já está integrado ao build: resolução preguiçosa de objetos não entrega código novo.

O [fluxo de dados e imagens](../../artifacts/diagrams/product_request_flow.svg) detalha as chamadas após o carregamento inicial emitido pelo Cubit. O caso de uso invoca o contrato de repositório, cuja implementação foi fornecida pela DI. O repositório chama o serviço, o serviço usa `TccHttpClient` e a implementação HTTP acessa `/products` ou `/products/{id}` na origem selecionada no build (DummyJSON ou snapshot HTTP). O serviço interpreta os modelos; o repositório converte modelos em entidades. O resultado retorna pela cadeia aguardada até o Cubit. A representação omite as setas de retorno para manter a leitura.

O Cubit publica sucesso, vazio ou falha conforme o fluxo. **Vazio é estado exclusivo do catálogo**; no detalhe há carregamento, sucesso e falha. A tela reage pelo `BlocBuilder`. Em sucesso, o card ou detalhe usa `Image.network` com `thumbnail` da entidade: a obtenção da imagem segue a pilha de imagens Flutter e não passa pelo serviço/repositório nem por `TccHttpClient`. Caches podem evitar uma nova transferência da mesma imagem. Nesta figura, setas contínuas indicam chamadas ou dados emitidos segundo o rótulo; tracejados indicam acesso HTTP.

As vistas incluem a seleção de dados implementada em 0009 e o bootstrap instrumental de 0010. A vista adicional de instrumentação separa observações de cold start, memória e navegação, explicando prontidão e estabilização; não significa coleta simultânea das três métricas. O fluxo de dados não altera o limite da latência de navegação, encerrada no primeiro callback pós-frame do detalhe, com a consulta subsequente fora do intervalo. Nenhuma destas figuras certifica o protocolo de coleta.

Legendas candidatas: `Figura N. Bootstrap das variantes e início da consulta do catálogo` e `Figura N. Fluxo de consulta de produtos e obtenção de imagens`.

## Navegação preservada e seleção acadêmica

O [fluxo de navegação](../../artifacts/diagrams/product_navigation.svg), criado e validado em 0007, foi preservado integralmente. O critério local do ID é `int.tryParse`; um inteiro pode resultar em sucesso ou falha HTTP. ID não numérico mostra erro com ação para catálogo. Voltar preserva a página anterior quando há pilha; sem página anterior, AppBar e retorno do sistema recuperam o catálogo. O diagrama resume rotas que correspondem a `/products/:id`, sem inventar tratamento de URLs desconhecidas. A [descrição de navegação](../parity/navigation_behavior.md) delimita esses cenários.

Legenda candidata: `Figura N. Fluxo de navegação e recuperação comum às variantes`.

O conjunto é documentação operacional; não obriga inserir oito figuras no TCC. Selecionar as que sustentem o método e a comparação, evitando repetição. Legendas candidatas não fixam numeração. Fonte, nota, chamada anterior e escala serão conferidas no Word. As seis vistas de 0008 têm fonte Mermaid única, SVG com texto nativo e PNG; a reprodução e o QA estão no guia e no parecer de renderização. O DOCX não foi editado nesta etapa.

## Atualização de transporte em 0009

O fluxo `product_request_flow` agora identifica a seleção da origem em compilação: DummyJSON no padrão e snapshot HTTP em 127.0.0.1:8765 no benchmark. A imagem usa a URL fornecida no JSON, pública ou reescrita para o snapshot. Permanecem as mesmas camadas e fronteiras. O [contrato operacional](../benchmarks/controlled_inputs.md) esclarece endpoints, flags, cache e encaminhamento Android; o dossiê de 0009 guarda o render daquela etapa. Os renders de 0008/0009 permanecem históricos.

## Atualização instrumental de 0010

O core agora contém sessão e marcador; contratos mantêm apenas nomes/caminhos/parâmetros de rotas. Nenhuma dependência de pacote foi adicionada. O bootstrap registra o canal/sessão antes da DI. A nova [vista instrumental](../../artifacts/diagrams/benchmark_instrumentation.svg) usa setas de sequência e ramifica observações separadas: processo frio, catálogo pronto seguido de PSS ou navegação seguida de HTTP. O dossiê atual guarda o render e suas verificações.

## Protocolo de 0011

0011 acrescentou controles ambientais, calendário e elegibilidade aos coletores externos, sem alterar fontes, camadas, rotas ou marcos dos aplicativos. Os grafos permaneceram iguais. A renderização foi vinculada aos bytes atuais do coletor no dossiê de 0011; a verificação comparou os Mermaid, SVGs e PNGs com o estado inicial. O [protocolo congelado](../benchmarks/protocol_v2.md) define as condições de execução que não são representadas como novas dependências do aplicativo.
