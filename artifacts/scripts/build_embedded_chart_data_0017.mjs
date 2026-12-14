/** Build the lightweight, numeric embedded chart workbook from verified XLSX caches. */
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { execFileSync } from 'node:child_process';

const ROOT = process.cwd();
const dependencyRoot = process.env.TCC_WORKBOOK_DEPENDENCIES || 'C:/Users/usuario/AppData/Local/Temp/tcc-plan-0017-workbook';
const python = process.env.TCC_WORKBOOK_PYTHON || 'C:/Users/usuario/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe';
const requireBundled = createRequire(path.join(dependencyRoot, 'load.mjs'));
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(requireBundled.resolve('@oai/artifact-tool')).href);
const source = path.join(ROOT, 'artifacts/charts/refactor-0017/outputs/plan-0017/Analise_benchmarks_0017.xlsx');
const folder = path.join(ROOT, 'artifacts/data/refactor/0017/word-03');
const output = path.join(folder, 'ChartData_0017.xlsx');
const mapPath = path.join(ROOT, 'artifacts/data/refactor/0017/workbook-01/chart_map.json');
const hash = data => crypto.createHash('sha256').update(data).digest('hex');
const sourceHash = hash(await fs.readFile(source));
const charts = JSON.parse(await fs.readFile(mapPath, 'utf8'));
await fs.mkdir(folder, { recursive: true });
try { await fs.access(output); throw new Error('Preserve the existing embedded workbook; choose a new version deliberately.'); }
catch (e) { if (e.code !== 'ENOENT') throw e; }

