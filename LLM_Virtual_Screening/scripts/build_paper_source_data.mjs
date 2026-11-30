/** Author the four FLEX workflow Source Data workbooks with the bundled Artifact Tool.
 * Usage: node build_paper_source_data.mjs REPOSITORY TASK_RUNTIME_DIRECTORY
 * TASK_RUNTIME_DIRECTORY contains a node_modules junction to the bundled
 * dependencies. The public panel CSVs and workbook_spec.json are sufficient;
 * the external figure workspace is not required for workbook reconstruction.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';

const [repo, runtime, onlyBooks] = process.argv.slice(2);
if (!repo || !runtime) throw new Error('Expected repository and task-runtime directory');
const requireRuntime = createRequire(path.resolve(runtime,'package.json'));
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(requireRuntime.resolve('@oai/artifact-tool')).href);
const artifactPackage=JSON.parse(await fs.readFile(path.join(runtime,'node_modules/@oai/artifact-tool/package.json'),'utf8'));
const output = path.join(repo,'LLM_Virtual_Screening/data/source_data');
const spec = JSON.parse(await fs.readFile(path.join(output,'workbook_spec.json'),'utf8'));
// RFC 4180 CSV fields are decoded before applying the explicit source types.
// A custom decoder is needed because Workbook.fromCSV creates a whole workbook
// and cannot append these multiple panel tables to their designated worksheets.
function csvRows(text) {
  const rows=[];let row=[],field='',quoted=false;
  for(let i=0;i<text.length;i++) {
    const ch=text[i];
    if(quoted) {
      if(ch==='"' && text[i+1]==='"') {field+='"';i++;}
      else if(ch==='"') quoted=false;
      else field+=ch;
    } else if(ch==='"') quoted=true;
    else if(ch===',') {row.push(field);field='';}
    else if(ch==='\n') {row.push(field);rows.push(row);row=[];field='';}
    else if(ch!=='\r') field+=ch;
  }
  if(field!=='' || row.length) {row.push(field);rows.push(row);}
  if(quoted) throw new Error('Unclosed CSV quote');
  return rows;
}
const records={};
for(const panels of Object.values(spec.workbooks)) for(const panel of panels) for(const sec of panel.sections) {
  const rows=csvRows(await fs.readFile(path.join(output,sec.csv),'utf8'));
  const header=rows.shift();
  if(JSON.stringify(header)!==JSON.stringify(sec.columns)) throw new Error(`Column mismatch: ${sec.name}`);
  records[sec.name]=rows.map((row,index)=>{
    if(row.length!==header.length) throw new Error(`Wrong row width in ${sec.name} at CSV line ${index+2}`);
    return row.map((value,column)=>{
      if(value==='') return null;
      if(sec.types[column]==='boolean') {
        const lower=value.toLowerCase();
        if(lower!=='true' && lower!=='false') throw new Error(`Invalid Boolean in ${sec.name} at CSV line ${index+2}`);
        return lower==='true';
      }
      if(sec.types[column]==='number') {
        const numeric=Number(value);
        if(!Number.isFinite(numeric)) throw new Error(`Invalid number in ${sec.name} at CSV line ${index+2}`);
        return numeric;
      }
      return value;
    });
  });
}
const previews = path.join(runtime,'previews');
await fs.mkdir(previews,{recursive:true});
const diagnostics=path.join(repo,'.local/repo_closeout/source_data_qa');
await fs.mkdir(diagnostics,{recursive:true});
const qa=[];
let previousQa=[];
const qaDir=path.join(repo,'.local/repo_closeout/source_data');
await fs.mkdir(qaDir,{recursive:true});
if(onlyBooks) {
  try { previousQa=JSON.parse(await fs.readFile(path.join(qaDir,'workbook_qa.json'),'utf8')).workbooks; }
  catch(e) { if(e.code!=='ENOENT') throw e; }
}

function letter(index) {
  let out='';
  for (let n=index+1;n>0;n=Math.floor((n-1)/26)) out=String.fromCharCode(65+(n-1)%26)+out;
  return out;
}

for (const [bookName,panels] of Object.entries(spec.workbooks)) {
  if(onlyBooks && !onlyBooks.split(',').includes(bookName)) continue;
  const wb=Workbook.create();
  const checks=[];
  for (const panel of panels) {
    const sh=wb.worksheets.add(panel.sheet);
    sh.showGridLines=false;
    sh.getRange('A2').values=[[`${bookName}${panel.sheet.slice(-1)}. ${panel.title}`]];
    sh.getRange('A2').format.font={name:'Arial',size:14,bold:true,color:'#172B4D'};
    let row=4;
    if (panel.note) {
      sh.getRange(`A${row}`).values=[[panel.note_label || 'Definition']];
      sh.getRange(`B${row}`).values=[[panel.note]];
      sh.getRange(`B${row}`).format.font={name:'Arial',size:10,color:'#1F2937'};
      row+=2;
    }
    const ranges=[];
    for (const sec of panel.sections) {
      sh.getRange(`A${row}`).values=[[sec.name.replace(/_/g,' ')]];
      sh.getRange(`A${row}`).format.font={name:'Arial',size:11,bold:true,color:'#172B4D'};
      row++;
      for (const src of sec.sources) {
        sh.getRange(`A${row}:B${row}`).values=[['Source ID',src]];
        row++;
        sh.getRange(`A${row}:B${row}`).values=[['SHA-256',spec.sources[src].sha256]];
        row++;
      }
      if (sec.note) {
        sh.getRange(`A${row}:B${row}`).values=[['Definition',sec.note]];
        row++;
      }
      row++;
      const cols=sec.columns.length;
      sh.getRangeByIndexes(row-1,0,1,cols).values=[sec.columns];
      sh.getRangeByIndexes(row-1,0,1,cols).format={fill:'#244A63',font:{name:'Arial',size:10,bold:true,color:'#FFFFFF'},wrapText:true,horizontalAlignment:'center',verticalAlignment:'center',rowHeight:34};
      const headerRow=row;
      row++;
      const dataRow=row;
      const data=records[sec.name];
      if (data.length!==sec.rows) throw new Error(`Row count mismatch: ${sec.name}`);
      // Chunked block writes keep memory bounded for the fixed-coordinate tables.
      for(let i=0;i<data.length;i+=3000) {
        sh.getRangeByIndexes(dataRow-1+i,0,Math.min(3000,data.length-i),cols).values=data.slice(i,i+3000);
      }
      for (const f of sec.formulas) {
        const formula=f.formula.replace(/\{r(\d+)\}/g,(_,i)=>String(dataRow+Number(i)));
        sh.getRangeByIndexes(dataRow-1+f.row,f.col,1,1).formulas=[[formula]];
      }
      const end=dataRow+data.length-1;
      const range=sh.getRangeByIndexes(dataRow-1,0,Math.max(1,data.length),cols);
      range.format.font={name:'Arial',size:10,color:'#1F2937'};
      range.format.numberFormat='General';
      range.format.verticalAlignment='center';
      range.format.rowHeight=18;
      for(let c=0;c<cols;c++) {
        const values=data.slice(0,100).map(r=>r[c]);
        const numeric=values.some(v=>typeof v==='number') && !values.some(v=>typeof v==='string');
        sh.getRangeByIndexes(dataRow-1,c,Math.max(1,data.length),1).format.horizontalAlignment=numeric?'right':'left';
        if(numeric) {
          const observed=values.filter(v=>v!==null);
          const display=observed.every(Number.isInteger) ? '0'
            : (observed.some(v=>Math.abs(v)>0&&Math.abs(v)<5e-7) ? '0.000000E+00' : '0.000000');
          sh.getRangeByIndexes(dataRow-1,c,Math.max(1,data.length),1).format.numberFormat=display;
        }
      }
      ranges.push({section:sec.name,headerRow,dataRow,endRow:end,cols,rows:data.length,range:`A${dataRow}:${letter(cols-1)}${end}`});
      row=end+3;
    }
    const width=Math.max(8,...panel.sections.map(s=>s.columns.length));
    sh.getRangeByIndexes(0,0,Math.max(1,row),width).format.columnWidth=20;
    sh.getRangeByIndexes(0,0,Math.max(1,row),1).format.columnWidth=22;
    // Text sources/definitions overflow into empty cells; table cells remain flat.
    const widths=Array(width).fill(18);widths[0]=22;
    for(const rg of ranges) {
      const cols=spec.workbooks[bookName].find(p=>p.sheet===panel.sheet).sections.find(s=>s.name===rg.section).columns;
      const rows=records[rg.section];
      for(let c=0;c<cols.length;c++) {
        const maxLen=Math.max(cols[c].length,...rows.slice(0,1000).map(r=>typeof r[c]==='string'?r[c].length:0));
        widths[c]=Math.max(widths[c],Math.min(68,maxLen+2));
        if(/normalized_metric|overall_score/.test(cols[c]))
          sh.getRangeByIndexes(rg.headerRow,c,rg.rows,1).format.numberFormat='0.000000';
      }
    }
    for(let c=0;c<width;c++) sh.getRangeByIndexes(0,c,Math.max(1,row),1).format.columnWidth=widths[c];
    for(const rg of ranges) {
      const cols=panel.sections.find(s=>s.name===rg.section).columns;
      for(let c=0;c<cols.length;c++) if(/SMILES|smiles|note|definition|description|chemical_name|availability/.test(cols[c])) {
        sh.getRangeByIndexes(rg.headerRow,c,rg.rows,1).format.wrapText=true;
        sh.getRangeByIndexes(rg.headerRow,c,rg.rows,1).format.autofitRows();
      }
    }
    sh.freezePanes.freezeRows(ranges[0].headerRow);
    sh.freezePanes.freezeColumns(1);
    checks.push({sheet:panel.sheet,sections:ranges});
  }
  wb.recalculate();
  for(const check of checks) {
    const sh=wb.worksheets.getItem(check.sheet);
    for(const rg of check.sections) {
      const expected=records[rg.section];
      // Inspect first, middle and last source records in the actual authored state.
      const indices=[0,Math.floor(expected.length/2),expected.length-1].filter((v,i,a)=>v>=0&&a.indexOf(v)===i);
      for(const i of indices) {
        const actual=sh.getRangeByIndexes(rg.dataRow-1+i,0,1,rg.cols).values[0];
        for(let c=0;c<rg.cols;c++) {
          const val=expected[i][c];
          if(typeof val==='number') {
            if (typeof actual[c]!=='number' || Math.abs(actual[c]-val)>1e-12*Math.max(1,Math.abs(val))) {
              throw new Error(`Numerical mismatch ${rg.section}, row ${i}, col ${c}`);
            }
          } else if(actual[c]!==val) throw new Error(`Value mismatch ${rg.section}, row ${i}, col ${c}`);
        }
      }
    }
    const first=check.sections[0];
    const inspection=await wb.inspect({kind:'table',range:`${check.sheet}!A${first.headerRow}:${letter(Math.min(first.cols-1,5))}${Math.min(first.endRow,first.headerRow+4)}`,include:'values,formulas',tableMaxRows:5,tableMaxCols:6,maxChars:2200});
    console.log(JSON.stringify({workbook:bookName,sheet:check.sheet,inspection:inspection.ndjson}));
    // Render every panel's data view. Sources/limitations are additionally rendered
    // as the opening view, keeping long flat source records readable when scrolling.
    const preview=await wb.render({sheetName:check.sheet,range:`A${first.headerRow}:${letter(Math.min(first.cols-1,6))}${Math.min(first.endRow,first.headerRow+8)}`,scale:1.2,format:'png'});
    await fs.writeFile(path.join(previews,`${check.sheet}.png`),new Uint8Array(await preview.arrayBuffer()));
  }
  const errors=await wb.inspect({kind:'match',searchTerm:'#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!',options:{useRegex:true,maxResults:100},maxChars:2500,summary:'final formula error scan'});
  if(errors.ndjson.split('\n').filter(Boolean).some(line=>JSON.parse(line).kind==='match')) {
    throw new Error(`Cell error in ${bookName}: ${errors.ndjson}`);
  }
  const name=`SourceData_${bookName}.xlsx`;
  const result=await SpreadsheetFile.exportXlsx(wb);
  await result.save(path.join(output,name));
  const sidecar=path.join(output,`${name}.inspect.ndjson`);
  try {await fs.rename(sidecar,path.join(diagnostics,`${name}.inspect.ndjson`));}
  catch(e) {if(e.code!=='ENOENT') throw e;}
  const bytes=await fs.readFile(path.join(output,name));
  qa.push({workbook:name,sha256:createHash('sha256').update(bytes).digest('hex'),bytes:bytes.length,panels:checks,errorScan:errors.ndjson});
  console.log(`Exported ${name}`);
}
const completeQa=Object.keys(spec.workbooks).map(name=>qa.find(x=>x.workbook===`SourceData_${name}.xlsx`) || previousQa.find(x=>x.workbook===`SourceData_${name}.xlsx`)).filter(Boolean);
await fs.writeFile(path.join(qaDir,'workbook_qa.json'),JSON.stringify({authoring:'@oai/artifact-tool',authoring_version:artifactPackage.version,node_version:process.version,verification:'Authored-state source spot checks, formula scan and rendered view for every worksheet; independent saved-file validation is separate.',workbooks:completeQa},null,2));
const manifestPath=path.join(output,'manifest.json');
const manifest=JSON.parse(await fs.readFile(manifestPath,'utf8'));
const releaseBooks = new Set(Object.keys(spec.workbooks).map(name => 'data/source_data/SourceData_' + name + '.xlsx'));
manifest.workbooks = manifest.workbooks.filter(record => releaseBooks.has(record.path));
for(const q of qa) {
  const record={path:`data/source_data/${q.workbook}`,sha256:q.sha256,bytes:q.bytes,worksheets:q.panels.length};
  const index=manifest.workbooks.findIndex(x=>x.path===record.path);
  if(index<0) manifest.workbooks.push(record); else manifest.workbooks[index]=record;
}
await fs.writeFile(manifestPath,JSON.stringify(manifest,null,2)+'\n');
