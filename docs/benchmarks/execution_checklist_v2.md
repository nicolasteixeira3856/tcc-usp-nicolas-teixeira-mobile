# Conferência de lote — protocolo 2.0.0

Usar com o [roteiro de execução](protocol_v2_execution.md) e o manifesto congelado de 0011. Este documento substitui operacionalmente o checklist histórico, cujo conteúdo e marcações não certificam as novas coletas. A lista organiza a revisão dos arquivos produzidos; não é um pedido de aprovação humana por item.

## Antes

- [ ] Plano da métrica autorizado; calendário, código, configurações, análise, snapshot e bibliotecas conferidos com o manifesto congelado.
- [ ] Métrica e ID pertencem ao calendário; pasta exclusiva ainda não existe. Piloto/histórico/final separados.
- [ ] Nenhum build, teste, análise pesada ou outra coleta concorrente. Trava livre, repouso de 60 s registrado, host e energia conferidos.
- [ ] Flutter 3.44.1 por FVM e Dart correspondente; comandos e modos release instrumentados comuns.
- [ ] Para Android: serial autorizado, mesmo aparelho/fingerprint, tela desbloqueada, USB, geometria, fonte, brilho e estados ambientais dentro do protocolo.
- [ ] APKs de execução com fontes/flags/ABIs/bytes conferidos, incluindo SHA do APK instalado. Snapshot íntegro, servidor e reverse sem conflito.

## Durante

- [ ] Número fixo de tentativas, aquecimento separado e ordem alternada; nenhuma reposição escolhida pelos resultados.
- [ ] CPU prévia em janela registrada; espera de carga limitada e fora do intervalo. Condições do Android verificadas antes e depois.
- [ ] Build: clean/pub offline fora da janela; retorno válido, APK existente, bytes/SHA/ABIs preservados.
- [ ] Cold start: ausência de ambos os processos, novo PID e sessão, `TotalTime`/estado coerentes; sem equiparar a conteúdo pronto.
- [ ] Memória/navegação: prontidão comprovada e layout idêntico, espera fixa de 10 s mais overhead, sem perda de prontidão.
- [ ] PSS bruto com unidade/identidade; navegação com relógio/produto/fronteira e início HTTP posterior.
- [ ] Falhas, saídas e encerramento dos dois apps preservados; nenhuma remoção por valor extremo.

## Depois

- [ ] Fontes não mudaram; hashes e configuração correspondem ao congelamento.
- [ ] Servidor/encaminhamento próprios encerrados e configuração de tela restaurada ao valor anterior.
- [ ] Sessões completas identificadas; uma contraparte ou aquecimento inválido impede inclusão da sessão inteira na análise primária.
- [ ] Todos os IDs programados foram contabilizados, inclusive falhas/interrupções. Sem aumentar n ao observar intervalos largos.
- [ ] Comandos, stdout/stderr, observações e manifestos conferidos; não publicar apenas médias.
- [ ] Relatório identifica fase, versão, ambiente, exclusões, unidades e limites. Não declarar equivalência ou ausência de penalidade material.
- [ ] Resultados finais seguem para 0017; diagnósticos de piloto e tamanho por ABI não são misturados às métricas principais.

Registrar ocorrências no dossiê do plano/lote, com arquivo de origem, motivo, impacto, tentativa afetada e decisão. Configurações ou código alterados exigem versão nova e avaliação dos lotes afetados, preservando o estado anterior.
