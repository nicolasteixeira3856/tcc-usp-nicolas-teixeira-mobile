/** Create the editable research workbook for plan 0017 with bundled Artifact Tool. */
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const ROOT = process.cwd();
const dependencyRoot = process.env.TCC_WORKBOOK_DEPENDENCIES || 'C:/Users/usuario/AppData/Local/Temp/tcc-plan-0017-workbook';
const requireBundled = createRequire(path.join(dependencyRoot, 'load.mjs'));
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(requireBundled.resolve('@oai/artifact-tool')).href);
const DATA = path.join(ROOT, 'artifacts/data/refactor/0017');
const QA = path.join(DATA, 'workbook-01');
const OUT = path.join(ROOT, 'artifacts/charts/refactor-0017/outputs/plan-0017');
const FILE = path.join(OUT, 'Analise_benchmarks_0017.xlsx');
// Reproduce in a separate checkout: never overwrite the reviewed native book.
try {
  await fs.access(FILE);
  throw new Error('The output workbook already exists. Use a separate reproduction checkout.');
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
}
const readJSON = async relative => JSON.parse(await fs.readFile(path.join(ROOT, relative), 'utf8'));
const sha256 = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
const column = n => { let s = ''; for (n++; n; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + (n - 1) % 26) + s; return s; };
const ranges = [], checks = [], chartMap = [];
const metricInfo = {
  build: { label: 'Build release', unit: 's', precision: '0.000', count: 8, pairs: 16, t: 2.3646242515927844, boundary: 'Duração do comando de build release, com limpeza e caches definidos.' },
  cold_start: { label: 'Cold start do processo', unit: 'ms', precision: '0.000', count: 12, pairs: 48, t: 2.200985160091639, boundary: 'TotalTime do Android com processo ausente e caches preservados. Não mede catálogo pronto.' },
  memory: { label: 'Memória no catálogo', unit: 'MB', precision: '0.000', count: 8, pairs: 32, t: 2.3646242515927844, boundary: 'TOTAL PSS após prontidão do catálogo e espera fixa de 10 s. Não representa um platô comprovado.' },
  navigation: { label: 'Navegação instrumentada', unit: 'ms', precision: '0.000', count: 12, pairs: 48, t: 2.200985160091639, boundary: 'Antes de pushNamed até o primeiro callback pós-frame do detalhe em carregamento. HTTP do detalhe é posterior.' },
};

// The analysis pipeline writes the normalized, traceable source records used below.
const inputPaths = ['observations.json', 'pairs.json', 'sessions.json', 'summary_table.json', 'summary.json'].map(f => `artifacts/data/refactor/0017/analysis-01/${f}`);
const [sourceObservations, sourcePairs, sourceSessions, summaryTable, fullSummary] = await Promise.all(inputPaths.map(readJSON));
const metricKey = m => m.replaceAll('-', '_');
const factor = { ns: 1e-9, ms: 1, KiB: 1024 / 1000000, us: 1 / 1000 };
const input = {
  observations: sourceObservations.map(o => ({ ...o, metric: metricKey(o.metric), period: `${o.source_period} / ${o.protocol_version}`, original_value: o.raw_value, original_unit: o.raw_unit, conversion_factor: factor[o.raw_unit] })),
  pairs: sourcePairs.map((p, i) => ({ ...p, metric: metricKey(p.metric), period: `${p.source_period} / ${p.protocol_version}`, sequence: i + 1 })),
  sessions: Object.keys(metricInfo).flatMap(metric => sourceSessions.filter(s => metricKey(s.metric) === metric).map(s => ({ ...s, metric, period: `${s.source_period} / ${s.protocol_version}` }))),
  summary: Object.fromEntries(summaryTable.map(s => [metricKey(s.metric), { mean_difference: s.difference, ci95_low: s.ci95_lower, ci95_high: s.ci95_upper }])),
  precision_targets: { build: 1, cold_start: 10, memory: 1, navigation: 2 },
};
if (input.observations.some(o => !Number.isFinite(o.conversion_factor))) throw new Error('Unknown native unit');
const apk = await readJSON('artifacts/data/refactor/0017/apk-01/apk_analysis.json');
const apkArtifacts = await readJSON('artifacts/data/refactor/0017/workbook-01/apk_artifacts_input.json');
const workbook = Workbook.create();
const sheets = Object.fromEntries(['Resumo', 'Figuras', 'Sessões', 'Pares', 'Observações', 'APK', 'Artefatos APK'].map(name => [name, workbook.worksheets.add(name)]));
for (const sheet of Object.values(sheets)) {
  sheet.showGridLines = false;
}
const style = (sheet, range, widths = {}) => {
  const r = sheet.getRange(range);
  r.format.font = { name: 'Arial', size: 11, color: '#000000' };
  r.format.rowHeight = 19;
  r.format.verticalAlignment = 'center';
  for (const [col, width] of Object.entries(widths)) sheet.getRange(`${col}1:${col}${range.match(/\d+$/)[0]}`).format.columnWidth = width;
};
const header = (sheet, range) => {
  const r = sheet.getRange(range);
  r.format.font = { name: 'Arial', size: 11, bold: true, color: '#000000' };
  r.format.fill = '#E7E7E7';
  r.format.borders = { bottom: { style: 'thin', color: '#000000' } };
  r.format.horizontalAlignment = 'center';
  r.format.wrapText = true;
  r.format.rowHeight = 34;
};
const title = (sheet, text) => { sheet.getRange('B2').values = [[text]]; sheet.getRange('B2').format.font = { name: 'Arial', size: 15, bold: true, color: '#000000' }; };
const table = (sheet, row, values) => {
  const end = row + values.length - 1;
  sheet.getRange(`A${row}:${column(values[0].length - 1)}${end}`).values = values;
  header(sheet, `A${row}:${column(values[0].length - 1)}${row}`);
  sheet.freezePanes.freezeRows(row);
  ranges.push({ sheet: sheet.name, range: `A${row}:${column(values[0].length - 1)}${Math.min(end, row + 12)}` });
};
const quote = s => `'${s.replaceAll("'", "''")}'`;

