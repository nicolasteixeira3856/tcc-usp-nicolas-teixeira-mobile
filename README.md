# Modularização em Flutter: arquitetura e desempenho de aplicações móveis

Material de reprodução do Trabalho de Conclusão de Curso de **Nícolas Teixeira Guerra Garcia** (USP). O estudo compara duas implementações Flutter funcionalmente equivalentes de um catálogo de produtos com tela de detalhe: código próprio em **pacote único** e em **múltiplos pacotes**, ambas com Clean Architecture.

Este repositório reúne o código-fonte das duas variantes, os scripts de coleta, auditoria e análise, o protocolo experimental com suas emendas, os dados brutos da campanha final e os manifestos SHA-256. O texto do TCC não está aqui; ele fica no acervo da biblioteca da USP.

## O que foi medido

| Indicador | Medida | Sessões | Pares retidos |
|---|---|---:|---:|
| Tempo de build | duração do comando `flutter build apk --release`, em segundos | 8 | 16 |
| Tamanho do APK | bytes do APK universal, em MB decimais | — | — |
| Cold start | `TotalTime` de `am start -W`, em milissegundos | 12 | 48 |
| Memória | `TOTAL PSS` de `dumpsys meminfo`, em MB decimais | 8 | 32 |
| Navegação | de `pushNamed` ao primeiro frame do detalhe, em milissegundos | 12 | 48 |

A campanha final somou 40 sessões, 432 tentativas (144 aquecimentos excluídos) e 144 pares retidos. O build rodou em um host Windows 11; as métricas de execução, em um Samsung SM-S948B físico com Android 16. As definições, os limites de cada medida e as condições de coleta estão em [methodology_v2_final.md](docs/benchmarks/methodology_v2_final.md); os resultados, em [statistical_analysis_v2_final.md](docs/benchmarks/statistical_analysis_v2_final.md).

## Estrutura

| Caminho | Conteúdo |
|---|---|
| [tcc_single_package_app/](tcc_single_package_app/) | Variante de pacote único |
| [tcc_multi_package_app/](tcc_multi_package_app/) | Variante de múltiplos pacotes (host em `apps/tcc_app`, pacotes em `packages/`) |
| [docs/benchmarks/](docs/benchmarks/) | Protocolo 2.0.0, emendas 2.0.1 e 2.0.2, plano analítico, metodologia executada, auditorias e resultados |
| [docs/architecture/](docs/architecture/) e [docs/parity/](docs/parity/) | Arquitetura das variantes e contratos de paridade entre elas |
| [artifacts/scripts/](artifacts/scripts/) | Scripts de coleta, auditoria, análise e reprodução numérica, com testes |
| [artifacts/data/benchmark_runs_v2_1/](artifacts/data/benchmark_runs_v2_1/) | Dados brutos: logs, recibos de comando e de observação das 432 tentativas |
| [artifacts/data/refactor/0017/](artifacts/data/refactor/0017/) | Tabelas derivadas: `observations.csv`, `pairs.csv`, `sessions.csv`, `summary.json` e composição dos APKs |
| [artifacts/charts/](artifacts/charts/) | Planilha `Analise_benchmarks_0017.xlsx`, com os dados dos gráficos |
| [artifacts/data/benchmark_inputs/](artifacts/data/benchmark_inputs/) | Snapshot das respostas e imagens do DummyJSON servido localmente durante as medições |
| [artifacts/diagrams/](artifacts/diagrams/) | Diagramas de arquitetura (Mermaid, SVG e PNG) |

Os números de quatro dígitos que aparecem em nomes de pastas e scripts (0011, 0012, 0017, 0022, 0023) identificam etapas internas do trabalho: 0011 é o piloto e o congelamento do protocolo, 0012 e 0023 são os dois períodos de coleta, 0017 é a análise e 0022 é a reprodução numérica.

## Reproduzir os números

A reprodução parte dos logs e recibos brutos, extrai de novo os 432 valores, refaz pares, médias por sessão, estatísticas descritivas e intervalos de confiança, e compara tudo com as tabelas publicadas. Não acessa telefone, rede, Flutter ou Office.

