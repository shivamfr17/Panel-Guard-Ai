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
const defaults = csv.split("\n").slice(1).map(row=>row.split(",")[0]);
let source = sample, reference = [...defaults], readings = null, showMarks = false, busy = false;
function statusText(text) { $("status").textContent = text; }
function setBusy(value) {
  busy = value;
  for (const id of ["open","scan","edit","reset","original"]) $(id).disabled = busy;
  for (const id of ["save","json","print","marked"]) $(id).disabled = busy || !readings;
  $("loading").hidden = !busy;
  $("scan").lastChild.nodeValue = busy ? "Processing…" : "Scan labels";
}
function comparison() {
  const labels = new Set(reference.map(key));
  const observed = new Map();
  for (const word of readings || []) {
    const id = key(word.text);
    if (!observed.has(id) || observed.get(id).confidence < word.confidence) observed.set(id,word);
  }
  const matches = reference.filter(label => observed.has(key(label)));
  const missing = reference.filter(label => !observed.has(key(label)));
  const extras = [...observed.values()].filter(word => !labels.has(key(word.text)));
  return {matches, missing, extras, observed};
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
  for (const word of readings) {
    const [x,y,bw,bh] = word.box.map((v,i)=>v*(i%2?h:w));
    const good = expected.has(key(word.text));
    const color = !expected.size ? "#14608e" : good ? "#00785d" : "#b83229";
    const caption = (!expected.size ? "READ" : good ? "MATCH" : "EXTRA") + "  " + word.confidence + "%";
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
}
function switchView(marked) {
  showMarks = Boolean(marked && readings);
  $("original").setAttribute("aria-pressed",!showMarks);
  $("marked").setAttribute("aria-pressed",showMarks);
  draw(showMarks);
}
function render() {
  const {matches,missing,extras,observed} = comparison();
  const hasList = reference.length > 0, checked = readings && hasList;
  $("total").textContent = reference.length;
  $("matched").textContent = checked ? matches.length : "–";
  $("missing").textContent = checked ? missing.length : "–";
  const note = $("notice");
  note.className = "notice";
  if (!readings) {
    note.textContent = hasList ? "Select Scan labels to compare the image with the list below." : "Select Edit list to add your reference, or scan to read the photo first.";
  } else if (!readings.length) {
    note.textContent = "No clear labels found. Try a sharp, evenly lit close-up.";
  } else if (!hasList) {
    note.textContent = "OCR complete. Add a reference with Edit list to compare these readings.";
  } else if (missing.length || extras.length) {
    note.classList.add("review");
    const brief = list => list.slice(0,4).join(", ") + (list.length>4 ? " and "+(list.length-4)+" more" : "");
    note.textContent = [missing.length ? "Not read · " + brief(missing) : "",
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
  reference = image===sample ? [...defaults] : [];
  statusText(image===sample ? "Sample loaded · 1440 × 860" : "Photo ready · " + image.naturalWidth+" × "+image.naturalHeight);
  render();
}
$("reset").onclick = ()=>loadPhoto(sample,"Training panel 01");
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
  const {matches,missing,extras} = comparison();
  const payload = {mode:"Offline label review",photo:$("name").textContent, reference, readings,
    boxFormat:"relative left, top, width, height", comparison:reference.length ? {matches,missing,extras} : null,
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
  return labels;
}
$("edit").onclick = ()=>{
  $("entries").value=reference.join("\n");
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
    $("entries").value=parseCSV(await file.text()).join("\n");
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
  $("editor").close();
  render();
};
$("cancel").onclick=()=>$("editor").close();
$("about").onclick=()=>$("info").showModal();
$("close").onclick=()=>$("info").close();
setBusy(true);
sample.decode().then(()=>$("reset").onclick()).catch(()=>{statusText("Sample unavailable. Open a photo.");setBusy(false);});
