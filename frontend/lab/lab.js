"use strict";
const $ = id => document.getElementById(id);
const hex = n => n.toString(16).toUpperCase().padStart(2, "0");
const mint = "#63e3c0", amber = "#f8b96b", dim = "#91a8ba", white = "#e4edf4";
const examples = {
  serial_lab:["52","A6"], lfsr_reset_test:["00","01"], spn:["00","00"], spn_inverse:["2C","00"],
  aes128:["00112233445566778899AABBCCDDEEFF","000102030405060708090A0B0C0D0E0F"]
};
let rows = [], index = 0, timer, mode, requestId = 0;
const svg = (w,h,body) => `<svg viewBox="0 0 ${w} ${h}">${body}</svg>`;
const text = (x,y,label,color=white,size=15,anchor="middle") =>
  `<text x="${x}" y="${y}" text-anchor="${anchor}" fill="${color}" font-size="${size}">${label}</text>`;
const path = (d, color=dim, width=2) => `<path d="${d}" fill="none" stroke="${color}" stroke-width="${width}" stroke-linejoin="round"/>`;
const rect = (x,y,w,h,fill,stroke="none") =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="5" fill="${fill}" stroke="${stroke}"/>`;
const line = (name,value,changed=false) => `<div class="signal">${name}<${changed?"em":"b"}>${value}</${changed?"em":"b"}></div>`;
const phase = r => {
  if (r.RESET) return "RESET";
  if (r.DONE) return "DONE";
  if (r.LOAD) return "LOAD";
  for (let i=0;i<10;i++) if (r["T"+i]) return "T"+i;
  return "IDLE";
};
function serial(r, old) {
  let body = "";
  function register(y, name, prefix) {
    body += text(32,y-21,name,mint,15,"start");
    for (let i=7;i>=0;i--) {
      const x=55+(7-i)*67, bit=r[name]>>i&1, changed=(old[name]>>i&1)!==bit;
      body += rect(x,y,55,50,bit?"#16433c":"#172430",changed?amber:bit?mint:"#354858");
      body += text(x+27,y+32,bit,bit?mint:white,24)+text(x+27,y-8,prefix+i,dim,12);
      if (i) body += path(`M${x+55} ${y+25}h12l-5 -4m5 4l-5 4`,dim,1.5);
    }
    body += text(707,y+33,"0x"+hex(r[name]),white,23);
  }
  register(70,"STATE","Q");
  register(269,"BYTE","D");
  for (const [bit,y] of [[4,151],[3,163],[2,175],[0,187]]) {
    const x=82+(7-bit)*67;
    const color=r["Q"+bit]?mint:"#496072";
    body += path(`M${x} 120V${y}H212`,color);
    body += `<circle cx="${x}" cy="120" r="4" fill="${color}"/>`;
  }
  body += rect(139,139,73,61,"#172f36",mint)+text(175,176,"XOR",mint,18);
  body += path("M139 170H26V95H55",r.FEEDBACK?mint:dim);
  body += text(81,194,"FB = "+r.FEEDBACK,mint,14);
  body += path("M551 187V218H610M551 269V248H610",dim);
  body += rect(610,205,66,55,"#352c23",amber)+text(643,239,"XOR",amber,17);
  body += path("M676 233H770V351H26V294H55",amber);
  body += text(394,228,"D0 ⊕ Q0 = "+r.MIXED,amber,17);
  body += text(399,374,"Serial input to D7 on a shift edge",amber,14);
  return svg(800,390,body);
}
let laneIndex=0;
function matrix(r,prefix,previous) {
  return '<div class="matrix">'+Array.from({length:16},(_,i)=>{
    const net=prefix+(4*(i%4)+Math.floor(i/4));
    const lane=Number(net.slice(prefix.length));
    const style=r[net]!==previous[net]?"changed":"";
    if(prefix==="Q") return `<button class="${style}" data-lane="${lane}" aria-label="Inspect Q${lane}" aria-pressed="${lane===laneIndex}">${hex(r[net])}</button>`;
    return `<span class="${style} ${prefix==="SB" && lane===laneIndex?"lookup":""}">${hex(r[net])}</span>`;
  }).join("")+"</div>";
}
function aes(r,old) {
  const lane=(name,prefix)=>`<div><p class="hint">${name}</p>${matrix(r,prefix,old)}</div>`;
  return '<div class="pad"><div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">'+
    lane("State Q · select a byte","Q")+lane("Round key K","K")+
    lane("SubBytes · combinational","SB")+lane("MixColumns · combinational","MC")+
    '</div><p class="hint">Column-major AES state · T9 bypasses MixColumns</p></div>';
}
$("drawing").onclick=e=>{
  if(e.target.dataset.lane===undefined) return;
  stop();
  laneIndex=Number(e.target.dataset.lane);
  render();
  $("drawing").querySelector('[data-lane="'+laneIndex+'"]').focus({preventScroll:true});
};
function spn(r) {
  const names=["DATA","INPUT","WHITE","SUB1",mode==="spn"?"PERM":"MIX1","ROUND1","MID","SUB2","LASTROUND","BYTE"];
  let body="";
  names.forEach((name,i)=>{
    const x=30+(i<5?i:9-i)*152,y=i<5?68:230;
    const reg=["INPUT","MID","BYTE"].includes(name);
    body+=rect(x,y,126,83,reg?"#163932":"#172430",reg?mint:"#415367");
    body+=text(x+63,y+26,name,reg?mint:dim)+text(x+63,y+60,hex(r[name]),white,24);
    if(i<4) body+=text(x+139,y+49,"→",mint,22);
    if(i>4 && i<9) body+=text(x-13,y+49,"←",mint,22);
  });
  return svg(800,375,body+text(701,198,"↓",mint,24)+text(400,35,"RAM → input register → first round",dim)+text(400,352,"Green blocks hold values between clock edges",mint));
}
function wave() {
  const keys=["CLK","START","RESET","LOAD","BUSY","DONE",...(mode.includes("lab")||mode.includes("reset")?["FEEDBACK","MIXED"]:["T0","T1"])];
  const w=1100,dx=990/rows.length,h=keys.length*25+34;
  let out=rect(92+index*dx,0,dx,h,"#33403b");
  rows.forEach((r,i)=>{
    if(r.CLK || !i) out+=text(92+(i+.5)*dx,17,Math.ceil(i/2),i===index?amber:dim,13);
    out+=path(`M${92+i*dx} 24V${h}`,"#283644",1);
  });
  keys.forEach((name,k)=>{
    const y=44+25*k;
    out+=text(0,y,name,dim,13,"start");
    let d="M92 "+(y-rows[0][name]*14);
    rows.forEach((r,i)=>{d+="V"+(y-r[name]*14)+"H"+(92+(i+1)*dx);});
    out+=path(d,k===0?amber:mint,1.8);
  });
  $("timing").innerHTML=svg(w,h,out+path(`M${92+index*dx} 20V${h}`,amber,1.5));
}
function render() {
  const r=rows[index], old=rows[Math.max(0,index-1)];
  const edge=Math.ceil(index/2), max=rows.length/2;
  const serialMode="STATE" in r;
  $("phase").textContent=phase(r);
  $("fsm").innerHTML=rows.map((sample,i)=>{
    if(i && !sample.CLK) return "";
    const active=i===(index && !(index%2)?index-1:index);
    return `<button data-index="${i}" class="${active?"selected":""}">${phase(sample)}</button>`;
  }).join("");
  $("compare").hidden=mode!=="aes128";
  $("position").textContent="Clock "+edge+" / "+max;
  $("drawing").innerHTML=serialMode?serial(r,old):mode==="aes128"?aes(r,old):spn(r);
  let explanation="The clock is low. The controller is ready to sample its inputs.";
  if (r.RESET) explanation="Asynchronous reset clears the phase chain and both registers.";
  else if (index && !r.CLK) explanation="Falling edge. The rising-edge registers hold their values.";
  else if (old.RESET) explanation="Reset released. The next rising edge can load the operands.";
  else if (index && old.LOAD) explanation=serialMode?"Both muxes select the initial values. The seed and input enter the registers.":mode==="aes128"?"The state captures input XOR key. The first round is now ready.":"The input and key registers capture their bytes from RAM and the key bus.";
  else if (index && old.BUSY) {
    if (serialMode) explanation=`Q0 ⊕ Q2 ⊕ Q3 ⊕ Q4 = ${old.Q0} ⊕ ${old.Q2} ⊕ ${old.Q3} ⊕ ${old.Q4} = ${old.FEEDBACK}. This enters Q7. D0 ⊕ Q0 = ${old.MIXED} enters D7.`;
    else if (mode==="aes128") explanation=old.T9?"Round 10 bypasses MixColumns and captures the final ciphertext.":`Round ${edge-1} captures SubBytes, ShiftRows, MixColumns and key XOR in one edge.`;
    else explanation=old.T0?"MID captures the first round. The next round reads this register.":"BYTE captures the second round and DONE rises.";
  } else if(index) explanation="The RAM address moves from FF to 00 to prime the read port.";
  let html=`<h3>${index?(r.CLK?"↑ Rising edge ":"↓ Falling edge ")+edge:"Initial state"}</h3><p>${explanation}</p>`;
  const nets=serialMode?["STATE","BYTE","FEEDBACK","MIXED"]:mode==="aes128"?["RC"]:["READADDR","K0","K1","K2"];
  for (const net of nets) {
    const format=v=>["FEEDBACK","MIXED"].includes(net)?v:hex(v);
    html+=line(net,old[net]===r[net]?format(r[net]):format(old[net])+" → "+format(r[net]),old[net]!==r[net]);
  }
  html+=line("BUSY / DONE",r.BUSY+" / "+r.DONE);
  html+=line("Phase bits",Object.keys(r).filter(n=>/^T\d+$/.test(n)).reverse().map(n=>r[n]).join(""));
  if(mode==="aes128" && r.BUSY){
    const q=hex(r["Q"+laneIndex]);
    html+=`<div class="byteLookup"><small>S-BOX · LANE ${laneIndex}</small>
      <p>Q${laneIndex} = ${q} → row ${q[0]}, column ${q[1]} → <b>${hex(r["SB"+laneIndex])}</b></p>`+
      line("Next Q"+laneIndex,hex(r["NEXT"+laneIndex]))+"</div>";
  }
  if (r.DONE) html+=`<p style="overflow-wrap:anywhere;color:${mint}">Output · ${mode==="aes128"?Array.from({length:16},(_,i)=>hex(r["Q"+i])).join(""):hex(r.BYTE)}</p>`;
  if(imageMode) showBlockResult(r);
  $("inspect").innerHTML=html;
  $("pins").innerHTML=Object.entries(r).map(([k,v])=>line(k,v+"",v!==old[k])).join("");
  $("back").disabled=!index;
  $("next").disabled=index===rows.length-1;
  wave();
}
$("fsm").onclick=e=>{
  if(e.target.dataset.index!==undefined){
    stop();
    go(Number(e.target.dataset.index));
  }
};
$("flip").onclick=async()=>{
  const id=requestId;
  $("flip").disabled=true;
  const data=inputs().data.replace(/\s/g,"");
  const changed=hex(parseInt(data.slice(0,2),16)^1)+data.slice(2);
  $("diff").textContent="Running second AES circuit…";
  try{
    const other=await post("/trace/aes128",{data:changed,key:inputs().key});
    if(id!==requestId) return;
    $("diff").innerHTML=rows.map((r,i)=>{
      if(!r.CLK) return "";
      let bits=0;
      for(let j=0;j<16;j++){
        const delta=r["Q"+j]^other[i]["Q"+j];
        bits+=delta.toString(2).split("1").length-1;
      }
      return `<div class="distance"><span>${i===1?"Whiten":"Round "+((i-1)/2)}</span><meter max="128" value="${bits}"></meter>${bits} / 128 bits</div>`;
    }).join("");
  }catch(error){
    if(id===requestId) $("diff").textContent=error.message;
  }finally{
    if(id===requestId) $("flip").disabled=false;
  }
};
function stop(){
  clearInterval(timer);
  timer=null;
  $("play").textContent="▶ Play";
}
function go(i){
  index=Math.max(0,Math.min(i,rows.length-1));
  if(index===rows.length-1) stop();
  render();
}
function start(){
  if(index===rows.length-1) go(0);
  $("play").textContent="Ⅱ Pause";
  timer=setInterval(()=>go(index+(imageMode && index%2?2:1)),Number($("speed").value));
}
$("play").onclick=()=>timer?stop():start();
$("speed").onchange=()=>{if(timer){stop();start();}};
$("rewind").onclick=()=>{stop();go(0);};
$("back").onclick=()=>{stop();go(index%2?index-2:index-1);};
$("next").onclick=()=>{stop();go(index%2?index+2:index+1);};
$("timing").onclick=e=>{
  const box=$("timing").firstChild.getBoundingClientRect();
  stop();
  go(Math.floor(((e.clientX-box.left)*1100/box.width-92)*rows.length/990));
};
$("export").onclick=()=>{
  const csv=[Object.keys(rows[0]).join(","),...rows.map(r=>Object.values(r).join(","))].join("\n");
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));
  a.download=mode+"-pins.csv";
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
async function post(url,body){
  const response=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json","X-CryptoCore":"lab"},body:JSON.stringify(body)});
  const result=await response.json();
  if(!response.ok) throw Error(result.detail||"Logisim failed");
  return result;
}
let imageMode=false;
function inputs(){
  return imageMode ? blockInputs() : {data:$("data").value,key:$("key").value};
}
function invalidate(){
  requestId++;
  $("diff").textContent="Compare captured AES states with a second Logisim run after flipping the low bit of the first input byte.";
  $("flip").disabled=false;
  stop();
  $("display").hidden=true;
  $("roadmap").hidden=false;
  $("capture").disabled=false;
  $("status").className="";
  $("status").textContent="Awaiting capture";
  $("notice").textContent=imageMode?"":"Run Logisim to capture the new inputs.";
  $("encryptBlock").disabled=false;
}
async function capture(){
  invalidate();
  const id=requestId;
  mode=imageMode?"aes128":$("mode").value;
  $("encryptBlock").disabled=true;
  $("capture").disabled=true;
  $("status").textContent="Running Logisim…";
  $("notice").textContent="Capturing pins on both clock edges…";
  try{
    const trace=await post("/trace/"+mode,inputs());
    if(id!==requestId) return;
    rows=trace;
    $("source").textContent=mode+".circ · trace replay";
    $("status").textContent="Logisim · "+rows.length+" samples";
    $("status").className="ok";
    $("notice").textContent="";
    $("display").hidden=false;
    $("roadmap").hidden=true;
    $("blockResult").hidden=!imageMode;
    go(mode==="serial_lab"?1:0);
    if(imageMode && !$("bench").hidden){
      $("blockResult").scrollIntoView({block:"start"});
      start();
    }
  }catch(error){
    if(id!==requestId) return;
    $("notice").textContent=error.message;
    $("status").textContent="Capture failed";
  }finally{if(id===requestId) {
    $("capture").disabled=false;
    $("encryptBlock").disabled=false;
  }}
}
function fixture(){
  const name=$("mode").value;
  $("config").className=name==="aes128"?"aes":"";
  $("inputLabel").textContent=name==="aes128"?"Input block · hex":"Input byte · hex";
  $("keyLabel").textContent=(name.startsWith("spn")||name==="aes128"?"Key":"Seed")+" · hex";
  [$("data").value,$("key").value]=examples[name];
  capture();
}
$("config").onsubmit=e=>{e.preventDefault();capture();};
$("mode").onchange=$("fixture").onclick=fixture;
$("key").oninput=$("data").oninput=invalidate;
const projects={
  serial_lab:["Wired LFSR","Follow the one-hot phase chain, XOR tree, load muxes and two shift registers. Start with A6 and 52."],
  teaching_lab:["Digital logic workbench","Select XorUnit, SBox4, Permutation, RotateKey, ByteRegister or ShiftRegister from the project tree."],
  lfsr_reset_test:["Reset and recovery","Watch a reset pulse clear the controller before a fresh load."],
  lfsr_batch:["RAM and address counter","Inspect the 256-byte input RAM, first-read priming and LAST marker ROM."],
  spn:["SPN encryption","Follow the input through nibble ROMs, permutation and two rotated keys."],
  spn_inverse:["SPN decryption","Reverse the key mixing, bit permutation and substitutions."],
  aes128:["AES-128 round engine","Inspect 16 byte lanes, S-box ROMs, Rcon and the T9 final-round mux."],
  xor:["XOR test fixture","Compare the two input constants with the result pin."],
  lfsr:["Single-byte reference circuit","Trace the original tunnel layout with seed 01 and data 00."]
};
$("projects").innerHTML=Object.entries(projects).map(([name,[title,info]])=>
  `<article class="pad"><small>${name}.circ</small><h3>${title}</h3><p>${info}</p><div><button data-open="${name}">Open in Logisim ↗</button><a class="link" href="/circuits/${name}">↓ .circ</a></div></article>`).join("");
async function launch(name){
  const toast=$("toast");
  toast.hidden=false;
  toast.textContent="Opening "+name+".circ with its saved inputs…";
  try{await post("/open/"+name,{});}
  catch(error){toast.textContent=error.message;}
  setTimeout(()=>toast.hidden=true,4500);
}
$("open").onclick=()=>launch($("mode").value);
document.querySelectorAll("[data-open]").forEach(btn=>btn.onclick=()=>launch(btn.dataset.open));
document.querySelectorAll("[data-tab]").forEach(btn=>btn.onclick=()=>{
  stop();
  const tab=btn.dataset.tab;
  const showImage=tab==="image";
  document.querySelectorAll("main section").forEach(sec=>sec.hidden=sec.id!==(showImage?"bench":tab));
  if((tab==="bench" || showImage) && imageMode!==showImage){
    imageMode=showImage;
    $("manual").hidden=imageMode;
    $("imageLab").hidden=!imageMode;
    if(imageMode) invalidate();
    else capture();
  }
  document.querySelectorAll("[data-tab]").forEach(el=>el.classList.toggle("active",btn===el));
});
let a=0,b=1,load=1;
function logic(){
  $("a").textContent="A = "+a;
  $("b").textContent="B = "+b;
  $("y").textContent=" → Y = "+(a^b);
  $("truth").innerHTML=[0,1,2,3].map(i=>{
    const x=i>>1,z=i&1;
    return `<tr class="${x===a&&z===b?"selected":""}">${[x,z,(1-x)&z,x&(1-z),x^z].map(v=>"<td>"+v+"</td>").join("")}</tr>`;
  }).join("");
  $("load").textContent="LOAD = "+load;
  $("mux").textContent=load?"Select the seed input.":"Select the shifted feedback bus.";
  $("high").className=load?"selected":"";
  $("low").className=load?"":"selected";
}
$("a").onclick=()=>{a^=1;logic();};
$("b").onclick=()=>{b^=1;logic();};
$("load").onclick=()=>{load^=1;logic();};
logic();
if(location.hash==="#image") document.querySelector('[data-tab="image"]').click();
else fixture();