// The native source measurement and its unit remain separate from the Excel conversion.
const observations = input.observations;
if (observations.length !== 432) throw new Error(`Expected 432 observations; found ${observations.length}`);
const observationRows = new Map();
const obsValues = [['Indicador', 'Sessão', 'Período', 'Execução', 'Par', 'Variante', 'Ordem no par', 'Aquecimento', 'Elegível', 'Valor original', 'Unidade original', 'Fator para unidade final', 'Valor convertido', 'Unidade final', 'Início UTC', 'Arquivo do lote', 'SHA-256 do lote', 'SHA-256 da configuração', 'Arquivo da observação', 'SHA-256 da observação', 'Arquivo bruto', 'SHA-256 bruto', 'Bytes originais PSS', 'Temperatura antes (°C)', 'Temperatura depois (°C)', 'SHA-256 do APK', 'SHA-256 do snapshot', 'Motivo de exclusão']];
observations.forEach((o, index) => {
  const row = index + 2;
  if (observationRows.has(o.run_id)) throw new Error(`Duplicate run ID ${o.run_id}`);
  observationRows.set(o.run_id, row);
  obsValues.push([o.metric, o.session, o.period, o.run_id, o.pair_id, o.variant, o.order_in_pair, Number(o.warmup), Number(o.included_in_final), o.original_value, o.original_unit, o.conversion_factor, null, o.unit, o.started_at_utc, o.batch_path, o.batch_sha256, o.configuration_sha256, o.observation_path, o.observation_sha256, o.raw_path, o.raw_sha256, o.raw_bytes, o.battery_temperature_before_c, o.battery_temperature_after_c, o.apk_sha256, o.snapshot_sha256, o.exclusion_reason]);
});
const obs = sheets['Observações'];
style(obs, 'A1:AB433', { A: 16, B: 26, C: 25, D: 38, E: 18, F: 20, G: 13, H: 14, I: 12, J: 20, K: 20, L: 21, M: 20, N: 16, O: 30, P: 110, Q: 70, R: 70, S: 110, T: 70, U: 110, V: 70, W: 23, X: 25, Y: 25, Z: 70, AA: 70, AB: 26 });
table(obs, 1, obsValues);
obs.getRange('M2').formulas = [['=IF(ISNUMBER(J2),J2*L2,NA())']]; obs.getRange('M2:M433').fillDown();
obs.getRange('J2:J433').setNumberFormat('#,##0');
obs.getRange('L2:L433').setNumberFormat('0.000000000');
obs.getRange('M2:M433').setNumberFormat('0.000000');
obs.getRange('O2:O433').setNumberFormat('yyyy-mm-dd hh:mm:ss.000');
obs.getRange('W2:W433').setNumberFormat('#,##0');
obs.getRange('X2:Y433').setNumberFormat('0.0');
obs.freezePanes.freezeColumns(2);
obs.getRange('G2:I433').setNumberFormat('0');

// Pairs preserve warm-ups, but the eligibility flag governs the session calculations.
const pairs = input.pairs;
if (pairs.length !== 216 || pairs.filter(p => p.included_in_final).length !== 144) throw new Error('Wrong pair population');
const pairRows = new Map();
const pairValues = [['Indicador', 'Sessão', 'Par', 'Ordem cronológica', 'Período', 'Aquecimento', 'Elegível', 'Primeira variante', 'Execução pacote único', 'Execução múltiplos pacotes', 'Pacote único', 'Múltiplos pacotes', 'Diferença', 'Razão descritiva', 'Unidade']];
const pairFormulas = [];
pairs.forEach((p, i) => {
  const r = i + 2, sr = observationRows.get(p.single_run_id), mr = observationRows.get(p.multi_run_id);
  if (!sr || !mr) throw new Error(`Pair lacks source observations: ${p.pair_id}`);
  pairRows.set(`${p.session}|${p.pair_id}`, r);
  pairValues.push([p.metric, p.session, p.pair_id, p.sequence, p.period, Number(p.warmup), Number(p.included_in_final), p.first_variant, p.single_run_id, p.multi_run_id, null, null, null, null, p.unit]);
  pairFormulas.push([`='Observações'!M${sr}`, `='Observações'!M${mr}`, `=L${r}-K${r}`, `=L${r}/K${r}`]);
});
const pairSheet = sheets.Pares;
style(pairSheet, 'A1:O217', { A: 16, B: 26, C: 28, D: 18, E: 20, F: 14, G: 12, H: 24, I: 66, J: 66, K: 20, L: 22, M: 18, N: 19, O: 14 });
table(pairSheet, 1, pairValues);
pairSheet.getRange('K2:N217').formulas = pairFormulas;
pairSheet.getRange('K2:M217').setNumberFormat('0.000000'); pairSheet.getRange('N2:N217').setNumberFormat('0.000000');
pairSheet.freezePanes.freezeColumns(3);

