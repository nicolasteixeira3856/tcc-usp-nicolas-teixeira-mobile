"""Produz o relatório do piloto a partir da auditoria e análises verificadas."""
import json
from pathlib import Path
import statistics

from benchmark_runtime import ROOT


def main():
    folder = ROOT / 'artifacts/data/refactor/0011'
    output = folder / 'pilot_report.md'
    if output.exists():
        raise SystemExit('Report exists; review changes explicitly.')
    pilot = json.loads((folder / 'pilot_validation.json').read_text(encoding='utf-8'))
    audit = json.loads((folder / 'parity_and_apk_audit.json').read_text(encoding='utf-8'))
    if pilot['status'] != 'passed' or audit['status'] != 'passed':
        raise ValueError('Validated pilot and APK audit required')
    labels = {'build': ('Build', 's', 2, 1), 'cold-start': ('Cold start', 'ms', 4, 2),
              'memory': ('PSS', 'MB', 4, 2), 'navigation': ('Navegação', 'ms', 4, 2)}
    rows, details, cost_rows, warmup_rows = [], [], [], []
    attempts = retained = 0
    for metric, decision in pilot['sample_sizes'].items():
        label, unit, pairs, warmups = labels[metric]
        n = decision['chosen']['sessions']
        attempts += n * 2 * (pairs + warmups); retained += n * pairs
        rows.append(f"| {label} | {decision['session_sd']:.4f} {unit} | {decision['session_sd_upper80']:.4f} {unit} | "
                    f"{decision['heuristic_precision_target']:g} {unit} | {n} | {n * pairs} | "
                    f"{decision['chosen']['half_width_upper80']:.4f} {unit} | "
                    f"{'Sim' if decision['target_met_in_planning'] else 'Não; teto de recursos'} |")
        result = json.loads((folder / f'analysis_{metric}.json').read_text(encoding='utf-8'))
        values = ', '.join(f"{s['difference']:.4f}" for s in result['sessions'])
        for variant, variant_label in [('single', 'Único'), ('multi', 'Múltiplos')]:
            warm = [p[variant] for p in result['pairs_including_warmup'] if p['warmup']]
            kept = [p[variant] for p in result['pairs_including_warmup'] if not p['warmup']]
            warmup_rows.append(f"| {label} ({unit}) | {variant_label} | {statistics.median(warm):.4f} | "
                               f"{statistics.median(kept):.4f} | {min(kept):.4f} a {max(kept):.4f} |")
        details.append(f"- {label}: médias de diferenças por sessão = {values} {unit}; "
                       f"meia largura prevista com desvio nominal = {decision['chosen']['half_width_nominal']:.4f} {unit}; "
                       f"sensibilidade ao limite superior de 95% do desvio = {decision['chosen']['half_width_upper95']:.4f} {unit}.")
        from datetime import datetime
        durations = []
        for name in result['sources_sha256']:
            batch = json.loads((ROOT / name).read_text(encoding='utf-8'))
            durations.append((datetime.fromisoformat(batch['finished_at_utc']) - datetime.fromisoformat(batch['started_at_utc'])).total_seconds())
        cost_rows.append(f"| {label} | {statistics.mean(durations)/60:.1f} min | {n*(statistics.mean(durations)+60)/60:.1f} min |")
    stability = json.loads((folder / 'memory_stability_diagnostic.json').read_text(encoding='utf-8'))
    memory_rows = []
    for variant, label in [('single_package', 'Pacote único'), ('multi_package', 'Múltiplos pacotes')]:
        values = [r['change_mb'] for r in stability if r['variant'] == variant and not r['warmup']]
        memory_rows.append(f"| {label} | {len(values)} | {statistics.mean(values):.4f} | {statistics.median(values):.4f} | {min(values):.4f} a {max(values):.4f} |")
    text = """# Piloto físico e decisões do protocolo 2.0.0

Este relatório pertence ao plano 0011. O piloto verificou a viabilidade dos instrumentos e dimensionou as próximas coletas; **nenhuma observação deste dossiê integra a amostra final**. A execução começou em 5 set. 2026, horário de Brasília; os registros UTC são a referência exata de cada sessão. O [registro prévio](pilot_design.json) e sua [emenda de carga](pilot_design_v2.json) antecedem o calendário aceito. O [plano analítico](../../../../docs/benchmarks/protocol_v2_analysis.md) e o [roteiro de execução](../../../../docs/benchmarks/protocol_v2_execution.md) especificam as decisões.

## Evidência e intercorrências

Foram concluídas três sessões de build e três de cada métrica Android: **12 sessões, 126 tentativas válidas, 42 observações de aquecimento e 42 pares retidos somente para o piloto**. Os 18 builds incluem seis observações de aquecimento; cada métrica Android tem 36 lançamentos, incluindo 12 aquecimentos. A [validação agregada](pilot_validation.json) identifica lotes e hashes, conferidos também contra os arquivos individuais e as saídas integrais dos comandos.

A primeira sessão de build, anterior à emenda, foi preservada como calibração: seis tentativas, sendo um aquecimento recusado por carga de CPU de 25,49% e cinco observações tecnicamente válidas. Toda essa sessão foi excluída do dimensionamento. A emenda manteve o limite de 20% e acrescentou espera limitada em janelas de 3 s, antes do intervalo medido, reiniciando o calendário completo. Não se usou o sinal do efeito para modificar a amostra.

As preparações da segunda e terceira sessões de cold start tiveram timeout de instalação, **sem observações coletadas**. As [recuperações da segunda](pilot_setup_recovery.json) e [terceira sessão](pilot_setup_recovery_2.json) preservam as falhas e os caminhos novos. O autor informou o bloqueio por aviso do Google Play e confirmou o aceite manual. Também houve reinício do servidor ADB durante a primeira investigação; não é possível atribuir o sucesso exclusivamente a essa intervenção. Nenhuma verificação de segurança foi desativada e nenhum valor medido foi substituído.

## Ambiente, paridade e marcos

O [inventário](inventory.json) registra Windows, AMD Ryzen 7 5800X3D, energia de alto desempenho, Flutter 3.44.1/Dart 3.12.1 por FVM, Android físico SM-S948B, Android 16/API 36, arm64-v8a e identidade do aparelho. Os lotes contêm versões, condições do host, bateria, temperatura e estado térmico antes/depois das observações. Carga do host de até 20% antes da janela, bateria de pelo menos 20%, USB energizado, temperatura entre 20 e 35 °C e status térmico 0 são controles operacionais; não demonstram ausência de DVFS/interferência durante toda a execução. Não se validou thermal headroom. Taxas mínima/máxima de refresh foram reportadas como `null`; não se afirma frequência fixa.

As fontes dos aplicativos permanecem byte a byte iguais às validadas em 0010. Os 147 testes Flutter daquela etapa (68 e 79) não foram repetidos em 0011: sua proveniência está explicitada na [auditoria de paridade/APKs](parity_and_apk_audit.json). A nova validação física confirmou os eventos e contratos executados. Snapshot, JSON, imagens, fontes visuais, layout e viewport são comuns. A diferença entre os assets Flutter das variantes se restringe a `NOTICES.Z`, relativa a avisos legais já documentados; não há asset visual diferente.

Todos os indicadores usam **release instrumentado**. Cold start exige ausência de PID e `TotalTime` de lançamento frio do processo, com caches preservados; não espera catálogo pronto. Memória exige catálogo em sucesso, imagens visíveis decodificadas e confirmação pós-frame, depois espera mínima de 10 s a partir da recepção pelo host e verificações ADB. Navegação parte desse catálogo e mede o relógio interno antes de `pushNamed` até o callback pós-frame do detalhe em carregamento, exigindo início HTTP posterior. Não mede rasterização completa, apresentação física ou fim da animação. O custo comum da instrumentação e do transporte local delimita o cenário.

## Dimensionamento congelado

A regra registrada seleciona de oito a doze sessões por métrica, mantendo dois pares observados por sessão de build e quatro por sessão Android. Usa o limite superior de 80% do desvio padrão entre médias de diferenças de sessão e a meia largura do IC t pontual de 95%. Três sessões piloto oferecem informação limitada; a análise registra sensibilidade ao limite de 95% e ao desvio nominal. As metas são resoluções heurísticas de planejamento, **não margens práticas ou perceptivas**.

| Indicador | Desvio entre sessões | Limite superior 80% | Meta de meia largura | Sessões finais | Pares finais previstos | Meia largura prevista | Meta no planejamento |
|---|---|---|---|---|---|---|---|
""" + '\n'.join(rows) + '\n\n' + '\n'.join(details) + f"""

O calendário totaliza **{attempts} tentativas finais programadas, incluindo aquecimentos, e {retained} pares observados previstos**. São números de planejamento; ainda não foram executados. A composição de APK é diagnosticada separadamente em 0012. Não há reposição automática, aumento da amostra por resultados intermediários ou exclusão por lentidão. Sessão incompleta fica fora da inferência primária; preservam-se tentativas e perdas. Menos de seis sessões completas implica descrição sem IC principal.

O IC usa médias de sessão com pesos iguais, sob pressupostos condicionais de independência e normalidade aproximada. Sessões no mesmo ambiente não são novos aparelhos nem prova de independência. Os diagnósticos previstos incluem ordem, tendência, influência por sessão e agrupamento de sessões adjacentes. Os quatro ICs são pontuais, sem alegação de cobertura simultânea. Não foi encontrada margem externa defensável para estas fronteiras: não serão realizados TOST, não inferioridade ou alegação de “sem penalidade material”.

## Leitura posterior de PSS

Diferença em MB decimal: leitura posterior após mais 5 s menos a leitura principal. A tabela usa os 12 lançamentos observados por variante; aquecimentos também estão preservados no [diagnóstico integral](memory_stability_diagnostic.json).

| Variante | Leituras pareadas | Mudança média (MB) | Mediana (MB) | Faixa (MB) |
|---|---|---|---|---|
""" + '\n'.join(memory_rows) + """

A espera de 10 s define um ponto operacional após prontidão, não um equilíbrio universal. Consultar PSS pode perturbar o processo; duas leituras não demonstram ausência de deriva. A coleta final preserva somente a leitura principal, sem introduzir o diagnóstico na amostra. Mudanças tardias e variação temporal devem limitar a interpretação, não servir de filtro para remover observações.

## Aquecimentos e amplitude observada

As medianas agregadas abaixo são diagnósticas, sem teste sobre lançamentos tratados como independentes. O calendário retém dois pares de aquecimento por sessão Android, cobrindo as duas ordens antes dos pares observados. Build tem um par excluído para preparação inicial do pipeline. Essa escolha operacional oferece execução prévia para ambas as variantes; os valores não demonstram estabilização universal ou independência. As séries completas em ordem temporal permanecem nos JSONs de análise e deverão acompanhar a inspeção dos lotes finais.

| Indicador | Variante | Mediana dos aquecimentos | Mediana dos observados | Faixa dos observados |
|---|---|---|---|---|
""" + '\n'.join(warmup_rows) + """

## APK, integridade e reprodução

Os nove builds por variante produziram tamanhos constantes: **49.363.818 bytes = 49,363818 MB** em pacote único e **49.448.754 bytes = 49,448754 MB** em múltiplos pacotes. A diferença piloto é **84.936 bytes = 0,084936 MB**. Não são resultados finais. Cada variante teve nove hashes diferentes, portanto tamanho constante não implica identidade de arquivo.

A auditoria verificou as 18 reconstruções: todas as entradas ZIP (conteúdo, tamanho, compressão e timestamps) coincidiram com o respectivo APK de execução validado em 0010. Os bytes anteriores e posteriores ao APK Signing Block também coincidiram. As diferenças identificadas ficaram no item `0x504b4453` desse bloco. A estrutura é documentada no [AOSP](https://source.android.com/docs/security/features/apksigning/v2); esta análise não descriptografa o item nem atribui sua implementação somente pelo identificador. Metadados, assinatura, licenças e identificação não podem ser apresentados como diferença de código funcional sem decomposição.

Para executar Android, congela-se o mesmo par binário usado na validação e em todos os pilotos, com origem explícita em 0010. Os builds finais de 0012 medirão build/APK; não trocarão silenciosamente o par dos testes Android. As cópias locais preservadas não integram o Git devido ao tamanho; outra máquina precisa receber esses binários e conferir seus hashes. A inferência de execução é condicionada a esse par, sem estimar variabilidade entre compilações.

## Recursos, complementos e continuidade

A projeção abaixo usa a duração média das três sessões aceitas de cada métrica, acrescentando 60 s de repouso por sessão. Essa média pode conter espera de instalação observada no piloto; não antecipa novas esperas manuais ou imprevistos. Diagnósticos de composição e redação ficam fora. Memória final terá uma leitura a menos, de modo que sua projeção pelo piloto é conservadora nesse aspecto.

| Indicador | Sessão piloto média | Calendário final estimado com repousos |
|---|---|---|
""" + '\n'.join(cost_rows) + """

O registro prévio descartou os complementos condicionais de 0016 para preservar os cinco indicadores, análise, redação e validação integral no Word dentro do prazo desejado. Build incremental requer outro desenho de caches/alterações; ciclos de memória e frames criam estimandos distintos. A decisão precedeu os resultados finais. Não foi executado complemento nem iniciado outro plano em 0011.

O manifesto de congelamento vincula fontes, lockfiles, configuração por métrica, snapshot, piloto e análise. Regras de finais de linha permitem recriar os bytes executados no checkout Git do Windows; os dados brutos mantêm seus hashes. As verificações de entrega e de checkout ficam no dossiê. O próximo plano autorizado individualmente será 0012, para build, tamanho e composição.
"""
    output.write_text(text, encoding='utf-8', newline='\n')
    print('Pilot report generated from verified observations and registered decisions.')


if __name__ == '__main__':
    main()
