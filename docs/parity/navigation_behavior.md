# Comportamento de navegação

As variantes usam as mesmas rotas nomeadas: `catalog`, em `/`, e `product-details`, em `/products/:id`. A navegação do catálogo para o detalhe usa `context.pushNamed(...)` com o parâmetro `id`, preservando a listagem na pilha. Os nomes migrados em 0006 não alteraram esses contratos. O plano 0007 normaliza a recuperação de rota inválida e de entrada direta; a [matriz de paridade](parity_matrix.md) separa código, testes e evidência visual.

## Acesso ao detalhe e classificação do identificador

| Entrada | Comportamento comum |
|---|---|
| Toque em um card | `pushNamed(product-details)` empilha o detalhe sobre o catálogo. |
| `/products/:id`, com `int.tryParse` válido | Cria o Cubit do detalhe e consulta o identificador, sujeito ao modo de benchmark descrito abaixo. |
| `/products/:id`, com valor não interpretável como inteiro | Exibe `Produto invalido`, com ação `Voltar ao catalogo`, sem criar o Cubit nem consultar o detalhe. |
| Inteiro inexistente na API, como uma resposta HTTP 404 | Exibe a falha da consulta com `Tentar novamente`; a tentativa repete o mesmo ID. Não vira estado vazio nem erro de parsing do parâmetro. |

O critério local é a conversão por `int.tryParse`, sem validação adicional de positividade: zero e inteiros negativos seguem para a camada de dados. A ausência do segmento de ID não corresponde ao padrão `/products/:id`; 0007 não amplia o escopo para um tratamento geral de todas as URLs desconhecidas.

## Voltar e recuperar

O botão da AppBar e o retorno do sistema seguem a mesma política nas telas de detalhe: se há página anterior, retornam por `pop`; se a rota foi aberta diretamente, sem pilha anterior, abrem `catalog` por `goNamed`. Essa política vale para detalhe em carregamento, sucesso, falha HTTP e erro de ID não numérico.

O `pop` de um detalhe empilhado recupera o catálogo existente, conservando seu estado e posição quando a tela permanece na pilha. O fallback de entrada direta por `goNamed(catalog)` constrói o fluxo do catálogo e carrega a listagem. A ação explícita `Voltar ao catalogo` do erro não numérico também usa `goNamed(catalog)`, mesmo quando existe pilha; ela garante o destino indicado, sem prometer recarregamento quando o catálogo já existe. Não deve ser confundida com o botão voltar.

`TccAppScaffold` recebe um callback `onBack`, sem importar `go_router`. As rotas compõem esse callback com `canPop`, `pop` e `goNamed`. O scaffold usa `BackButton` na AppBar e `PopScope` para aplicar o fallback quando o sistema não realiza o pop. As APIs e mensagens correspondentes são equivalentes nas duas variantes, conforme o [inventário de componentes](component_inventory.md).

O [fluxo Mermaid](../../artifacts/diagrams/product_navigation.mmd) e sua [renderização](../../artifacts/diagrams/product_navigation.svg) representam essa sequência. A arquitetura de pacotes e as dependências entre camadas têm diagramas separados.

## Fronteira da medição de latência

A janela de navegação começa imediatamente antes de `pushNamed`, por `Stopwatch` monotônico, e termina no primeiro callback pós-frame da tela de detalhe em carregamento. O catálogo já fornece o identificador necessário a esse estado. O callback não comprova apresentação física no painel, rasterização concluída ou fim da animação.

Nos builds instrumentais v2 com `TCC_NAVIGATION_BENCHMARK=true`, `WidgetsBinding.instance.addPostFrameCallback` registra o término e somente depois inicia a busca do detalhe. O HTTP posterior fica fora da medição. Fora desse modo, o marcador permanece inativo e a busca começa na composição da rota. A correção de recuperação de 0007 preserva o início no card e essa ordem de callback/busca; não produz um novo resultado de benchmark.

No pacote único, a instrumentação fica em `lib/utils`; no workspace, reside em `tcc_core` desde 0010, comunicando as features sem acoplamento direto. O protocolo histórico usou o produto 1 e dois segundos antes do toque. Essa espera não comprova, por si, prontidão do catálogo ou das imagens. Os coletores v2 de 0010 exigem prontidão real antes da estabilização e correlacionam execução, PID, relógio e produto, com HTTP posterior ao fechamento. O piloto e as condições definitivas pertencem a 0011. Consultar o [contrato v2](../benchmarks/protocol_v2.md).

Consulte o escopo vigente, o método e a orientação dos benchmarks. O escopo de agosto e seus resultados permanecem históricos; as correções atuais não lhes atribuem retroativamente paridade normalizada.