Requer exatamente **Python 3.14.5, NumPy 2.5.2 e SciPy 1.18.1**; o script confere as versões e para se forem outras. Com [uv](https://docs.astral.sh/uv/):

```text
uv venv --python 3.14.5 .venv
uv pip install --python .venv -r requirements-numerical.txt
.venv/Scripts/python -B artifacts/scripts/reproduce_numerical_0022.py --output reproduction-output
```

No Linux ou macOS, o interpretador fica em `.venv/bin/python`. A pasta de saída precisa ser nova. O resultado esperado é `"status": "passed"` com 2.629 comparações numéricas. Os detalhes do que é e do que não é refeito estão em [README_REPRODUCAO.md](README_REPRODUCAO.md).

## Compilar e testar os aplicativos

Flutter **3.44.1 via [FVM](https://fvm.app/)** (fixado em `.fvmrc`).

```text
cd tcc_single_package_app
fvm flutter pub get
fvm flutter analyze
fvm flutter test
```

```text
cd tcc_multi_package_app
fvm flutter pub get
fvm dart run melos run analyze
fvm dart run melos run test:all
```

Sem configuração adicional, os aplicativos consomem a API pública do DummyJSON. Nas medições, a flag `TCC_BENCHMARK_DATA=true` apontava para o snapshot local servido por `artifacts/scripts/serve_benchmark_inputs.py`, conforme [controlled_inputs.md](docs/benchmarks/controlled_inputs.md).

## Refazer a coleta

Os scripts de coleta estão publicados como registro do método, com as configurações executadas em `docs/benchmarks/protocol_v2_1/` e `protocol_v2_2/`. Repetir a aquisição exige um aparelho Android físico com depuração USB, ADB e o ambiente descrito na metodologia. Alguns scripts de preparação e congelamento consultam arquivos de trabalho que não fazem parte deste repositório e não rodam aqui sem adaptação. Uma nova coleta produz novos dados, com outro aparelho e outras condições; ela não recria os arquivos desta campanha.

## Aplicar o método a outro aplicativo

Este repositório permite conferir os números do estudo e serve de modelo de método. Ele não é uma ferramenta genérica de benchmark: os coletores foram escritos para estas duas variantes e para o aparelho da campanha, e não rodam em outro aplicativo sem adaptação.

O que vale para qualquer par de aplicativos, sem alteração:

- o desenho experimental descrito em [protocol_v2.md](docs/benchmarks/protocol_v2.md) e [protocol_v2_analysis.md](docs/benchmarks/protocol_v2_analysis.md): pares alternados, aquecimentos excluídos, sessões, tentativas fixas sem reposição e critérios de invalidação;
- as medidas de build, cold start e memória, que usam comandos padrão do Flutter e do Android (`flutter build apk`, `am start -W` e `dumpsys meminfo`);
- o cálculo de pares, médias por sessão e intervalos de confiança, que depende apenas de tabelas no formato de `observations.csv`.

O que precisa ser adaptado:

1. **Identidade dos aplicativos.** Os diretórios e os identificadores Android das duas variantes estão fixos em `collect_benchmark_v2.py` e `session_0012.py`.
2. **Instrumentação dentro do aplicativo.** As medidas de memória e de navegação dependem de marcadores emitidos pelos próprios aplicativos: prontidão do catálogo com imagens decodificadas e o primeiro callback pós-frame da tela de detalhe. Outro aplicativo precisa implementar marcadores equivalentes. Os arquivos `tcc_benchmark_session.dart` e `tcc_navigation_benchmark.dart`, em `tcc_single_package_app/lib/utils/` e em `tcc_multi_package_app/packages/tcc_core/lib/src/benchmark/`, servem de exemplo.
3. **Congelamento.** Antes de medir, os coletores conferem os hashes do código, dos APKs, do snapshot de dados e as propriedades do aparelho contra os manifestos congelados, e recusam a execução se algo diferir. Um novo estudo precisa gerar o próprio congelamento, com seu piloto, suas configurações e seu aparelho. Os scripts `freeze_protocol_0011.py` e `freeze_assisted_0012.py` mostram como isso foi feito aqui.
4. **Dados controlados.** O servidor local entrega o snapshot do DummyJSON usado neste estudo. Outro aplicativo precisa capturar e servir os próprios dados; `capture_benchmark_inputs.py` e `serve_benchmark_inputs.py` mostram o procedimento.

## Integridade e manifestos SHA-256

- [SHA256SUMS](SHA256SUMS) lista o hash de todos os arquivos do repositório. Confira com `sha256sum -c SHA256SUMS`.
- [MANIFEST.json](MANIFEST.json) lista os 1.390 arquivos usados pela reprodução numérica; o script os valida antes de calcular.
- Os manifestos de congelamento do protocolo e dos aplicativos estão em `artifacts/data/refactor/0011/`, `0012/assisted-preparation/` e `0023/`.

O arquivo `.gitattributes` desativa a conversão de fim de linha, para que os bytes do checkout sejam os mesmos em qualquer sistema.

## Anonimização e diferença para os arquivos originais

Antes da publicação, duas informações foram substituídas nos arquivos de texto, sempre por valores de mesmo comprimento:

- o número de série do aparelho, trocado por `XXXXXXXXXXX`;
- o nome do usuário do Windows nos caminhos absolutos, trocado por `usuario`.

Também foram removidos, nos documentos Markdown, os links que apontavam para arquivos de trabalho fora deste repositório; o texto do link foi mantido.

Essas trocas mudam o SHA-256 dos arquivos afetados. Como vários manifestos e tabelas registram hashes de outros arquivos, as referências foram atualizadas em cadeia para que o conjunto publicado continue coerente. [HASHES_ORIGINAIS.csv](HASHES_ORIGINAIS.csv) traz, para cada um dos 530 arquivos alterados, o hash original e o hash publicado. Nenhum valor medido foi modificado: a reprodução numérica passa nesta cópia com as mesmas 2.629 comparações.

Os APKs não estão no repositório. Os 52 artefatos produzidos estão representados por caminho, tamanho e SHA-256 em `artifacts/data/refactor/0017/apk-01/apk_artifacts.csv`. [OMITTED_ORIGINAL_SOURCES.json](OMITTED_ORIGINAL_SOURCES.json) lista as fontes da auditoria original que ficaram fora do pacote, como capturas de tela e diagnósticos de ambiente.

## Uso de inteligência artificial

O desenvolvimento dos aplicativos, a automação da coleta e a análise dos dados foram executados com apoio dos modelos **GPT 5.6 Sol** (esforço XHigh) e **GPT 6 Astra** (esforço Ultra), atuando como agentes de programação sob direção do autor. Os resultados foram auditados por:

- protocolo, calendário de tentativas e plano analítico congelados antes da amostra final, com manifestos SHA-256;
- operação assistida da coleta: o autor acompanhou as sessões e fez pessoalmente as interações com o aparelho;
- auditorias automatizadas de aquisição e de condições para cada métrica, publicadas em `docs/benchmarks/` e `artifacts/scripts/`;
- reprodução numérica independente, que recalcula os resultados a partir dos logs brutos sem reutilizar o código da análise original;
- testes automatizados dos scripts e dos aplicativos.

Depois da defesa, a preparação deste repositório público (seleção dos arquivos, anonimização, manifestos e este README) e a revisão do texto solicitada pela banca tiveram apoio do modelo **Claude Fable 5.2** (esforço Médio), também sob direção e conferência do autor. Esse modelo não participou da coleta nem da análise dos dados.

## Licença

O código-fonte e os scripts estão sob a [licença MIT](LICENSE). Os dados, as tabelas, os documentos e os diagramas estão sob [Creative Commons Atribuição 4.0 Internacional (CC BY 4.0)](LICENSE-DATA.md). O snapshot em `artifacts/data/benchmark_inputs/` contém respostas e imagens obtidas do serviço público [DummyJSON](https://dummyjson.com/) e permanece sujeito aos termos da origem.

## Como citar

Os metadados de citação estão em [CITATION.cff](CITATION.cff).
