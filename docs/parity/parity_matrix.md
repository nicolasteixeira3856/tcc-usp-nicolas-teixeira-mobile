# Matriz de paridade funcional — 0007

Atualizada em 5 set. 2026. Escopo: mesmo catálogo e detalhe implementados em pacote único e múltiplos pacotes, ambos com Clean Architecture. Esta matriz registra contratos examinados e evidências concluídas. Não é uma afirmação de equivalência para todos os aparelhos, entradas, escalas ou condições de rede, nem resultado de desempenho.

## Evidências e limites de cada verificação

| Referência | Natureza | Fonte |
|---|---|---|
| D | Inspeção de dependências, SDK, entidades, componentes e Android, preservando o diagnóstico anterior às correções | Auditoria de dependências |
| E | Código e testes determinísticos de HTTP, modelos, repositórios, casos de uso e Cubits | Revisão de dados e estados |
| N | Código e testes de rotas, voltar, retentativa e ordem do marcador | Revisão de navegação |
| V | Capturas de widgets em host, com fixture e viewport comuns; comparação de pixels | Comparação dos nove pares |
| G | Verificação integrada com FVM: formatação, análise, testes e builds diagnósticos | Registros de execução |
| A | Inspeção local do manifest, ABIs e recursos dos APKs release, sem instalar ou executar no aparelho | Validação dos APKs |

Os testes de dados usam transporte em memória. Os testes de navegação usam DI real com `TccHttpClient` substituído por fake. A captura visual também mantém serviços, repositórios e Cubits reais, substitui o transporte por respostas sintéticas e controla a imagem recebida por `Image.network`. Nenhuma dessas verificações consulta a API pública ou implementa o servidor HTTP de benchmark previsto em 0009.

## Contratos verificados

| Elemento | Comportamento comum às variantes | Verificação concluída |
|---|---|---|
| API e parâmetros | HTTPS DummyJSON; GET `/products` e `/products/{id}`; sem query adicionada pelo cliente | D; E: URI, método e caminho exatos |
| Transporte | Cliente HTTP, sem cache de aplicação, timeout ou retry automático configurados no código próprio | D; E: resposta e falha de transporte. Não exclui mecanismos internos da biblioteca |
| Status HTTP | 200–299 é sucesso; demais status falham antes do parsing | E: limites 199/200/299/300 e exemplos 404/500 |
| Lista e paginação | Lê `products`, `total`, `skip`, `limit`; conserva ordem; não solicita páginas adicionais | E: parsing, metadados e lista vazia |
| Produto | Mesmos nove campos, tipos e `Equatable.props` | D: entidades idênticas; E: parsing e conversão |
| Números e marca | Preço/avaliação convertidos para `double`; marca ausente/null vira `Sem marca` | E: casos equivalentes nos modelos |
| JSON malformado | `TccParsingFailure` | E: catálogo e detalhe |
| Payload com forma/tipo inválidos | `TypeError` convertido em falha somente na fronteira de parsing | E: null/lista, campos obrigatórios e tipos inválidos |
| Repositórios e casos de uso | Preservam falhas de domínio e ID; exceção inesperada tem classificação comum | E: sucesso, falha, vazio e `StateError` fora do parsing |
| Catálogo inicial/carregando | Indicador, sem conteúdo/mensagem anteriores | E: estados; V: `catalog_loading` |
| Catálogo com dados | Cards, ordem, textos e imagem equivalentes | E: sucesso; V: `catalog_success` |
| Catálogo vazio | Estado `empty`, texto e ação `Recarregar` | E: vazio; V: `catalog_empty` |
| Falha no catálogo | Estado `failure`, mensagem pública fixa e `Tentar novamente` | E: erro/retry; V: `catalog_error` |
| Detalhe carregando | Indicador, sem produto/mensagem anteriores | E: estados; V: `details_loading` |
| Detalhe com dados | Mesmo produto, imagem e conteúdo | E: sucesso; V: `details_success` |
| Falha/HTTP 404 no detalhe | Estado `failure`; retentativa conserva ID; não é estado vazio | E e N: falha e retry; V: `details_error` |
| Mensagens públicas | Literais por fluxo; não mostram classe de falha ou texto técnico da exceção | E: textos completos; V: duas telas de falha |
| Resposta após descarte | Sem emissão depois de `close`, para solicitação já pendente | E: sucesso e falha controlados por `Completer`; não é cancelamento de rede |
| Card → detalhe | `pushNamed` com ID, conservando o catálogo | N: fluxo normal e nova navegação após falha |
| Voltar com pilha | AppBar e sistema retornam à página anterior por pop | N: catálogo preservado e erro empilhado |
| Entrada direta | AppBar e sistema abrem catálogo se não houver página anterior | N: detalhe com sucesso, HTTP 404 e ID não numérico |
| ID não numérico | `Produto invalido`, sem buscar detalhe; ação `Voltar ao catalogo` | N: dois IDs e recuperação; V: `invalid_id` |
| Ícones/componentes | MaterialIcons, tema e componentes equivalentes; API do cartão respeita a fronteira de pacotes | D; V: telas representativas, incluindo voltar e placeholder |
| Falha de imagem no catálogo | Placeholder equivalente no card | V: `catalog_image_error`; inspeção do `errorBuilder` |
| Fonte Cupertino | Dependência exclusiva removida do pacote único; versões comuns preservadas | D: causa e decisão; G: resolução e build; A: zero entradas Cupertino e fonte Material idêntica |
| Android | Recursos equivalentes, IDs próprios distintos; INTERNET declarado em main nas duas variantes | D: fontes; A: manifest final, atividades e mesmas ABIs |
| Fronteira do marcador | Uma emissão antes do HTTP do detalhe, no callback do estado de carregamento | N: teste isolado com flag habilitada em cada variante; arquivos do marcador preservados |