// Only complete sessions enter this pre-registered equal-session-weight estimator.
const sessionSheet = sheets['Sessões'], sessionRows = new Map();
const sessions = input.sessions;
const sessionValues = [['Indicador', 'Sessão', 'Período', 'Pares retidos', 'Média pacote único', 'Média múltiplos pacotes', 'Média das diferenças', 'Unidade', 'Início UTC']];
sessions.forEach((s, i) => { sessionRows.set(s.session, i + 2); sessionValues.push([s.metric, s.session, s.period, null, null, null, null, s.unit, s.started_at_utc]); });
style(sessionSheet, 'A1:Q56', { A: 28, B: 27, C: 22, D: 17, E: 22, F: 25, G: 25, H: 16, I: 31, J: 18, K: 22, L: 18, M: 18, N: 20, O: 19, P: 19, Q: 19 });
table(sessionSheet, 1, sessionValues);
const sessionFormulas = sessions.map((s, i) => {
  const r = i + 2;
  return [`=COUNTIFS('Pares'!$B$2:$B$217,B${r},'Pares'!$G$2:$G$217,1)`, `=AVERAGEIFS('Pares'!$K$2:$K$217,'Pares'!$B$2:$B$217,B${r},'Pares'!$G$2:$G$217,1)`, `=AVERAGEIFS('Pares'!$L$2:$L$217,'Pares'!$B$2:$B$217,B${r},'Pares'!$G$2:$G$217,1)`, `=AVERAGEIFS('Pares'!$M$2:$M$217,'Pares'!$B$2:$B$217,B${r},'Pares'!$G$2:$G$217,1)`];
});
sessionSheet.getRange('D2:G41').formulas = sessionFormulas;
sessionSheet.getRange('E2:G41').setNumberFormat('0.000000');
sessionSheet.getRange('I2:I41').setNumberFormat('yyyy-mm-dd hh:mm:ss.000');
sessionSheet.getRange('A45').values = [['Estimador principal por sessão']];
sessionSheet.getRange('A45').format.font = { name: 'Arial', size: 13, bold: true };
sessionSheet.getRange('A47:Q47').values = [['Indicador', 'Sessões', 'Pares retidos', 'Média pacote único', 'Média múltiplos', 'Diferença média', 'DP entre sessões', 'Erro padrão', 'Graus de liberdade', 't 0,975', 'Meia largura IC', 'IC inferior 95%', 'IC superior 95%', 'Razão das médias', 'Variação relativa', 'Unidade', 'Precisão alvo']];
header(sessionSheet, 'A47:Q47');
const metricRows = {};
let metricIndex = 0;
for (const [metric, info] of Object.entries(metricInfo)) {
  const r = 48 + metricIndex++;
  metricRows[metric] = r;
  const owned = sessions.filter(s => s.metric === metric).map(s => sessionRows.get(s.session));
  if (owned.length !== info.count || Math.max(...owned) - Math.min(...owned) + 1 !== owned.length) throw new Error(`Noncontiguous or wrong sessions ${metric}`);
  const lo = Math.min(...owned), hi = Math.max(...owned);
  sessionSheet.getRange(`A${r}:Q${r}`).values = [[info.label, null, null, null, null, null, null, null, null, info.t, null, null, null, null, null, info.unit, input.precision_targets[metric]]];
  sessionSheet.getRange(`B${r}:I${r}`).formulas = [[`=COUNT(G${lo}:G${hi})`, `=SUM(D${lo}:D${hi})`, `=AVERAGE(E${lo}:E${hi})`, `=AVERAGE(F${lo}:F${hi})`, `=AVERAGE(G${lo}:G${hi})`, `=STDEV(G${lo}:G${hi})`, `=G${r}/SQRT(B${r})`, `=B${r}-1`]];
  sessionSheet.getRange(`K${r}:O${r}`).formulas = [[`=J${r}*H${r}`, `=F${r}-K${r}`, `=F${r}+K${r}`, `=E${r}/D${r}`, `=N${r}-1`]];
}
sessionSheet.getRange('D48:N51').setNumberFormat('0.000000'); sessionSheet.getRange('O48:O51').setNumberFormat('0.000%');
sessionSheet.getRange('I48:I51').setNumberFormat('0');
sessionSheet.getRange('J48:J51').setNumberFormat('0.000000000');
sessionSheet.getRange('A54').values = [['Quantis t de Student obtidos no ambiente congelado (SciPy), para 7 e 11 graus de liberdade.']];
sessionSheet.getRange('A55').values = [['IC pontuais de 95%. Requerem médias de sessão aproximadamente normais e independentes. Não há margem de equivalência.']];
sessionSheet.getRange('A56').values = [['As metas de meia largura são critérios de planejamento da precisão, sem interpretação de relevância prática.']];

