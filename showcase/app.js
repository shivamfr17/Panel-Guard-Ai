"use strict";
const $ = id => document.getElementById(id);
let engine;
async function startEngine() {
  // Bundle the WebAssembly runtime and serve English from memory inside the dedicated worker.
  const preload = `
    const english = '${$("language").textContent.trim()}';
    self.fetch = async function(url) {
      if (!String(url).endsWith('/eng.traineddata')) throw new Error('Offline only');
      return new Response(Uint8Array.from(atob(english), c => c.charCodeAt(0)));
    };
  `;
  const source = Uint8Array.from(atob($("worker").textContent.trim()), c => c.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([preload, source], {type: "text/javascript"}));
  try {
    const worker = await Tesseract.createWorker("eng", 1, {
      workerPath: url, workerBlobURL: false, langPath: "./local", cacheMethod: "none", gzip: false,
      logger: m => {if (m.status === "recognizing text") statusText("Reading labels · " + Math.round(100*m.progress) + "%");},
      errorHandler: () => statusText("Could not start offline OCR. Reopen this file in Chrome or Edge.")
    });
    await worker.setParameters({tessedit_pageseg_mode: "11"});
    return worker;
  } finally {
    URL.revokeObjectURL(url);
  }
}

async function recognize(image) {
  if (!engine) engine = await startEngine();
  const input = document.createElement("canvas");
  const scale = Math.min(2, 2600 / Math.max(image.naturalWidth, image.naturalHeight));
  input.width = Math.max(1, Math.round(image.naturalWidth * scale));
  input.height = Math.max(1, Math.round(image.naturalHeight * scale));
  const ctx = input.getContext("2d");
  ctx.fillStyle = "white";
  ctx.fillRect(0, 0, input.width, input.height);
  ctx.imageSmoothingQuality = "high";
  ctx.filter = "grayscale(1)";
  ctx.drawImage(image, 0, 0, input.width, input.height);
  const {data} = await engine.recognize(input, {}, {text: true, tsv: true});
  const words = [];
  for (const row of data.tsv.split("\n")) {
    const cols = row.split("\t");
    if (cols[0] !== "5" || cols.length !== 12) continue;
    const text = cols[11].trim();
    const [x,y,w,h,confidence] = cols.slice(6,11).map(Number);
    if (!/^[+-]?[a-zA-Z0-9]+(?:[./:_+-][a-zA-Z0-9]+)*%?$/.test(text) || text.length > 40) continue;
    const minimum = /^\d+$/.test(text) ? 90 : /\d/.test(text) ? 70 : 85;
    if (confidence < minimum || w <= 0 || h <= 0 || (!/\d/.test(text) && text.length < 2)) continue;
    words.push({text, confidence: Math.round(confidence), box:[x/input.width, y/input.height, w/input.width, h/input.height]});
  }
  return words;
}