const extractPython = String.raw`
import sys,json,zipfile,posixpath,xml.etree.ElementTree as E
n={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
rid='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
with zipfile.ZipFile(sys.argv[1]) as z:
    shared=[]
    if 'xl/sharedStrings.xml' in z.namelist():
        shared=[''.join(t.text or '' for t in item.findall('.//s:t',n)) for item in E.fromstring(z.read('xl/sharedStrings.xml')).findall('s:si',n)]
    rels={v.attrib['Id']:v.attrib['Target'] for v in E.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
    paths={}
    for item in E.fromstring(z.read('xl/workbook.xml')).findall('.//s:sheet',n):
        target=rels[item.attrib[rid]]
        paths[item.attrib['name']]=target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/'+target)
    result={}
    for name in ['Figuras','APK']:
        values={}
        for cell in E.fromstring(z.read(paths[name])).findall('.//s:c',n):
            v=cell.find('s:v',n);kind=cell.attrib.get('t')
            if kind=='inlineStr': value=''.join(x.text or '' for x in cell.findall('.//s:t',n))
            elif v is None: value=None
            elif kind=='s': value=shared[int(v.text)]
            elif kind in ['str','e']: value=v.text
            elif kind=='b': value=v.text=='1'
            else: value=float(v.text)
            values[cell.attrib['r']]=value
        result[name]=values
    result['_package']={'sheet_names':list(paths),'formula_count':sum(z.read(p).count(b'<f') for p in paths.values()),'chart_parts':[f for f in z.namelist() if '/charts/chart' in f and f.endswith('.xml')],'external_links':[f for f in z.namelist() if 'externalLinks/' in f]}
print(json.dumps(result,ensure_ascii=True))
`;
const extract = file => JSON.parse(execFileSync(python, ['-B', '-c', extractPython, file], { encoding: 'utf8', maxBuffer: 10 * 1024 * 1024 }));
const original = extract(source);
const workbook = Workbook.create();
const fig = workbook.worksheets.add('Figuras'), apk = workbook.worksheets.add('APK');
const column = n => { let s = ''; for (n++; n; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + (n - 1) % 26) + s; return s; };
const comparisons = [];
const copy = (sheet, name, firstRow, lastRow, firstCol, lastCol) => {
  const matrix = [];
  for (let row = firstRow; row <= lastRow; row++) {
    const cells = [];
    for (let col = firstCol; col <= lastCol; col++) {
      const address = `${column(col)}${row}`, value = original[name][address] ?? null;
      cells.push(value); comparisons.push({ sheet: name, cell: address, value });
    }
    matrix.push(cells);
  }
  sheet.getRange(`${column(firstCol)}${firstRow}:${column(lastCol)}${lastRow}`).values = matrix;
};
copy(fig, 'Figuras', 1, 203, 12, 20);
copy(apk, 'APK', 5, 7, 1, 3);
copy(apk, 'APK', 5, 9, 12, 14);
for (const sheet of [fig, apk]) {
  sheet.showGridLines = false;
  sheet.getRange('A1:U230').format.font = { name: 'Arial', size: 11, color: '#000000' };
  sheet.getRange('A1:U230').format.rowHeight = 19;
  sheet.getRange('A1:L230').format.columnWidth = 5;
  sheet.getRange('M1:U230').format.columnWidth = 20;
  sheet.freezePanes.freezeRows(5);
  sheet.getRange('B2').values = [['Dados incorporados dos gráficos do TCC']];
  sheet.getRange('B2').format.font = { name: 'Arial', size: 13, bold: true };
  sheet.getRange('B3').values = [['Cópia numérica dos resultados. A planilha principal conserva fórmulas e dados brutos.']];
  sheet.getRange('B210').values = [['Planilha principal: artifacts/charts/refactor-0017/outputs/plan-0017/Analise_benchmarks_0017.xlsx']];
  sheet.getRange('B211').values = [[`SHA-256 da planilha principal: ${sourceHash}`]];
  sheet.getRange('B212').values = [['MB decimal. Diferença = múltiplos pacotes − pacote único. IC pontuais de 95% por sessão.']];
}
fig.getRange('N6:U203').setNumberFormat('0.000000');
for (const top of [5, 55, 105, 155]) {
  for (const region of [`M${top}:O${top}`, `Q${top}:U${top}`]) {
    fig.getRange(region).format.font = { name: 'Arial', size: 11, bold: true };
    fig.getRange(region).format.fill = '#E7E7E7';
    fig.getRange(region).format.wrapText = true;
    fig.getRange(region).format.rowHeight = 34;
  }
}
apk.getRange('B5:D7').format.columnWidth = 23;
apk.getRange('C6:C7').setNumberFormat('#,##0');
apk.getRange('D6:D7').setNumberFormat('0.000000');
apk.getRange('N6:O9').setNumberFormat('0.000000');
for (const region of ['B5:D5', 'M5:O5']) {
  apk.getRange(region).format.font = { name: 'Arial', size: 11, bold: true };
  apk.getRange(region).format.fill = '#E7E7E7';
  apk.getRange(region).format.wrapText = true;
  apk.getRange(region).format.rowHeight = 34;
}
for (const [sheet, items] of [[fig, charts.filter(c => c.sheet === 'Figuras')], [apk, charts.filter(c => c.sheet === 'APK')]]) {
  let row = 214;
  for (const c of items) {
    sheet.getRange(`B${row}`).values = [[`${c.id}: ${c.unit}; ${c.pairs ?? 'n.a.'} pares; ${c.sessions ?? 'n.a.'} sessões; ${c.artifacts ?? 'n.a.'} artefatos.`]];
    sheet.getRange(`B${row + 1}`).values = [[c.caption]];
    sheet.getRange(`B${row + 2}`).values = [[c.note]];
    row += 4;
  }
}
workbook.recalculate();
const inspection = await workbook.inspect({ kind: 'table', range: 'Figuras!M5:U15', include: 'values,formulas', tableMaxRows: 11, tableMaxCols: 9, maxChars: 12000 });
await fs.writeFile(path.join(folder, 'chart_data_inspect.ndjson'), inspection.ndjson);
const errors = await workbook.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!', options: { useRegex: true, maxResults: 20 }, maxChars: 2000 });
await fs.writeFile(path.join(folder, 'chart_data_errors.ndjson'), errors.ndjson);
for (const [sheetName, range, file] of [['Figuras', 'M5:U15', 'chart_data_table.png'], ['APK', 'B5:D7', 'chart_data_apk_table.png']]) {
  const preview = await workbook.render({ sheetName, range, scale: 1.5, format: 'png' });
  await fs.writeFile(path.join(folder, file), new Uint8Array(await preview.arrayBuffer()));
}
const exported = await SpreadsheetFile.exportXlsx(workbook); await exported.save(output);
const saved = extract(output);
let numeric = 0, blank = 0, text = 0;
for (const row of comparisons) {
  const actual = saved[row.sheet][row.cell] ?? null;
  if (typeof row.value === 'number') {
    if (typeof actual !== 'number' || Math.abs(actual - row.value) > 1e-9) throw new Error(`Numeric mismatch ${row.sheet}!${row.cell}`);
    numeric++;
  } else {
    if (actual !== row.value) throw new Error(`Text or blank mismatch ${row.sheet}!${row.cell}: ${actual} / ${row.value}`);
    row.value === null ? blank++ : text++;
  }
}
if (saved._package.formula_count || saved._package.chart_parts.length || saved._package.external_links.length) throw new Error('Embedded workbook contains formulas, charts or external links');
if (hash(await fs.readFile(source)) !== sourceHash) throw new Error('Principal workbook changed while creating embedded data');
const receipt = {
  status: 'passed', created_at_utc: new Date().toISOString(), source_workbook: path.relative(ROOT, source).replaceAll('\\', '/'), source_sha256: sourceHash,
  output: path.relative(ROOT, output).replaceAll('\\', '/'), output_sha256: hash(await fs.readFile(output)),
  output_bytes: (await fs.stat(output)).size, source_bytes: (await fs.stat(source)).size,
  sheets: saved._package.sheet_names, copied_ranges: ['Figuras!M1:U203', 'APK!B5:D7', 'APK!M5:O9'],
  cells_verified: comparisons.length, numeric_cells: numeric, text_cells: text, real_blank_cells: blank, numeric_tolerance: 1e-9,
  formulas: 0, charts: 0, external_links: 0, principal_workbook_unchanged: true,
  representation: 'Numeric snapshot for native chart data editing. Complete raw data and live analysis formulas remain in the principal research workbook.',
  authoring_engine: '@oai/artifact-tool', extraction: 'Read-only OOXML cached values using bundled Python standard library',
};
await fs.writeFile(path.join(folder, 'chart_data_receipt.json'), JSON.stringify(receipt, null, 2));
try { await fs.rename(`${output}.inspect.ndjson`, path.join(folder, 'chart_data_export_inspect.ndjson')); } catch (e) { if (e.code !== 'ENOENT') throw e; }
console.log(JSON.stringify(receipt));