// APK inputs and conversions retain the deterministic comparison separately.
const apkSheet = sheets.APK;
style(apkSheet, 'A1:S89', { A: 3, B: 29, C: 23, D: 23, E: 24, F: 24, G: 23, H: 23, I: 20, J: 16, K: 16, L: 3, M: 22, N: 23, O: 23, P: 23, Q: 23, R: 70, S: 100 });
title(apkSheet, 'Tamanho e composição do APK universal');
apkSheet.getRange('B5:F5').values = [['Variante', 'Tamanho (bytes)', 'Tamanho (MB)', 'Diferença (MB)', 'Variação relativa']]; header(apkSheet, 'B5:F5');
const ap = apk.principal_runtime_pair;
apkSheet.getRange('B6:F7').values = [['Pacote único', ap.single_package.bytes, null, null, null], ['Múltiplos pacotes', ap.multi_package.bytes, null, null, null]];
apkSheet.getRange('D6:D7').formulas = [['=C6/1000000'], ['=C7/1000000']];
apkSheet.getRange('E7:F7').formulas = [['=D7-D6', '=D7/D6-1']];
apkSheet.getRange('C6:C7').setNumberFormat('#,##0'); apkSheet.getRange('D6:E7').setNumberFormat('0.000000'); apkSheet.getRange('F7').setNumberFormat('0.000%');
apkSheet.getRange('B10').values = [['Comparação direta do par universal congelado usado nos benchmarks. Não há IC para cópias de tamanho constante.']];
apkSheet.getRange('B11').values = [['MB = bytes / 1.000.000. Composição compactada inclui contêiner e bloco de assinatura.']];
const composition = apk.runtime_composition;
apkSheet.getRange('B57:H57').values = [['Categoria', 'Único compactado (bytes)', 'Múltiplos compactado (bytes)', 'Diferença (bytes)', 'Único compactado (MB)', 'Múltiplos compactado (MB)', 'Diferença (MB)']]; header(apkSheet, 'B57:H57');
composition.forEach((c, i) => {
  const r = i + 58;
  apkSheet.getRange(`B${r}:H${r}`).values = [[c.category_pt, c.single_compressed_bytes, c.multi_compressed_bytes, null, null, null, null]];
  apkSheet.getRange(`E${r}:H${r}`).formulas = [[`=D${r}-C${r}`, `=C${r}/1000000`, `=D${r}/1000000`, `=G${r}-F${r}`]];
});
const compEnd = 57 + composition.length;
apkSheet.getRange(`C58:E${compEnd}`).setNumberFormat('#,##0'); apkSheet.getRange(`F58:H${compEnd}`).setNumberFormat('0.000000');
apkSheet.getRange(`B58:B${compEnd}`).format.wrapText = true;
apkSheet.getRange(`B58:H${compEnd}`).format.rowHeight = 31;
apkSheet.getRange('M57:Q57').values = [['Categoria', 'Único descompactado (bytes)', 'Múltiplos descompactado (bytes)', 'Único descompactado (MB)', 'Múltiplos descompactado (MB)']]; header(apkSheet, 'M57:Q57');
composition.forEach((c, i) => {
  const r = i + 58;
  apkSheet.getRange(`M${r}:Q${r}`).values = [[c.category_pt, c.single_uncompressed_bytes, c.multi_uncompressed_bytes, null, null]];
  if (c.single_uncompressed_bytes !== null) apkSheet.getRange(`P${r}:Q${r}`).formulas = [[`=N${r}/1000000`, `=O${r}/1000000`]];
});
apkSheet.getRange(`N58:O${compEnd}`).setNumberFormat('#,##0'); apkSheet.getRange(`P58:Q${compEnd}`).setNumberFormat('0.000000');
const sourceRow = compEnd + 4;
apkSheet.getRange(`B${sourceRow}`).values = [['Fontes do par principal']];
apkSheet.getRange(`Q${sourceRow}:S${sourceRow}`).values = [['Variante do APK principal', 'SHA-256', 'Arquivo']]; header(apkSheet, `Q${sourceRow}:S${sourceRow}`);
apkSheet.getRange(`Q${sourceRow + 1}:S${sourceRow + 2}`).values = [['Pacote único', ap.single_package.sha256, ap.single_package.path], ['Múltiplos pacotes', ap.multi_package.sha256, ap.multi_package.path]];
apkSheet.getRange(`B${sourceRow + 4}`).values = [['Fonte: artifacts/data/refactor/0017/apk-01/apk_analysis.json. Os 52 artefatos e diagnósticos por ABI permanecem no dossiê.']];
const apkSources = sheets['Artefatos APK'];
style(apkSources, 'A1:O57', { A: 49, B: 22, C: 24, D: 25, E: 14, F: 22, G: 21, H: 19, I: 72, J: 110, K: 110, L: 72, M: 45, N: 17, O: 25 });
const apkRows = [['Artefato', 'Variante', 'Origem', 'Sessão', 'Aquecimento', 'Elegível para build', 'Tamanho (bytes)', 'Tamanho (MB)', 'SHA-256 do APK', 'Arquivo do APK', 'Inventário ZIP', 'SHA-256 do inventário', 'ABIs', 'Entradas ZIP', 'Bytes não reconciliados']];
apkArtifacts.artifacts.forEach(a => apkRows.push([a.artifact_id, a.variant, a.origin, a.session_id, a.warmup === null ? null : Number(a.warmup), a.included_in_final_build === null ? null : Number(a.included_in_final_build), a.apk_bytes, null, a.apk_sha256, a.apk_path, a.inventory_path, a.inventory_sha256, a.abis, a.entry_count, a.unaccounted_bytes]));
table(apkSources, 1, apkRows);
apkSources.getRange('H2').formulas = [['=G2/1000000']]; apkSources.getRange('H2:H53').fillDown();
apkSources.getRange('G2:G53').setNumberFormat('#,##0'); apkSources.getRange('H2:H53').setNumberFormat('0.000000');
apkSources.getRange('A56').values = [[`Fonte: ${apkArtifacts.source_csv}`]];
apkSources.getRange('A57').values = [[`SHA-256 da fonte: ${apkArtifacts.source_sha256}`]];
apkSources.freezePanes.freezeColumns(2);

