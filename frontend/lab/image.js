"use strict";
// File bytes stay in this browser. Only one 128-bit input enters the trace API.
const pageSize=8;
let fileBytes, selectedBlock=0, previewURL, fileRequest=0;
const blockCount=()=>Math.ceil(fileBytes.length/16);
const blockBytes=n=>fileBytes.subarray(n*16,n*16+16);
const asHex=bytes=>Array.from(bytes,hex).join("");
function blockInputs(){
  if(!fileBytes) throw Error("Choose an image first.");
  return {data:asHex(blockBytes(selectedBlock)).padEnd(32,"0"),key:$("imageKey").value};
}
function selectBlock(n){
  if(!fileBytes) return;
  selectedBlock=Math.max(0,Math.min(blockCount()-1,Math.trunc(n)||0));
  if(imageMode) invalidate();
  const start=selectedBlock-selectedBlock%pageSize;
  $("jump").max=blockCount()-1;
  $("jump").value=selectedBlock;
  $("prevPage").disabled=start===0;
  $("nextPage").disabled=start+pageSize>=blockCount();
  $("cards").replaceChildren();
  for(let i=start;i<Math.min(start+pageSize,blockCount());i++){
    const bytes=blockBytes(i);
    const card=document.createElement("button");
    card.setAttribute("aria-pressed",i===selectedBlock);
    card.setAttribute("aria-label","Select block "+i);
    card.title="Bytes "+16*i+"–"+(16*i+bytes.length-1)+" · "+Array.from(bytes,hex).join(" ");
    card.innerHTML='<span>#'+i+'</span><code>'+asHex(bytes.slice(0,4))+'</code><div>'+
      Array.from(bytes,x=>'<i style="opacity:'+(0.14+0.86*x/255)+'"></i>').join("")+'</div>';
    card.onclick=()=>selectBlock(i);
    $("cards").append(card);
  }
  const bytes=blockBytes(selectedBlock), offset=16*selectedBlock;
  $("range").textContent="Block "+selectedBlock+"   /   Bytes "+offset+"–"+(offset+bytes.length-1)+
    (bytes.length<16?"   /   "+(16-bytes.length)+" zero-fill bytes":"");
  $("plain").innerHTML=Array.from({length:16},(_,i)=>i<bytes.length?
    "<span>"+hex(bytes[i])+"</span>":"<em>00</em>").join("");
}
function showBlockResult(r){
  $("blockLabel").textContent="Block "+selectedBlock;
  $("resultLabel").textContent=r.DONE?"Ciphertext":r.LOAD?"AES input":"State Q";
  $("resultBytes").textContent=Array.from({length:16},(_,i)=>
    r.LOAD?blockInputs().data.slice(i*2,i*2+2):hex(r["Q"+i])).join(" ");
  $("saveBlock").disabled=!r.DONE;
}
$("saveBlock").onclick=()=>{
  if(!imageMode || !rows[index]?.DONE || $("display").hidden) return;
  const bytes=Uint8Array.from({length:16},(_,i)=>rows[index]["Q"+i]);
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([bytes],{type:"application/octet-stream"}));
  a.download="aes-block-"+selectedBlock+".bin";
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
async function loadImage(file){
  if(!file) return;
  const id=++fileRequest;
  let url;
  try{
    if(!/^image\/(png|jpeg|webp|gif|bmp)$/.test(file.type) || !file.size)
      throw Error("Choose a PNG, JPEG, WebP, GIF or BMP image.");
    if(file.size>32*1024*1024) throw Error("Choose an image up to 32 MiB.");
    url=URL.createObjectURL(file);
    const img=new Image();
    img.src=url;
    await img.decode();
    const bytes=new Uint8Array(await file.arrayBuffer());
    if(id!==fileRequest) return;
    fileBytes=bytes;
    if(previewURL) URL.revokeObjectURL(previewURL);
    previewURL=url;
    $("preview").src=url;
    $("preview").hidden=false;
    $("fileName").textContent=file.name;
    $("fileSize").textContent=img.naturalWidth+" × "+img.naturalHeight+" · "+bytes.length.toLocaleString()+" bytes";
    $("total").textContent=blockCount().toLocaleString()+" blocks · 16 B";
    selectBlock(0);
  }catch(err){
    if(id===fileRequest && imageMode)
      $("notice").textContent=err.name==="EncodingError"?"This image could not be decoded.":err.message;
  }finally{
    if(url && url!==previewURL) URL.revokeObjectURL(url);
  }
}
$("imageKey").value=examples.aes128[1];
$("imageKey").oninput=invalidate;
$("imageForm").onsubmit=e=>{e.preventDefault();capture();};
$("jump").onchange=()=>selectBlock($("jump").valueAsNumber);
$("jump").onkeydown=e=>{if(e.key==="Enter") e.target.blur();};
$("prevPage").onclick=()=>selectBlock(selectedBlock-selectedBlock%pageSize-pageSize);
$("nextPage").onclick=()=>selectBlock(selectedBlock-selectedBlock%pageSize+pageSize);
$("pick").onclick=()=>$("upload").click();
$("upload").onchange=e=>{loadImage(e.target.files[0]);e.target.value="";};
$("drop").ondragover=e=>{e.preventDefault();$("drop").classList.add("over");};
$("drop").ondragleave=()=>$("drop").classList.remove("over");
$("drop").ondrop=e=>{
  e.preventDefault();
  $("drop").classList.remove("over");
  loadImage(e.dataTransfer.files[0]);
};

// A small offline test image with real PNG headers and compressed pixel data.
function sampleImage(){
  const canvas=document.createElement("canvas");
  canvas.width=400;canvas.height=180;
  const c=canvas.getContext("2d");
  const sky=c.createLinearGradient(0,0,0,180);
  sky.addColorStop(0,"#193056");sky.addColorStop(.7,"#ff9f82");sky.addColorStop(1,"#fdd89a");
  c.fillStyle=sky;c.fillRect(0,0,400,180);
  c.fillStyle="#ffe6a3";c.beginPath();c.arc(268,80,38,0,2*Math.PI);c.fill();
  ["#575487","#20516a","#123744","#0c242c"].forEach((color,k)=>{
    c.fillStyle=color;c.beginPath();c.moveTo(0,180);
    for(let x=0;x<=400;x+=4)
      c.lineTo(x,94+21*k+20*Math.sin(x/40+3*k)+8*Math.cos(x/13+k)+3*Math.sin(x/3));
    c.lineTo(400,180);c.fill();
  });
  const generation=++fileRequest;
  canvas.toBlob(blob=>{
    if(blob && generation===fileRequest) loadImage(new File([blob],"dusk.png",{type:"image/png"}));
  });
}
$("sample").onclick=sampleImage;
sampleImage();
