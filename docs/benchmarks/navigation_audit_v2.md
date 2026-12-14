# Auditoria de navegação — plano 0015

Auditoria dos arquivos concluída em 7 set. 2026. Foram reconciliadas **12 sessões, 144 tentativas, 48 observações de aquecimento excluídas e 48 pares retidos (96 observações)**. As 12 sessões são elegíveis para a análise previamente especificada. Não foi identificada falha de aquisição nem necessidade de recoleta. Não houve acesso ao aparelho, build ou aquisição nesta etapa.

## Janela efetivamente medida

A duração é a diferença entre marcas do mesmo relógio monotônico Dart, imediatamente antes de `pushNamed` e no primeiro callback pós-frame do detalhe **exibindo carregamento**. O estado inicial do Cubit já produz esse visual; `loadProduct` é chamado depois do fechamento. Portanto, não se afirma que o Cubit tenha entrado em seu estado formal de carregamento dentro da janela.

O início HTTP do detalhe ocorre depois do evento de fechamento nas 144 tentativas. Esse ordenamento é comprovado pelos eventos do aplicativo, com identidade de execução, PID, relógio e snapshot. O log UTC do servidor confirma as respostas servidas e sua associação temporal às observações; não é uma identificação autenticada do processo cliente nem a prova usada para ordenar microssegundos do relógio Dart.

O indicador não inclui despacho do toque ADB ou disponibilidade do conteúdo de detalhe. Não mede rasterização concluída, fim da animação ou apresentação física no painel. Requisições do catálogo e de suas imagens ocorrem na preparação anterior à navegação.

## Integridade e preparação

Os valores foram reextraídos dos registros brutos de logcat e confrontados com os eventos e métricas salvos. Foram conferidos fragmentos, sequência, leituras intermediárias, duração estritamente positiva, identidade, configuração, release, APK instalado, snapshot, calendário, pareamento e inclusão. Nenhum valor ou evento anterior foi corrigido ou substituído.

A prontidão confirma catálogo em sucesso, imagens **do viewport** decodificadas e verificação pós-frame. Há cinco imagens visíveis; sete imagens foram solicitadas pelo aplicativo. A preparação, a geometria do produto 1, viewport, DPR, escala de texto e toque foram confrontados com a configuração congelada. A menor distância entre prontidão e início, no próprio relógio Dart, foi de **10,255850 s**, compatível com a espera mínima de dez segundos.

As 1.296 respostas HTTP preservadas correspondem a catálogo, sete imagens e detalhe em cada uma das 144 observações. Foram reconciliadas com o snapshot, status e conclusão da escrita. O evento `catalog_invalidated` com motivo `route_not_current`, posterior ao fechamento, é consequência esperada da saída do catálogo; não é perda de prontidão anterior à medição.

As verificações ambientais e de espelhamento antes/depois das observações foram revalidadas nos registros. O controle de espelhamento verifica especificamente o processo usado pelo Android Studio; não comprova monitoramento contínuo de todo software de streaming. As amostras de CPU do host na preparação também não demonstram exclusividade durante toda a medição.

## Períodos e elegibilidade

| Período | Sessões | Protocolo | Tentativas | Aquecimentos excluídos | Pares retidos | Temperatura antes/depois |
|---|---|---|---:|---:|---:|---|
| Original | s01–s03 | 2.0.1 | 36 | 12 | 12 | 21,4–22,0 °C |
| Recuperação | s04–s12 | 2.0.2 | 108 | 36 | 36 | 18,7–20,9 °C |
| Total | 12 sessões | Configurações preservadas | 144 | 48 | 48 | Dois períodos distintos |

A emenda 2.0.2 retirou somente o piso térmico antes da recuperação autorizada. Os hashes de configuração reais permanecem associados a cada sessão. A preparação de s04 interrompida a 19,2 °C tem **zero observações**, permanece preservada e não integra a amostra nem aumenta o número de sessões. As duas campanhas não são apresentadas como uma aquisição ininterrupta.

Temperatura, período e uso normal do aparelho entre períodos podem contribuir para a variação. O pareamento é interno às sessões; não se pressupõe igualdade de caches entre os períodos nem independência entre sessões do mesmo aparelho. A análise principal mantém as 12 sessões e seus pesos iguais, conforme o plano preservado. A auditoria não autoriza atribuir à modularização uma diferença causal isolada da condição térmica, nem declarar equivalência ou ausência de penalidade material.

## Rastreabilidade e encaminhamento

O dossiê de 0015 reúne o comando reproduzível, resultados, testes, inventário de hashes e tabelas por observação, par e sessão. Microssegundos inteiros foram preservados; a conversão para milissegundos é `us / 1000`, sem arredondamento editorial dos derivados.

O registro comum de achados reúne esta auditoria com cold start, memória e o fechamento de aquisição. O plano 0017 poderá analisar os cinco indicadores a partir desses arquivos, após autorização própria. Esta auditoria não executou estimadores, intervalos de confiança, gráficos ou edição do DOCX.