const key = label => label.replace(/\s/g,"").toUpperCase();
const sample = $("photo");
const csv = $("reference").textContent.trim();
const {labels: defaults, regions: defaultRegions} = parseCSV(csv);
const boards = [...document.querySelectorAll("[data-board]")];
let regions = defaultRegions, draftRegions, checkRegions = true;
let source = sample, reference = [...defaults], readings = null, showMarks = false, busy = false;
function statusText(text) { $("status").textContent = text; }
function setBusy(value) {
  busy = value;
  for (const button of boards) button.disabled = busy;
  for (const id of ["open","scan","edit","reset","original"]) $(id).disabled = busy;
  for (const id of ["save","json","print","marked"]) $(id).disabled = busy || !readings;
  $("loading").hidden = !busy;
  $("scan").lastChild.nodeValue = busy ? "Processing…" : "Scan labels";
}
function outsideRegion(word) {
  const region = checkRegions && regions.get(key(word.text));
  if (!region) return false;
  const [left,top,right,bottom] = region;
  const [x,y,w,h] = word.box;
  const cx = (x+w/2)*100, cy = (y+h/2)*100;
  return !(left <= cx && cx <= right && top <= cy && cy <= bottom);
}
function comparison() {
  const labels = new Set(reference.map(key));
  const observed = new Map();
  for (const word of readings || []) {
    const id = key(word.text);
    if (!observed.has(id) || observed.get(id).confidence < word.confidence) observed.set(id,word);
  }
  const misplaced = new Set((readings || []).filter(outsideRegion).map(w=>key(w.text)));
  const positions = reference.filter(label=>misplaced.has(key(label)));
  const matches = reference.filter(label => observed.has(key(label)) && !misplaced.has(key(label)));
  const missing = reference.filter(label => !observed.has(key(label)));
  const extras = [...observed.values()].filter(word => !labels.has(key(word.text)));
  return {matches, missing, extras, observed, positions, misplaced};
}
function draw(marked, canvas=$("canvas")) {
  const scale = Math.min(1,2600 / Math.max(source.naturalWidth,source.naturalHeight));
  canvas.width = Math.max(1,Math.round(scale*source.naturalWidth));
  canvas.height = Math.max(1,Math.round(scale*source.naturalHeight));
  const ctx = canvas.getContext("2d");
  const w=canvas.width, h=canvas.height;
  ctx.drawImage(source,0,0,w,h);
  if (!marked || !readings) return;
  const unit = Math.max(0.5,Math.max(w,h)/1440);
  const expected = new Set(reference.map(key));
  const {misplaced} = comparison();
  for (const word of readings) {
    const [x,y,bw,bh] = word.box.map((v,i)=>v*(i%2?h:w));
    const good = expected.has(key(word.text));
    const check = misplaced.has(key(word.text));
    const color = check ? "#995000" : !expected.size ? "#14608e" : good ? "#00785d" : "#b83229";
    const caption = check ? "CHECK POSITION" : (!expected.size ? "READ" : good ? "MATCH" : "EXTRA") + "  " + word.confidence + "%";
    ctx.lineWidth = 5*unit;
    ctx.strokeStyle = color;
    ctx.strokeRect(x-9*unit,y-8*unit,bw+18*unit,bh+16*unit);
    ctx.font = "bold " + 20*unit + "px Arial";
    const tw = ctx.measureText(caption).width+18*unit;
    const tx = Math.max(0,Math.min(w-tw,x-11*unit));
    const ty = y>43*unit ? y-42*unit : Math.min(h-34*unit,y+bh+10*unit);
    ctx.fillStyle = color;
    ctx.fillRect(tx,ty,tw,34*unit);
    ctx.fillStyle = "white";
    ctx.fillText(caption,tx+9*unit,ty+24*unit);
  }
  if (!checkRegions) return;
  for (const label of reference) {
    const id = key(label), region = regions.get(id);
    if (!region || (!misplaced.has(id) && readings.some(word=>key(word.text)===id))) continue;
    const [l,t,r,b] = region.map((v,i)=>v*(i%2?h:w)/100);
    ctx.strokeStyle = "#6440a5";
    ctx.lineWidth = 4*unit;
    ctx.setLineDash([10*unit,6*unit]);
    ctx.strokeRect(l,t,r-l,b-t);
    ctx.setLineDash([]);
    const caption = "Expect " + label;
    ctx.font = "bold " + 20*unit + "px Arial";
    const tw = Math.min(w,ctx.measureText(caption).width+18*unit);
    const tx = Math.min(l,w-tw), ty = Math.min(h-30*unit, b+30*unit<=h ? b : b-30*unit);
    ctx.fillStyle = "#6440a5";
    ctx.fillRect(tx,ty,tw,30*unit);
    ctx.fillStyle = "white";
    ctx.fillText(caption,tx+9*unit,ty+22*unit,Math.max(1,tw-18*unit));
  }
}
function switchView(marked) {
  showMarks = Boolean(marked && readings);
  $("original").setAttribute("aria-pressed",!showMarks);
  $("marked").setAttribute("aria-pressed",showMarks);
  draw(showMarks);
}
function render() {
  const {matches,missing,extras,observed,positions,misplaced} = comparison();
  const hasList = reference.length > 0, checked = readings && hasList;
  const positionCount = reference.filter(label=>checkRegions && regions.has(key(label))).length;
  $("scope").textContent = !hasList ? "No list selected" : positionCount ?
    "Checking text and " + positionCount + " position" + (positionCount===1 ? "" : "s") : "Checking text only";
  $("total").textContent = reference.length;
  $("matched").textContent = checked ? matches.length : "–";
  $("missing").textContent = checked ? missing.length + positions.length : "–";
  const note = $("notice");
  note.className = "notice";
  if (!readings) {
    note.textContent = hasList ? "Select Scan labels to compare the image with the list below." : "Select Edit list to add your reference, or scan to read the photo first.";
  } else if (!readings.length) {
    note.textContent = "No clear labels found. Try a sharp, evenly lit close-up.";
  } else if (!hasList) {
    note.textContent = "OCR complete. Add a reference with Edit list to compare these readings.";
  } else if (missing.length || extras.length || positions.length) {
    note.classList.add("review");
    const brief = list => list.slice(0,4).join(", ") + (list.length>4 ? " and "+(list.length-4)+" more" : "");
    note.textContent = [positions.length ? "Check position · " + brief(positions) : "",
      missing.length ? "Not read · " + brief(missing) : "",
      extras.length ? "Outside list · " + brief(extras.map(w=>w.text)) : ""].filter(Boolean).join("   /   ");
  } else {
    note.classList.add("matched");
    note.textContent = "All expected labels were read. Verify them against the photo.";
  }
  $("rows").replaceChildren();
  function row(label,word,state,color="") {
    const tr = document.createElement("tr");
    for (const text of [label,word ? word.confidence+"%" : "–",state]) {
      const td = document.createElement("td");
      td.textContent = text;
      tr.append(td);
    }
    tr.lastChild.className = color;
    $("rows").append(tr);
  }
  for (const label of reference) {
    const word = observed.get(key(label));
    if (!readings) row(label,null,"Waiting");
    else if (misplaced.has(key(label))) row(label,word,"Position","warn");
    else if (word) row(label,word,"Matched","good");
    else row(label,null,"Check photo","warn");
  }
  for (const word of extras) row(word.text,word,hasList ? "Extra" : "Read",hasList ? "bad" : "");
  switchView(showMarks);
  setBusy(false);
}
function download(blob, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),15000);
}
function loadPhoto(image, name) {
  source = image;
  $("name").textContent = name;
  readings = null;
  showMarks = false;
  const example = boards.some(button=>button.dataset.board===image.id);
  for (const button of boards) button.setAttribute("aria-pressed",button.dataset.board===image.id);
  reference = example ? [...defaults] : [];
  regions = example ? defaultRegions : new Map();
  checkRegions = example;
  statusText(example ? "Sample loaded · 1440 × 860" : "Photo ready · " + image.naturalWidth+" × "+image.naturalHeight);
  render();
}
for (const button of boards) {
  button.onclick = ()=>loadPhoto($(button.dataset.board),button.textContent);
}
$("reset").onclick = ()=>boards[0].click();
$("open").onclick = ()=>$("upload").click();
$("upload").onchange = async function() {
  const file = this.files[0];
  this.value = "";
  if (!file || busy) return;
  if (!["image/png","image/jpeg","image/webp"].includes(file.type) || file.size>25*1024*1024) {
    statusText("Choose a PNG, JPG or WebP up to 25 MB."); return;
  }
  setBusy(true);
  const url = URL.createObjectURL(file);
  try {
    const photo = new Image();
    photo.src = url;
    await photo.decode();
    if (photo.naturalWidth*photo.naturalHeight>40000000) throw new Error("Too large");
    loadPhoto(photo,file.name);
  } catch {
    statusText("Could not load that photo. Try an image under 40 megapixels.");
  } finally {URL.revokeObjectURL(url); setBusy(false);}
};
$("scan").onclick = async ()=>{
  if (busy) return;
  readings = null;
  render();
  setBusy(true);
  statusText("Starting local OCR…");
  let timer;
  try {
    readings = await Promise.race([recognize(source),new Promise((_,reject)=>{
      timer = setTimeout(()=>reject(new Error("OCR timeout")),60000);
    })]);
    showMarks = true;
    statusText("Scan complete · "+readings.length+" readings");
  } catch {
    if (engine) engine.terminate();
    engine = null;
    statusText("OCR unavailable. Try a smaller image in Chrome or Edge.");
  } finally {clearTimeout(timer); render();}
};
$("marked").onclick = ()=>switchView(true);
$("original").onclick = ()=>switchView(false);
$("save").onclick = ()=>{
  const canvas = document.createElement("canvas");
  draw(true,canvas);
  canvas.toBlob(blob=>blob ? download(blob,"PanelGuard-marked.png") : statusText("Could not export this photo."));
};
$("print").onclick = ()=>{switchView(true); window.print();};
$("json").onclick = ()=>{
  const {matches,missing,extras,positions} = comparison();
  const payload = {mode:"Offline label review",photo:$("name").textContent, reference, readings,
    boxFormat:"relative left, top, width, height", comparison:reference.length ? {matches,missing,extras,positions} : null,
    expectedRegionPct:checkRegions ? Object.fromEntries(reference.filter(l=>regions.has(key(l))).map(l=>[l,regions.get(key(l))])) : {},
    note:"OCR review only. Verify the original. No electrical safety determination."};
  download(new Blob([JSON.stringify(payload,null,2)],{type:"application/json"}),"PanelGuard-labels.json");
};
function parseCSV(text) {
  const rows = [];
  let row = [], field = "", quoted = false;
  for (let i=0;i<text.length;i++) {
    const c=text[i];
    if (c==='"') {
      if (quoted && text[i+1]==='"') {field+='"'; i++;}
      else quoted=!quoted;
    } else if (!quoted && (c==="," || c==="\n" || c==="\r")) {
      row.push(field.trim()); field="";
      if (c!==",") {if(row.some(Boolean)) rows.push(row);row=[];}
    } else field+=c;
  }
  if (quoted) throw new Error("Unclosed quotation mark in CSV.");
  row.push(field.trim());
  if (row.some(Boolean)) rows.push(row);
  const headers = (rows.shift()||[]).map(s=>s.toLowerCase());
  const index = headers.findIndex(h=>["expected_label","label","wire_label","wire_number","wire number"].includes(h));
  if (index<0) throw new Error("Use a CSV with an expected_label column.");
  const labels = rows.map(row=>row[index]||"").filter(Boolean);
  if (!labels.length || labels.some(s=>/[\r\n]/.test(s))) throw new Error("Use one identifier per row.");
  const cols = ["left_pct","top_pct","right_pct","bottom_pct"].map(h=>headers.indexOf(h));
  const regions = new Map();
  for (const row of rows) {
    const fields = cols.map(i=>row[i]||"");
    if (!row[index] || !fields.some(Boolean)) continue;
    const [l,t,r,b] = fields.map(Number);
    if (fields.includes("") || !(0<=l && l<r && r<=100 && 0<=t && t<b && b<=100)) {
      throw new Error("Each location needs four valid edges from 0 to 100 percent.");
    }
    regions.set(key(row[index]), [l,t,r,b]);
  }
  return {labels,regions};
}
function editRegions(values,enabled) {
  draftRegions=values;
  $("regions").hidden=!values.size;
  $("checkRegions").checked=Boolean(values.size && enabled);
}
$("edit").onclick = ()=>{
  $("entries").value=reference.join("\n");
  editRegions(regions,checkRegions);
  $("message").textContent="";
  $("editor").showModal();
};
$("csvOpen").onclick=()=>$("csv").click();
$("csvSave").onclick=()=>download(new Blob([csv+"\n"],{type:"text/csv"}),"reference.csv");
$("csv").onchange=async function() {
  const file=this.files[0]; this.value="";
  if (!file) return;
  try {
    if(file.size>1024*1024) throw new Error("Choose a CSV smaller than 1 MB.");
    const imported=parseCSV(await file.text());
    $("entries").value=imported.labels.join("\n");
    editRegions(imported.regions,true);
    $("message").textContent="";
  } catch(e) {$("message").textContent=e.message;}
};
$("apply").onclick=()=>{
  const labels=$("entries").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
  if(!labels.length || labels.length>500 || labels.some(l=>l.length>40)) {
    $("message").textContent="Enter 1 to 500 identifiers, up to 40 characters each."; return;
  }
  if(new Set(labels.map(key)).size!==labels.length) {
    $("message").textContent="Remove duplicate identifiers."; return;
  }
  reference=labels;
  regions=draftRegions;
  checkRegions=$("checkRegions").checked;
  $("editor").close();
  render();
};
$("cancel").onclick=()=>$("editor").close();
$("about").onclick=()=>$("info").showModal();
$("close").onclick=()=>$("info").close();
setBusy(true);
Promise.all(boards.map(button=>$(button.dataset.board).decode())).then(()=>boards[0].onclick()).catch(()=>{statusText("Sample unavailable. Open a photo.");setBusy(false);});