// Main summary links completed calculations without duplicating the estimator.
const summary = sheets.Resumo;
style(summary, 'A1:L46', { A: 3, B: 29, C: 11, D: 12, E: 12, F: 19, G: 20, H: 18, I: 18, J: 18, K: 20, L: 3 });
title(summary, 'Modularização em Flutter: análise dos benchmarks');
summary.getRange('B4').values = [['Diferença = múltiplos pacotes − pacote único. Valores positivos indicam maior custo.']];
summary.getRange('B6:K6').values = [['Indicador', 'Unidade', 'Sessões', 'Pares', 'Pacote único', 'Múltiplos pacotes', 'Diferença', 'IC inferior 95%', 'IC superior 95%', 'Variação relativa']]; header(summary, 'B6:K6');
for (const [i, metric] of Object.keys(metricInfo).entries()) {
  const r = 7 + i, s = metricRows[metric];
  summary.getRange(`B${r}:K${r}`).formulas = [[`='Sessões'!A${s}`, `='Sessões'!P${s}`, `='Sessões'!B${s}`, `='Sessões'!C${s}`, `='Sessões'!D${s}`, `='Sessões'!E${s}`, `='Sessões'!F${s}`, `='Sessões'!L${s}`, `='Sessões'!M${s}`, `='Sessões'!O${s}`]];
}
summary.getRange('B11:K11').values = [['APK universal', 'MB', 'n.a.', 'n.a.', null, null, null, 'n.a.', 'n.a.', null]];
summary.getRange('F11:H11').formulas = [["='APK'!D6", "='APK'!D7", "='APK'!E7"]]; summary.getRange('K11').formulas = [["='APK'!F7"]];
summary.getRange('F7:J11').setNumberFormat('0.000'); summary.getRange('K7:K11').setNumberFormat('0.000%');
summary.getRange('F11:H11').setNumberFormat('0.000000');
summary.getRange('I11:J11').format.horizontalAlignment = 'right';
const notes = [
  '288 observações retidas em 144 pares. A unidade do IC é a sessão operacional, com peso igual entre sessões.',
  'Os IC são pontuais, sem cobertura simultânea de 95% garantida para as quatro métricas.',
  'Um intervalo contendo zero não demonstra equivalência nem ausência de penalidade material.',
  'Navegação: três sessões sob 2.0.1 (21,4–22,0 °C) e nove sob 2.0.2 (18,7–20,9 °C).',
  'A emenda retirou somente o piso térmico da continuação. Os dois períodos não são uma coleta ininterrupta.',
  'O tamanho do APK é uma comparação direta de artefatos. Hashes diferentes não implicam tamanhos diferentes.',
];
notes.forEach((note, i) => summary.getRange(`B${15 + i}`).values = [[note]]);
summary.getRange('B22').values = [['Fronteiras das métricas']]; summary.getRange('B22').format.font = { name: 'Arial', size: 13, bold: true };
Object.values(metricInfo).forEach((info, i) => summary.getRange(`B${24 + i}`).values = [[`${info.label}: ${info.boundary}`]]);
summary.getRange('B31').values = [['Descrição das observações retidas por variante']]; summary.getRange('B31').format.font = { name: 'Arial', size: 13, bold: true };
summary.getRange('B33:K33').values = [['Indicador', 'Unidade', 'Variante', 'n', 'Média', 'Mediana', 'DP amostral', 'Mínimo', 'Máximo', 'Amplitude']]; header(summary, 'B33:K33');
for (const [mi, metric] of Object.keys(metricInfo).entries()) {
  for (const [vi, variant] of ['single_package', 'multi_package'].entries()) {
    const r = 34 + mi * 2 + vi, col = vi ? 'L' : 'K';
    const retainedRows = pairs.filter(p => p.metric === metric && p.included_in_final).map(p => pairRows.get(`${p.session}|${p.pair_id}`));
    const refs = retainedRows.map(n => `'Pares'!${col}${n}`).join(',');
    summary.getRange(`B${r}:K${r}`).values = [[metricInfo[metric].label, metricInfo[metric].unit, vi ? 'Múltiplos' : 'Único', null, null, null, null, null, null, null]];
    summary.getRange(`E${r}:K${r}`).formulas = [[`=COUNT(${refs})`, `=AVERAGE(${refs})`, `=MEDIAN(${refs})`, `=STDEV(${refs})`, `=MIN(${refs})`, `=MAX(${refs})`, `=J${r}-I${r}`]];
  }
}
summary.getRange('F34:K41').setNumberFormat('0.000');
summary.getRange('B43').values = [['A leitura válida de 74,971136 MB no pacote único foi mantida. Ela influencia a dispersão da memória.']];
summary.getRange('B45').values = [['A unidade desta descrição é a observação retida. Os IC principais usam médias de sessão, conforme o quadro superior.']];

