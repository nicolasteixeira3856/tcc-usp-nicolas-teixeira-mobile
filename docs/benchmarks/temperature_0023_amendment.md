# Emenda térmica da continuação — protocolo 2.0.2

**Decisão do autor em 7 set. 2026, posterior às 31 sessões da primeira campanha e à preparação interrompida, anterior às nove sessões restantes.** Após ser informado da leitura de bateria de 19,2 °C, o autor esclareceu que o dia estava mais frio, não conseguia ajustar a temperatura e determinou prosseguir com essa variação, registrando uma observação sobre a diferença térmica. A autorização substitui a exigência de intervenção humana para atingir o piso anterior de 20 °C.

## Mudança delimitada

A configuração sucessora de navegação remove **somente o limite inferior de temperatura da bateria**, representado por `battery_temp_min_c: null`. O valor medido continua obrigatório, numérico, finito e registrado em cada verificação. Não se inventa outro piso para acomodar a leitura de 19,2 °C. Permanecem o teto de 35 °C, carga mínima de 20%, USB ativo, estado térmico 0, configurações de tela e os demais limites ambientais e instrumentais.

O protocolo instrumental sucessor é identificado como **2.0.2**, com configuração em `docs/benchmarks/protocol_v2_2/navigation.json`, executor `session_0023.py` e parser ambiental `continuation_conditions_0023.py`. Os arquivos 2.0.1 permanecem intactos. As diferenças autorizadas na configuração são versão, descrição de finalidade, caminho do manifesto de congelamento e remoção do piso térmico. Nenhuma tolerância de layout, marcador, relógio, prontidão, duração de espera ou timeout foi ampliada.

O novo executor preserva os procedimentos de instalação, estado inicial, aquecimento, toque, prontidão e extração. A mudança está na admissibilidade ambiental e na validação de proveniência. Testes sintéticos dirigidos verificam o parser, os limites mantidos e a correspondência entre configuração antiga e nova. Não se repete o piloto físico por essa alteração do critério de entrada; a instrumentação de medição não mudou, e o piloto anterior continua identificado como suporte instrumental, não validação da equivalência térmica dos períodos.

## Recuperação da preparação sem observações

A raiz `continuation-20260907` continua interrompida e preservada. Seu lote da sessão 04 é `failed_preflight_or_setup`, com `observations: []`, sem instalação ou eventos instrumentais. Nenhuma tentativa de medição foi consumida. A posição pode receber **novo registro de preparação**, conforme a política de recuperação, sem reposição de observações.

O sucessor `continue_campaign_0023_recovery.py` reconhece apenas essa falha comprovada por hashes do manifesto, batch e inventário integral. Outros registros de execução, observações ou arquivos órfãos continuam impedindo repetição. Os cancelamentos e scripts anteriores não são apagados ou reescritos. A nova raiz será `artifacts/data/benchmark_runs_v2_1/continuation-20260907-recovery01/` e permanecerão somente as posições 04–12 do calendário original.

O manifesto instrumental 2.0.2 e o manifesto específico de recuperação são congelados e conferidos antes de iniciar a nova preparação. A cadeia vincula a base 2.0.1, o manifesto anterior de continuidade, a falha térmica, a autorização, os novos arquivos e os testes. Nenhum hash é apresentado como assinatura acadêmica do autor.

## Consequência para a comparação

As três sessões de navegação do primeiro período foram obtidas sob a faixa 20–35 °C. As nove restantes serão adquiridas com o piso removido e temperaturas registradas. **A condição térmica entre períodos não é idêntica.** A decisão foi motivada pela disponibilidade ambiental informada pelo autor, após dados parciais já existentes, e não pelo sinal ou precisão dos resultados.

O pareamento entre variantes dentro de cada sessão permanece. Não se presume que ele elimine efeitos de temperatura ou independência entre sessões. A análise mantém a média das diferenças pareadas por sessão, o peso igual das sessões e o IC pontual pré-especificado, informando as duas configurações em vez de normalizar seus hashes. A mudança ambiental limita atribuições causais e a generalização. Não se usa ausência de significância para declarar que a temperatura não influenciou os valores.

O manifesto combinado incluirá as duas configurações, períodos e a preparação fracassada separada, com zero observações. As análises de influência e blocos anteriormente previstas permanecem diagnósticas. Não se acrescenta hipótese confirmatória ou substitui a análise principal por um subconjunto favorável.

## Nota breve para o TCC

Texto a integrar na redação metodológica/discussão, complementado com as faixas efetivamente observadas após a aquisição: “A navegação foi coletada em dois períodos, e a retomada ocorreu em dia mais frio, com temperaturas de bateria inferiores às do primeiro período. Essa diferença ambiental foi registrada e constitui uma limitação da comparação, embora o pareamento entre variantes e os demais controles tenham sido mantidos.”

Esta nota não afirma ausência de efeito térmico e não transforma controles planejados em fatos antes da conferência dos lotes. O dossiê de 0023 preserva a documentação operacional detalhada. A parada no primeiro impedimento continua vigente para os limites e requisitos mantidos.
