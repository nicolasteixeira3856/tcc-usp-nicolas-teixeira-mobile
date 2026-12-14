# Inventário de componentes equivalentes

Os componentes definem a mesma linguagem visual nas duas variantes. No pacote único, pertencem a `tcc_single_package_app/lib/widgets/`; no workspace, a `tcc_multi_package_app/packages/tcc_design_system/lib/src/`. As diferenças de caminhos e de interfaces necessárias às fronteiras de pacotes não constituem, por si, diferença de produto.

| Componente | Contrato e comportamento comum |
|---|---|
| `TccTheme` | Material 3, `ColorScheme.fromSeed` com `0xFF006875`, fundo `0xFFF8FAFA`, cards/chips com raio 8 e transição Android `FadeUpwardsPageTransitionsBuilder`. |
| `TccAppScaffold` | Título, corpo, flag `canPop` e callback opcional `onBack`. O callback permite voltar com fallback de entrada direta sem introduzir dependência de `go_router` no design system. |
| `TccPrimaryButton` | Texto, callback e ícone opcional; usa `FilledButton` ou `FilledButton.icon`. |
| `TccLoadingView` | Indicador circular centralizado. |
| `TccErrorView` | Título, mensagem opcional e callback. `retryLabel` tem padrão `Tentar novamente`; `retryIcon` tem padrão `Icons.refresh`. Rota não numérica escolhe `Voltar ao catalogo` e `Icons.view_list_outlined`. |
| `TccEmptyStateView` | `Nenhum produto encontrado`, ícone de inventário e ação `Recarregar`. |
| `TccProductCard` | Imagem 72×72, placeholder de falha, título, categoria, preço com duas casas, avaliação com uma casa e sufixo `estrelas`, Hero pelo ID e callback de toque. |

Os raios e dimensões no código Flutter estão em pixels lógicos. Não devem ser interpretados como pixels físicos universais nem como medidas de formatação do Word.

## API diferente do cartão

O cartão do pacote único recebe `Product product`; o design system recebe `id`, `title`, `category`, `price`, `rating` e `thumbnail`, além de `onTap`. A feature passa esses mesmos campos da entidade. Essa API mantém o design system independente da entidade de uma feature e preserva a aparência, o texto e o comportamento. Não se deve criar dependência inversa apenas para igualar assinaturas.

As entidades `Product` e os mapeamentos dos modelos preservam campos, tipos, nulabilidade e fallback `Sem marca`. O fluxo de toque é composto pela tela: o cartão não conhece a rota; o chamador inicia o marcador quando habilitado e usa `pushNamed`.

## Ícones e recursos

Ambos os apps mantêm `uses-material-design: true`, sem fontes customizadas ou assets próprios declarados. A dependência acidental `cupertino_icons`, antes exclusiva do pacote único, foi removida em 0007. No Flutter 3.44.1 fixado, `BackButtonIcon` usa a família MaterialIcons, inclusive no default iOS/macOS; a remoção não requer mudar o tema ou o botão de voltar. Os ícones Android de launcher e recursos de splash/estilos foram comparados entre variantes.

A inspeção dos APKs confirmou MaterialIcons idêntico e nenhuma entrada Cupertino nas duas variantes. Os dois builds ainda emitem o mesmo aviso de família Cupertino esperada e ausente; não foram apresentados como compilação sem warnings. O uso efetivo e as telas representativas foram conferidos para o escopo Android, sem pretensão de validar todas as plataformas ou componentes Flutter.

O único recurso Flutter diferente nos APKs é `NOTICES.Z`, contendo avisos adicionais de Melos e dependências de suas ferramentas no workspace. Esses avisos são preservados e serão discriminados na análise de composição de 0012; não se acrescentam ferramentas artificiais ao pacote único.

A auditoria de dependências preserva o estado anterior à correção, os hashes, os defaults do SDK e uma seção posterior com a inspeção dos APKs. A [matriz de paridade](parity_matrix.md) distingue inspeção de fontes, testes e capturas visuais. Igualdade de componentes não é resultado medido de desempenho.