As mensagens são `Não foi possível carregar os produtos. Tente novamente.` e `Não foi possível carregar o produto. Tente novamente.`. O [funcionamento comum](../architecture/app_functionality.md) detalha a recuperação e o [contrato de navegação](navigation_behavior.md) distingue pop de recuperação por destino.

## Execução integrada e captura visual

O pacote único concluiu **63 testes** na suíte completa. O workspace concluiu **74 testes**: 3 nos contratos de navegação, 7 no core, 2 no design system, 26 no catálogo, 21 no detalhe e 15 no app. Os logs e metadados estão em single-test e multi-test. As contagens refletem a organização das suítes, não qualidade arquitetural medida. Os subconjuntos registrados em E/N repetem parte desses cenários e não devem ser somados ao total como casos adicionais.

Formatação e análise passaram nas duas variantes, incluindo análise dos pacotes Dart puros. Os testes adicionais de ordem do marcador passaram com `TCC_NAVIGATION_BENCHMARK=true` em cada app. Os dois comandos `fvm flutter build apk --release --no-pub` terminaram com saída 0: pacote único e múltiplos pacotes. São builds de validação; sua duração e tamanho não constituem amostras do novo experimento.

A inspeção A confirmou INTERNET, IDs/atividades corretos, ABIs iguais, nenhuma entrada Cupertino e MaterialIcons idêntico, com 2.136 bytes. Os builds emitiram o mesmo aviso de fonte Cupertino esperada e ausente; o aviso permanece nos logs, apesar de nenhum ícone das telas examinadas exigir essa fonte. Não se afirma compilação sem warnings. A igualdade foi conferida nos recursos e nos nove cenários Android representados por widgets no host, sem alegar validação de todas as plataformas.

Os nove cenários visuais foram capturados nas duas variantes em **390×844 pixels**, DPR 1 e escala de texto 1, com respostas e imagem sintéticas iguais. A comparação encontrou **zero pixels diferentes em cada par**. A coordenação inspecionou as nove imagens canônicas, legíveis e sem overflow nesse viewport. Os comandos finais com harnesses formatados estão em single-visual-audited e multi-visual-audited, ambos com saída 0. Os arquivos estão em pacote único e múltiplos pacotes. Essa evidência é QA de widgets no host; não comprova funcionamento em aparelho, rasterização Android, todos os tamanhos de tela ou desempenho.

## Diferenças aceitas e próximos limites

Permanecem diferenças estruturais intencionais: pacotes próprios, distribuição dos contratos/serviços, composição de DI e rotas, ferramentas de workspace, identificadores de instalação distintos e API do cartão por campos no design system. Nos APKs, todos os recursos Flutter coincidem exceto `NOTICES.Z`: o workspace contém avisos de Melos e dependências de suas ferramentas. Esses avisos legais são preservados e discriminados na análise de composição de 0012, sem adicionar ferramentas artificiais ao pacote único. Não se exige identidade binária de todo o APK.

O diagnóstico final de dependências confirma 28 dependências externas de execução iguais, lockfiles com 97/111 pacotes e somente as 14 ferramentas de Melos exclusivas do workspace. A conferência dos avisos encontrou exatamente essas 14 etiquetas adicionais no `NOTICES.Z`, nenhuma exclusiva do pacote único. Produto, semântica dos campos e aparência examinada são equivalentes. `ProductListState.copyWith`, presente apenas no pacote único, não participa do fluxo auditado e foi preservado.

Zero e IDs inteiros negativos seguem para a consulta; ausência do segmento não corresponde à rota de detalhe. Não foram implementados fallback global para URLs desconhecidas, cancelamento de HTTP, arbitragem de requisições simultâneas ou garantia visual para todos os estados de falha de imagem. O detalhe possui placeholder equivalente por inspeção de código, mas o cenário específico de imagem de detalhe indisponível não integra os nove pares V.

Os registros acima descrevem 0007. Dados HTTP controlados e instrumentação foram acrescentados em 0009/0010; protocolo/amostra/margens e coletas finais permanecem em 0011–0017. As alterações de 0007 afetam os binários; não reclassificam como atuais os lotes de agosto, que permanecem preservados. Resultados de testabilidade, isolamento, esforço humano ou desempenho não são inferidos desta matriz.

## Extensão de paridade em 0009

O [modo controlado](../benchmarks/controlled_inputs.md) acrescenta seleção por build idêntica nos dois `TccHttpClientImpl`, sem mudar o padrão público. A política Android é equivalente e permite HTTP claro somente no loopback. Snapshot, servidor, testes do transporte e QA visual com DI/HTTP/decodificação reais estão no dossiê de 0009. As evidências de 0007 acima continuam descrevendo seu próprio estado e não são reclassificadas. A validação local de 0009 não comprova prontidão instrumental ou execução no Android físico.

## Extensão de paridade em 0010

Sessão/relógio, eventos HTTP, prontidão das imagens visíveis e fechamento de navegação foram implementados nas duas variantes. O canal Android tem o mesmo contrato; os helpers de sessão/navegação permanecem Dart puro e o probe de UI mantém callbacks sem acoplar design system ao core. Testes simétricos verificam imagem pendente/erro, invalidação por rolagem, produto/relógio, transporte de eventos longos e fechamento antes do HTTP. O dossiê de 0010 registra verificações locais e no Android, incluindo tentativas inválidas. A instrumentação compõe igualmente os builds experimentais; o protocolo deve reconhecer seu custo. A igualdade de conjuntos visíveis e geometria é exigida no lote, sem concluir igualdade estatística de desempenho.