const chartStyle = (chart, n, unit, legend = true) => {
  chart.title = '';
  chart.hasLegend = legend;
  chart.legend = { position: 'bottom', textStyle: { typeface: 'Arial', fontSize: 13.333333, fill: '#000000' } };
  chart.xAxis = { axisType: 'textAxis', textStyle: { typeface: 'Arial', fontSize: 13.333333, fill: '#000000' } };
  chart.yAxis = { numberFormatCode: unit === 's' ? '0.0' : '0.0', numberFormatSourceLinked: false, textStyle: { typeface: 'Arial', fontSize: 13.333333, fill: '#000000' } };
  chart.yAxis.title.text = unit;
  chart.series.items.forEach((s, i) => { s.fill = ['#111111', '#888888', '#555555'][i % 3]; s.line = { fill: ['#111111', '#888888', '#555555'][i % 3], width: 1.5, style: 'solid' }; });
};
const fig = sheets.Figuras;
style(fig, 'A1:U208', { A: 3, B: 12, C: 12, D: 12, E: 12, F: 12, G: 12, H: 12, I: 12, J: 12, K: 12, L: 3, M: 18, N: 22, O: 22, P: 22, Q: 22, R: 22, S: 22, T: 22, U: 22 });
title(fig, 'Pares observados e diferenças por sessão');
let block = 0;
for (const [metric, info] of Object.entries(metricInfo)) {
  const top = 5 + block * 50, retained = pairs.filter(p => p.metric === metric && p.included_in_final), owned = sessions.filter(s => s.metric === metric);
  fig.getRange(`B${top}`).values = [[`${info.label}: observações pareadas (${info.unit})`]];
  fig.getRange(`M${top}:O${top}`).values = [['Par retido', 'Pacote único', 'Múltiplos pacotes']]; header(fig, `M${top}:O${top}`);
  retained.forEach((p, i) => { const r = top + 1 + i, source = pairRows.get(`${p.session}|${p.pair_id}`); fig.getRange(`M${r}`).values = [[i + 1]]; fig.getRange(`N${r}:O${r}`).formulas = [[`='Pares'!K${source}`, `='Pares'!L${source}`]]; });
  const first = fig.charts.add('line', fig.getRange(`M${top}:O${top + retained.length}`)); chartStyle(first, retained.length, info.unit); first.setPosition(`B${top + 1}`, `K${top + 20}`);
  first.xAxis.title.text = 'Par retido em ordem temporal';
  const note = `${retained.length} pares retidos em ${owned.length} sessões. Aquecimentos preservados nas abas Pares e Observações.${metric === 'memory' ? ' A leitura válida de 74,971136 MB do pacote único foi mantida.' : ''}`;
  fig.getRange(`B${top + 21}`).values = [[note]];
  chartMap.push({ id: `${metric}_pairs`, sheet: 'Figuras', chart_index: fig.charts.items.length, metric, kind: 'pairs', caption: `${info.label}: observações pareadas em ordem temporal.`, unit: info.unit, pairs: retained.length, sessions: owned.length, data_range: `Figuras!M${top}:O${top + retained.length}`, note, source: 'Dados da pesquisa (2026).', position: `B${top + 1}:K${top + 20}` });
  const dtop = top + 25, sumRow = metricRows[metric];
  fig.getRange(`B${dtop}`).values = [[`${info.label}: diferenças por sessão e IC 95% (${info.unit})`]];
  fig.getRange(`Q${top}:U${top}`).values = [['Sessão', 'Diferença da sessão', 'Estimativa geral', 'Erro inferior', 'Erro superior']]; header(fig, `Q${top}:U${top}`);
  owned.forEach((s, i) => { const r = top + 1 + i; fig.getRange(`Q${r}`).values = [[`s${String(i + 1).padStart(2, '0')}`]]; fig.getRange(`R${r}`).formulas = [[`='Sessões'!G${sessionRows.get(s.session)}`]]; });
  const estimateRow = top + owned.length + 2;
  fig.getRange(`Q${estimateRow}`).values = [['Estimativa']];
  fig.getRange(`S${estimateRow}:U${estimateRow}`).formulas = [[`='Sessões'!F${sumRow}`, `='Sessões'!K${sumRow}`, `='Sessões'!K${sumRow}`]];
  const second = fig.charts.add('line', fig.getRange(`Q${top}:S${estimateRow}`)); chartStyle(second, owned.length + 2, info.unit); second.setPosition(`B${dtop + 1}`, `K${dtop + 20}`); second.xAxis.title.text = 'Sessão operacional';
  const dnote = 'Múltiplos − único. Cada ponto de sessão é a média de seus pares. O IC pontual de 95% pertence à estimativa geral.' + (metric === 'memory' ? ' A leitura de 74,971136 MB foi mantida e influencia a sessão 01.' : '');
  fig.getRange(`B${dtop + 21}`).values = [[dnote]];
  chartMap.push({ id: `${metric}_difference`, sheet: 'Figuras', chart_index: fig.charts.items.length, metric, kind: 'difference', caption: `${info.label}: médias das diferenças por sessão e estimativa com IC pontual de 95%.`, unit: info.unit, pairs: retained.length, sessions: owned.length, data_range: `Figuras!Q${top}:S${estimateRow}`, session_range: `Figuras!R${top + 1}:R${top + owned.length}`, estimate_cell: `Figuras!S${estimateRow}`, error_minus: `Figuras!T${estimateRow}`, error_plus: `Figuras!U${estimateRow}`, note: dnote, source: 'Dados da pesquisa (2026).', position: `B${dtop + 1}:K${dtop + 20}`, requires_native_custom_error_bars: true });
  block++;
}
const sizeChart = apkSheet.charts.add('bar', [apkSheet.getRange('B5:B7'), apkSheet.getRange('D5:D7')]); chartStyle(sizeChart, 2, 'MB', false); sizeChart.setPosition('B15', 'K33');
chartMap.push({ id: 'apk_size', sheet: 'APK', chart_index: 1, metric: 'apk', kind: 'size', caption: 'Tamanho dos APKs universais do par congelado utilizado nas medições Android.', unit: 'MB', artifacts: 2, data_range: 'APK!B5:B7,APK!D5:D7', source: 'Dados da pesquisa (2026).', note: 'MB decimal. Comparação direta de artefatos, sem intervalo inferencial.', position: 'B15:K33' });
apkSheet.getRange('M5:O5').values = [['Grupo de componentes', 'Pacote único', 'Múltiplos pacotes']]; header(apkSheet, 'M5:O5');
const apkGroups = [
  ['Motor Flutter', c => c.category === 'flutter_engine'],
  ['Código Dart AOT', c => c.category === 'dart_aot'],
  ['Assets', c => ['flutter_assets', 'other_assets'].includes(c.category)],
  ['Demais componentes', c => !['flutter_engine', 'dart_aot', 'flutter_assets', 'other_assets'].includes(c.category)],
];
apkGroups.forEach(([label, predicate], i) => {
  const rs = composition.map((c, ci) => predicate(c) ? ci + 58 : null).filter(r => r !== null), r = i + 6;
  apkSheet.getRange(`M${r}`).values = [[label]];
  apkSheet.getRange(`N${r}:O${r}`).formulas = [[`=SUM(${rs.map(n => `F${n}`).join(',')})`, `=SUM(${rs.map(n => `G${n}`).join(',')})`]];
});
apkSheet.getRange('N6:O9').setNumberFormat('0.000000');
const compositionChart = apkSheet.charts.add('bar', apkSheet.getRange('M5:O9')); chartStyle(compositionChart, 4, 'MB', true); compositionChart.setPosition('B36', 'K54');
chartMap.push({ id: 'apk_composition', sheet: 'APK', chart_index: 2, metric: 'apk', kind: 'composition', caption: 'Composição compactada dos APKs universais, incluindo contêiner e bloco de assinatura.', unit: 'MB', artifacts: 2, data_range: 'APK!M5:O9', detailed_composition_range: `APK!B57:H${compEnd}`, source: 'Dados da pesquisa (2026).', note: 'Quatro grupos somam as 16 categorias discriminadas na planilha. Demais componentes inclui DEX, recursos, metadados, contêiner e assinatura. Composição não estabelece causalidade exclusiva.', position: 'B36:K54' });

