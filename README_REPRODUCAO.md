# Reprodução numérica offline do TCC

**Modularização em Flutter: arquitetura e desempenho de aplicações móveis**

Este kit reproduz os números da campanha final a partir dos recibos e saídas
textuais preservados. Não executa novos benchmarks, não acessa o telefone, não
instala aplicativos e não abre Word ou Excel. Não transmite arquivos pela rede.

## Executar

1. Extraia todo o ZIP, preservando os diretórios relativos.
2. Use um ambiente já preparado com **Python 3.14.5, NumPy 2.5.2 e SciPy 1.18.1**.
   As versões estão em `requirements-numerical.txt`. Bibliotecas e instaladores
   não estão incluídos. Em máquina isolada, prepare previamente os pacotes/wheels
   compatíveis; a execução abaixo é offline e não instala dependências.
3. Na raiz extraída, execute:

```text
python -B artifacts/scripts/reproduce_numerical_0022.py --output reproduction-output
```

O destino deve ser novo. O programa recusa sobrescrever resultados, valida os
hashes de todos os arquivos do kit e para se encontrar divergência, entrada
ausente ou versão diferente. Não execute os scripts de coleta contidos na pasta
de proveniência. O ponto de entrada acima não importa módulos locais de coleta.

## O que é refeito

- Extração dos 432 valores dos logs/recibos: nanossegundos de build, `TotalTime`,
  PSS em KiB e marcos de navegação em microssegundos.
- Conversão de unidades, 216 pares incluindo aquecimentos, 144 pares retidos e
  40 médias de sessão; verificação da janela anterior ao HTTP em navegação.
- Médias, medianas, desvios padrão amostrais, quartis inclusivos, extremos e
  amplitudes interquartis, por variante e para diferenças pareadas.
- ICs pontuais de 95% por sessão, razões descritivas, diagnósticos por ordem,
  retirada de uma sessão por vez e blocos cronológicos adjacentes, conforme o
  protocolo. Não são introduzidos novos testes ou margens práticas.
- Números que alimentam os gráficos de pares e médias por sessão/IC e as tabelas
  de APK. `figures_numerical.csv` contém valores, sem prometer reproduzir o layout
  de gráficos, DOCX ou PDF. A planilha editável publicada é incluída para conferir
  diretamente os caches numéricos dos dez gráficos contra o recálculo. O kit não
  recalcula Excel nem repete a verificação de editabilidade e aparência.
- Tamanhos dos APKs a partir dos recibos originais e somas da composição auditada.
  **Os APKs não estão incluídos:** o kit não reabre binários, verifica assinaturas,
  reconstrói compilação nem reafirma sua identidade por nova leitura física.

Os resultados são confrontados com os derivados de 0017. O arquivo
`reproduction-report.json` registra os números de comparações, versões,
limitações e hashes dos resultados efetivamente produzidos.

## Conteúdo e proveniência

O núcleo de entradas contém **1343 arquivos / 12,091,430 bytes**:
logs primários, recibos de comando e observação, lotes, cinco configurações
executadas e dois estados de campanha. Os CSVs e resumos de 0017 são derivados
usados para seleção explícita e confronto, não substitutos silenciosos dos logs.
APKs são representados por recibos e inventário dos 52 artefatos, com caminhos,
tamanhos e hashes. O hash do snapshot identifica a massa experimental, mas suas
84 imagens e todos os diagnósticos de ambiente não são necessários a esse cálculo
e não estão neste kit. A validade de aquisição continua sustentada pelas auditorias
completas no repositório principal.

`MANIFEST.json` enumera caminho, tamanho, hash e papel de cada arquivo incluído,
exceto sua própria autorreferência. O recibo externo do pacote registra também
o hash do manifesto e do ZIP. `OMITTED_ORIGINAL_SOURCES.json` lista explicitamente
fontes exigidas pela auditoria original que não foram incluídas. Links dos
documentos históricos podem apontar para esses materiais externos ao kit.

Os scripts originais de 0017 e sua cadeia recursiva de **12 módulos
locais** permanecem para consulta em `artifacts/scripts/`; sua árvore está em
`IMPORTS.json`. Eles exigem o repositório completo, incluindo APKs e outras fontes,
e não são o ponto de entrada portátil. O reprodutor numérico novo é independente
e usa apenas biblioteca padrão, NumPy/SciPy e arquivos deste kit.

## Limites preservados

Os quatro ICs incluem zero, sem provar equivalência ou ausência de penalidade
material. O PSS de 74,971136 MB permanece na amostra, com forte influência e
aproximação normal incerta. A espera fixa não demonstrou platô. Navegação mantém
dois períodos e duas condições térmicas, sem efeito causal isolado atribuído à
temperatura. O cenário foi um host e um Android físico, sem generalização para
todos os aplicativos Flutter. Resultados desfavoráveis não foram removidos.

Este kit facilita revisão e reprodução analítica local. Contém identificadores
técnicos originais dos recibos; não foi publicado ou enviado automaticamente.
