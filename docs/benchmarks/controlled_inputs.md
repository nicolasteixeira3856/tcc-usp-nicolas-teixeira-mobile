# Dados e imagens controlados — contrato de 0009

Implementado em 5 set. 2026. Este documento descreve entradas e transporte; a prontidão foi instrumentada em 0010 e o protocolo será congelado em 0011. Não contém resultados de desempenho. O dossiê de 0009 registra a validação e seus limites.

## Cenário e proveniência

O conjunto [dummyjson-v1](../../artifacts/data/benchmark_inputs/dummyjson-v1/manifest.json) contém a resposta de `https://dummyjson.com/products`, sem parâmetros, com 30 produtos na ordem recebida, e a resposta de `/products/1`. O produto 1 foi escolhido por ser o primeiro item do catálogo, antes de qualquer medida. A resposta de detalhe foi comparada integralmente com o primeiro objeto da lista; eram iguais na captura. O servidor não implementa paginação, busca ou os detalhes dos outros 29 itens. Tocar outro produto no modo experimental produz falha HTTP explícita; o modo comum mantém todo o fluxo remoto.

A [documentação do DummyJSON](https://dummyjson.com/docs/products), consultada em 5 set. 2026, descreve esses endpoints e o limite padrão de 30 itens. A evidência do conjunto é o corpo realmente capturado, não o exemplo da documentação. DummyJSON fornece dados fictícios públicos para protótipos; os nomes/avaliações demonstrativos preservados no JSON não representam participantes desta pesquisa.

Foram obtidas 84 URLs distintas de imagens, abrangendo `thumbnail` e `images[]` dos produtos capturados. A interface atual usa somente `thumbnail`. Preservar galerias evita URLs externas nesses campos caso sejam inspecionados; não significa que todas as 84 imagens sejam carregadas no percurso medido. `meta.qrCode`, que não é consumido pelo app, permanece como campo original e não integra as imagens do cenário.

O [capturador](../../artifacts/scripts/capture_benchmark_inputs.py) registra URL, query, instante inicial/final UTC, status, cabeçalhos públicos selecionados, tamanho e SHA-256. Envia `Accept-Encoding: identity` e preserva os bytes do corpo recebido, sem interpretar esses bytes como uma captura do envelope TLS ou da transferência chunked. Não grava cookies, cabeçalhos privados ou IP do cliente. A ferramenta não repete requisições silenciosamente. Qualquer falha preserva o corpo disponível e o registro da tentativa, aborta e deixa o conjunto sem manifesto completo.

As imagens são mantidas byte a byte em arquivos `.bin`; o `Content-Type` original orienta o cliente. Pillow é usado somente para validar a decodificação e registrar formato, largura, altura e número de frames, sem redimensionamento, compressão adicional ou substituição. O manifesto liga URL original → arquivo → endpoint local → hash de conteúdo. O nome do endpoint é o hash **da URL**, distinto do hash **do conteúdo** registrado na entrada.

## Transformação reproduzível

`original/` preserva os dois corpos HTTP. `derived/` contém as respostas efetivamente servidas. O algoritmo `exact-string-recursive-v1` percorre objetos e listas, substituindo apenas strings exatamente presentes no mapa de imagens. Preserva todos os outros campos, valores e ordem dos itens. Cada alteração tem JSON Pointer, string anterior e posterior no manifesto. A serialização derivada é UTF-8, `ensure_ascii=False`, separadores compactos e um LF final; seus bytes não são apresentados como idênticos ao JSON público original.

As URLs locais são absolutas, fixadas em `http://127.0.0.1:8765/images/{hash-da-url}`. Não há reescrita conforme o cabeçalho Host, IP, variante ou horário da requisição. A ferramenta de captura só cria um diretório novo; uma recaptura exige outra versão, por exemplo `dummyjson-v2`, e não substitui v1. O protocolo deverá registrar o hash de `manifest.json`, além da versão nominal.

```powershell
# Executar com Python e Pillow disponíveis; o destino ainda não pode existir.
python -B artifacts/scripts/capture_benchmark_inputs.py --output artifacts/data/benchmark_inputs/dummyjson-v2 --version dummyjson-v2
```

Esse comando é uma nova captura pública, não a reprodução de v1. Para reproduzir v1, verificar e servir os arquivos já versionados.

## Servidor e contrato HTTP

O [servidor](../../artifacts/scripts/serve_benchmark_inputs.py) usa a biblioteca padrão Python. Antes de abrir a porta, confere tamanhos/hashes de originais, derivados e imagens, refaz a transformação e carrega os corpos em RAM. Uma alteração em disco depois dessa carga não muda os bytes da sessão; uma reinicialização exige nova verificação. Não consulta DummyJSON, não expõe pastas, não serve manifesto/arquivos arbitrários e não tem fallback para Internet.

| Aspecto | Comportamento comum às variantes |
|---|---|
| Bind | Somente `127.0.0.1`, porta do host 8765 por padrão. |
| Sucesso | GET e HEAD dos dois endpoints JSON e das 84 imagens enumeradas; status 200. HEAD tem os mesmos cabeçalhos e nenhum corpo. |
| Cabeçalhos | Content-Type fixado no manifesto, Content-Length, `Cache-Control: no-store`, `Connection: close`, `X-Tcc-Body-SHA256` e `X-Tcc-Snapshot`. Sem Date/Server variáveis, cookie ou redirecionamento. |
| Codificação/cache | Sem gzip, ranges ou 304. Cabeçalhos condicionais não alteram o corpo completo. Cada GET realiza uma transferência; `no-store` não desabilita o ImageCache do Flutter. |
| Erros | Query/fragmento: 400; rota fora da whitelist: 404; POST/PUT/PATCH/DELETE/OPTIONS: 405. Corpos de erro próprios são diagnósticos do servidor, nunca respostas públicas capturadas. Sem API de alteração de dados. |
| Registro | Um JSONL novo por sessão, sequência monotônica, instante UTC, método, endpoint conhecido, presença de query, status, bytes do corpo, hash, versão/hash do manifesto e conclusão da escrita no socket. Não registra IP, query textual, cabeçalhos recebidos ou conteúdo de produtos. |

`write_completed=true` indica que a escrita no socket terminou sem erro observado; não comprova recebimento, parsing, decodificação ou exibição pelo app. Esses marcos pertencem à verificação do cliente. A ordem entre imagens concorrentes pode variar; a equivalência deve conferir conjuntos/multiplicidades, hashes e separação das fases, sem exigir ordem incidental de callbacks.

```powershell
python -B artifacts/scripts/serve_benchmark_inputs.py --verify-only --log unused.jsonl
python -B artifacts/scripts/serve_benchmark_inputs.py --log artifacts/data/refactor/0009/session-example.jsonl
```

O diretório do log deve existir e o arquivo deve ser novo. `--verify-only` não cria log nem abre porta. O servidor sinaliza `ready` com o hash do manifesto em stdout depois do bind. Encerrar com Ctrl+C. Uma execução de benchmark deverá identificá-lo por sessão/observação; não misturar tráfego de verificadores, outro app ou ferramenta durante a coleta.

## Seleção simétrica e Android

Ambos os `TccHttpClientImpl` selecionam a base em compilação:

| Build | Base do JSON | Imagens |
|---|---|---|
| Sem flag ou `TCC_BENCHMARK_DATA=false` | `https://dummyjson.com` | URLs públicas recebidas normalmente. |
| `TCC_BENCHMARK_DATA=true` | `http://127.0.0.1:8765` | URLs locais já escritas no JSON derivado. |

Nenhuma entidade, modelo ou imagem é incorporada como asset do APK experimental. Permanecem `http.Client`, services, `jsonDecode`/modelos, repositórios, casos de uso, Cubits e `Image.network`. As anotações/arquivos gerados de DI não mudaram. A flag de dados é independente de `TCC_NAVIGATION_BENCHMARK`; selecionar snapshot não altera sozinho a janela do marcador de navegação.

O Android recebe política de rede idêntica nas variantes, permitindo HTTP claro apenas para `127.0.0.1`, com proibição padrão para outras origens. Essa configuração segue o mecanismo de [Network Security Configuration do Android](https://developer.android.com/privacy-and-security/security-config), consultado em 5 set. 2026. Ela também acompanha o build comum, sem trocar sua base HTTPS. Não foi adicionada permissão global de tráfego claro nem confiança em certificados de teste.

Executar os builds na raiz de cada app, mantendo modo e flags iguais:

```powershell
# Diretórios: tcc_single_package_app e tcc_multi_package_app/apps/tcc_app.
fvm flutter build apk --release --dart-define=TCC_BENCHMARK_DATA=true
```

No Android físico, o transporte previsto é USB com encaminhamento explícito, sem Wi-Fi/LAN:

```powershell
adb devices -l
adb -s SERIAL_DO_APARELHO reverse tcp:8765 tcp:8765
adb -s SERIAL_DO_APARELHO reverse --list
# Instalar os APKs correspondentes e iniciar somente a variante da observação.
# Ao encerrar esta sessão, remover apenas o encaminhamento criado para ela:
adb -s SERIAL_DO_APARELHO reverse --remove tcp:8765
```

Antes de configurar, conferir se já há encaminhamento nessa porta e preservar a situação anterior quando necessário. A porta vista pelo app permanece 8765. Se o host precisar de outra porta, usar `--port N` no servidor e `reverse tcp:8765 tcp:N`; registrar essa escolha. Não trocar a origem no payload por IP de LAN. Desconexão USB ou servidor ausente deve produzir falha, sem retorno automático à API pública.

**Transporte efetivamente validado em 0009:** loopback HTTP no Windows entre o servidor e os aplicativos executados pelo harness Flutter, com DI e imagens reais. O ADB retornou lista vazia de dispositivos; não houve execução no Android físico ou prova do túnel USB nesta etapa. Os builds release verificam a compilabilidade da configuração. Conferir o túnel e a política Android no aparelho no preflight de 0010/0011 antes de qualquer observação final; essa condição não transforma as capturas locais em resultados Android.

## Caches, aquecimento e limites

| Categoria | Controle ou limite |
|---|---|
| Servidor | Corpos verificados/precarregados em RAM antes do sinal `ready`; sem consulta a disco por GET. Threads e escalonamento do host ainda existem, portanto não se promete latência constante. |
| HTTP | Sem cache de resposta no código próprio; servidor `no-store`, conexão encerrada por resposta, sem cache condicional. Não simula TLS/CDN ou latência pública. |
| Imagem Flutter | `Image.network` continua usando o cache de imagens em memória. Fechar uma rota não limpa esse cache. O detalhe pode reutilizar a thumbnail já decodificada do produto 1. |
| Processo | Encerrar e verificar ausência do PID remove o estado em memória daquele processo. Não equivale a limpar caches do SO, reiniciar o aparelho ou esvaziar todos os caches. |
| Viewport | `ListView` pode construir/carregar itens próximos fora da tela. Registrar geometria, orientação, escala e imagens efetivamente requisitadas. Não confundir prefetch com visibilidade. |
| Aquecimento | É execução separada, identificada e excluída da amostra. Estabilização, número suficiente de aquecimentos e unidade independente serão definidos no piloto de 0011. |

O servidor controla **conteúdo e política HTTP**, não garante duração fixa ou elimina custo de transporte/decodificação. Não alterar o snapshot para acomodar resultados. Se o cenário ou os controles mudarem, versionar e decidir quais verificações/coletas precisam ser refeitas. Nenhum lote histórico foi reclassificado.

## Contrato de prontidão implementado em 0010

O identificador é `catalog-ready-v1`, implementado de forma simétrica em 0010. O [contrato v2](protocol_v2.md) e o dossiê detalham código, transporte fragmentado e validações. A cadeia aplicada é:

1. Iniciar uma tentativa identificada (`run_id`, número de tentativa/geração), com snapshot e produto alvo conhecidos. Retry, nova navegação ou mudança de viewport invalida callbacks da geração anterior.
2. Observar `ProductListStatus.success`, 30 IDs na ordem do manifesto e catálogo no topo, sem rolagem programática para carregar tudo. Estado vazio/falha não vale como pronto.
3. Após o layout, determinar os widgets de imagem que intersectam a área **visível do viewport de catálogo**, respeitando clipping/scroll, orientação, dimensões lógicas/físicas, DPR e escala de texto. Guardar os IDs e URLs desse conjunto; não usar apenas a existência de widgets montados nem aguardar os 30/84 recursos.
4. Para cada imagem desse conjunto, observar resolução/decodificação bem-sucedida do mesmo ImageStream usado pelo widget, inclusive resposta síncrona de cache. Evento de bytes baixados não basta; erro/placeholder invalida a tentativa. Não injetar imagem fake, não alterar cacheWidth/cacheHeight e não usar precache de toda a lista para facilitar o marcador.
5. Aguardar callback pós-frame **posterior à aplicação das imagens decodificadas**, revalidar estado, geração, viewport e conjunto visível, e só então emitir um único marcador de sucesso. Se o conjunto mudar durante o processo, reiniciar a verificação dentro do timeout total. O callback é um marco do framework, sem alegar exibição física no painel ou rasterização terminada.
6. O coletor correlaciona processo/PID e execução, rejeita marcadores antigos/duplicados/incompletos e inicia a janela fixa de estabilização somente depois do sucesso. Duração dessa janela e timeout total serão justificados no piloto. Timeout, processo ausente, imagem em erro, divergência de dados/viewport ou marcador faltante invalidam a observação; preservar a causa.

Campos emitidos ou correlacionados pelo coletor em 0010: versão do contrato, run_id/geração, PID correlacionado pelo coletor, versão/hash do snapshot, produto alvo, status/quantidade/IDs do catálogo, geometria do viewport/DPR/escala, IDs/URLs visíveis, confirmação de decodificação, sequência do frame/callback e timestamp monotônico. A origem/hash executados devem ser ligados ao manifesto da sessão; não declarar que um marcador prova hashes HTTP se a instrumentação não os verificou.

HTTP do detalhe continua fora da janela de navegação instrumentada. Catálogo pronto é pré-condição de memória/navegação; não redefine o cold start de processo. A verificação visual de 0009 aguarda imagens montadas e animações apenas como QA local; não implementa ou valida retroativamente esse contrato instrumental.

A lacuna de Android físico registrada historicamente em 0009 foi tratada nas verificações de 0010. Seus resultados e limitações estão no dossiê correspondente, sem reescrever as provas de 0009. Os comandos de build acima selecionam apenas dados: para coletar com os marcos v2, usar as quatro definições e o run_id descritos em [protocol_v2.md](protocol_v2.md).