await fs.mkdir(QA, { recursive: true }); await fs.mkdir(OUT, { recursive: true });
// Native Excel will independently check recalculation, styling and error-bar behavior.
workbook.recalculate();
for (const item of [{ sheet: 'Resumo', range: 'B6:K11' }, { sheet: 'Sessões', range: 'A47:Q51' }, { sheet: 'Observações', range: 'G2:N8' }, { sheet: 'Pares', range: 'K2:O8' }, { sheet: 'APK', range: 'B5:F7' }]) {
  const result = await workbook.inspect({ kind: 'table', range: `${quote(item.sheet)}!${item.range}`, include: 'values,formulas', tableMaxRows: 12, tableMaxCols: 17, maxChars: 20000 });
  checks.push({ ...item, result: result.ndjson });
}
const errors = await workbook.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!', options: { useRegex: true, maxResults: 300 }, summary: 'Final formula error scan', maxChars: 12000 });
await fs.writeFile(path.join(QA, 'formula_inspection.json'), JSON.stringify(checks, null, 2));
await fs.writeFile(path.join(QA, 'formula_errors.ndjson'), errors.ndjson);
await fs.writeFile(path.join(QA, 'chart_map.json'), JSON.stringify(chartMap, null, 2));
const snapshot = { summary: summary.getRange('B6:K11').values, estimator: sessionSheet.getRange('A47:Q51').values, observation_count: observations.length, pair_count: pairs.length, retained_pairs: pairs.filter(p => p.included_in_final).length, session_count: sessions.length, chart_count: chartMap.length, formula_checks: [] };
for (const [metric, i] of Object.keys(metricInfo).map((m, i) => [m, i])) {
  const actual = summary.getRange(`H${i + 7}:J${i + 7}`).values[0], expected = input.summary[metric];
  const expectedValues = [expected.mean_difference, expected.ci95_low, expected.ci95_high];
  expectedValues.forEach((value, j) => { if (typeof actual[j] !== 'number' || Math.abs(actual[j] - value) > 1e-8) throw new Error(`${metric} formula mismatch ${actual[j]} versus ${value}`); });
  snapshot.formula_checks.push({ metric, expected: expectedValues, actual, tolerance: 1e-8 });
}
// Input mutation is performed and then restored, without introducing an audit sheet.
const firstEligible = observations.find(o => o.metric === 'navigation' && o.variant === 'multi_package' && o.included_in_final);
const mutationRow = observationRows.get(firstEligible.run_id), sourceCell = obs.getRange(`J${mutationRow}`), original = sourceCell.values[0][0], before = summary.getRange('H10').values[0][0];
sourceCell.values = [[original + 1000]]; workbook.recalculate();
const during = summary.getRange('H10').values[0][0], expectedChange = 1 / (12 * 4);
if (Math.abs(during - before - expectedChange) > 1e-8) throw new Error('Mutation did not propagate through sessions');
sourceCell.values = [[original]]; workbook.recalculate();
if (Math.abs(summary.getRange('H10').values[0][0] - before) > 1e-10) throw new Error('Mutation not restored');
snapshot.mutation_check = { run_id: firstEligible.run_id, original_value: original, native_increment: 1000, before, during, expected_change: expectedChange, restored: true };
sourceCell.values = [[null]]; workbook.recalculate();
const missingValue = obs.getRange(`M${mutationRow}`).values[0][0];
if (typeof missingValue === 'number') throw new Error('Missing raw value was silently converted to a number');
sourceCell.values = [[0]]; workbook.recalculate();
if (obs.getRange(`M${mutationRow}`).values[0][0] !== 0) throw new Error('A numeric zero was mistaken for missing data');
sourceCell.values = [[original]]; workbook.recalculate();
if (Math.abs(summary.getRange('H10').values[0][0] - before) > 1e-10) throw new Error('Missing/zero check not restored');
snapshot.missing_zero_check = { cell: `Observações!J${mutationRow}`, missing_output: missingValue, zero_output: 0, restored: true };
const renderRegions = [
  ['Resumo', 'A1:L29', 'summary'], ['Resumo', 'A31:L46', 'descriptives'], ['Figuras', 'A4:K26', 'pairs_build'], ['Figuras', 'A29:K51', 'difference_build'],
  ['Figuras', 'A54:K76', 'pairs_cold_start'], ['Figuras', 'A79:K101', 'difference_cold_start'],
  ['Figuras', 'A104:K126', 'pairs_memory'], ['Figuras', 'A129:K151', 'difference_memory'],
  ['Figuras', 'A154:K176', 'pairs_navigation'], ['Figuras', 'A179:K201', 'difference_navigation'],
  ['Sessões', 'A1:I13', 'sessions'], ['Sessões', 'A45:Q56', 'estimator'], ['Pares', 'A1:H12', 'pair_ids'], ['Pares', 'K1:O12', 'pair_values'],
  ['Observações', 'A1:C12', 'observation_ids'], ['Observações', 'G1:N12', 'observation_values'],
  ['APK', 'B5:F11', 'apk_values'], ['APK', 'B15:K33', 'apk_size'], ['APK', 'B36:K54', 'apk_composition'], ['APK', `B57:H${compEnd}`, 'apk_components'], ['Artefatos APK', 'A1:H12', 'apk_artifacts'],
];
for (const [sheetName, range, name] of renderRegions) {
  const blob = await workbook.render({ sheetName, range, scale: 1.5, format: 'png' });
  await fs.writeFile(path.join(QA, `${name}.png`), new Uint8Array(await blob.arrayBuffer()));
}
const file = await SpreadsheetFile.exportXlsx(workbook); await file.save(FILE);
snapshot.output = path.relative(ROOT, FILE).replaceAll('\\', '/'); snapshot.sha256 = sha256(await fs.readFile(FILE));
snapshot.created_at_utc = new Date().toISOString(); snapshot.authoring_engine = '@oai/artifact-tool'; snapshot.native_validation_pending = true;
snapshot.inputs = {};
for (const relative of [...inputPaths, 'artifacts/data/refactor/0017/apk-01/apk_analysis.json', 'artifacts/data/refactor/0017/workbook-01/apk_artifacts_input.json']) snapshot.inputs[relative] = sha256(await fs.readFile(path.join(ROOT, relative)));
await fs.writeFile(path.join(QA, 'authoring.json'), JSON.stringify(snapshot, null, 2));
console.log(JSON.stringify({ output: snapshot.output, sha256: snapshot.sha256, charts: chartMap.length, formula_checks: snapshot.formula_checks.length, preview_count: renderRegions.length, status: 'authored_native_validation_pending' }));
