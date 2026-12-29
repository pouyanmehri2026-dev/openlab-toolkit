"use strict";
const $=id=>document.getElementById(id);
const el=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n};
let tools=[],token="",selected=null,lastResult=null,loading=false;
const controls=new Map(),dirty=new Map();
const limit=128*1024;
function busy(yes){loading=yes;$("run").disabled=yes||!selected;$("reset").disabled=yes||!selected;document.querySelectorAll(".nav-button").forEach(n=>n.disabled=yes);$("form").querySelectorAll("textarea,input,select,button").forEach(n=>n.disabled=yes)}
function showStatus(text,style=""){const n=$("status");n.textContent=text;n.className="status "+style}
function clearResult(){lastResult=null;$("empty").hidden=false;$("result").hidden=true;$("error").hidden=true;showStatus("Ready")}
function error(message){$("error").textContent=message;$("error").hidden=false;showStatus("Error","bad")}
function remember(){if(!selected)return;dirty.set(selected.id,Object.fromEntries([...controls].map(([key,node])=>[key,node.value])))}
function nav(){const target=$("tools"),query=$("search").value.toLowerCase();target.replaceChildren();let group="";
  for(const t of tools){if(![t.title,t.group,t.description].join(" ").toLowerCase().includes(query))continue;
    if(t.group!==group){group=t.group;target.append(el("p","nav-group",group))}
    const b=el("button","nav-button");b.type="button";b.setAttribute("aria-current",String(selected?.id===t.id));b.append(el("span","nav-icon",t.icon),el("span","",t.title));
    b.disabled=loading;b.addEventListener("click",()=>choose(t));target.append(b);
  }if(!target.children.length)target.append(el("p","muted","No matching tools"));
}
function choose(t,reset=false){if(loading)return;if(!reset)remember();selected=t;if(reset)dirty.delete(t.id);
  $("tool-title").textContent=t.title;$("tool-group").textContent=t.group.toUpperCase();$("tool-icon").textContent=t.icon;$("tool-description").textContent=t.description;
  $("fields").replaceChildren();controls.clear();const saved=dirty.get(t.id)||{};
  for(const f of t.fields){const wrap=el("div","field"),head=el("div","field-label"),label=el("label","",f.label),id="field-"+f.key;label.htmlFor=id;head.append(label);let input;
    if(f.kind==="select"){input=el("select");for(const value of f.choices){const option=el("option","",value);option.value=value;input.append(option)}}
    else if(f.kind==="short"){input=el("input");input.type="text";input.inputMode="numeric";input.maxLength=16}
    else{input=el("textarea");input.rows=7;input.spellcheck=false;input.dir="auto";
      const chooser=el("input");chooser.type="file";chooser.hidden=true;
      const load=el("button","upload","Load file");load.type="button";load.addEventListener("click",()=>chooser.click());
      chooser.addEventListener("change",async()=>{const file=chooser.files[0];if(!file)return;try{if(file.size>limit)throw Error("Text file exceeds 128 KiB.");const raw=await file.arrayBuffer();input.value=new TextDecoder("utf-8",{fatal:true}).decode(raw);remember();clearResult()}catch(e){error(e.message)}finally{chooser.value=""}});
      head.append(load,chooser)
    } input.id=id;input.value=saved[f.key]??f.default;input.addEventListener("input",()=>{$("error").hidden=true});wrap.append(head,input);$("fields").append(wrap);controls.set(f.key,input)
  }clearResult();nav();busy(false)
}
function download(name,text){const url=URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));const a=el("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000)}
function drawResult(data){lastResult=data;$("empty").hidden=true;$("result").hidden=false;$("stdout").textContent=data.stdout||"(No standard output)";$("stderr").textContent=data.stderr||"";$("diagnostics").hidden=!data.stderr;
  $("artifact").hidden=!data.artifact;$("artifact-name").textContent=data.artifact?.name||"";
  if(data.exit_code===0)showStatus("Completed","ok");else if(data.exit_code===1||data.exit_code===3)showStatus("Review · exit "+data.exit_code,"warn");else showStatus("Exit "+data.exit_code,"bad")
}
$("search").addEventListener("input",nav);$("reset").addEventListener("click",()=>choose(selected,true));
$("form").addEventListener("submit",async e=>{e.preventDefault();if(loading||!selected)return;remember();const values=dirty.get(selected.id);clearResult();
  for(const v of Object.values(values))if(new TextEncoder().encode(v).length>limit){error("A field exceeds 128 KiB.");return}
  busy(true);showStatus("Running…");try{const res=await fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json","X-Workbench-CSRF":token},body:JSON.stringify({tool:selected.id,values})});const data=await res.json();if(!res.ok)throw Error(data.error||"Workbench request failed");drawResult(data)}catch(e){error(e.message)}finally{busy(false)}
});
$("download").addEventListener("click",()=>{const a=lastResult?.artifact;if(a)download(a.name,a.text)});
$("save-output").addEventListener("click",()=>{if(lastResult)download(selected.id+"-report.txt",lastResult.stdout+"\n"+lastResult.stderr)});
$("copy").addEventListener("click",async()=>{try{await navigator.clipboard.writeText(lastResult?.stdout||"");$("copy").textContent="Copied";setTimeout(()=>$("copy").textContent="Copy",1200)}catch(e){error("Clipboard unavailable. Select the output and copy manually.")}});
(async()=>{try{const res=await fetch("/api/catalog");if(!res.ok)throw Error("Cannot load local catalog.");const data=await res.json();token=data.token;tools=data.tools;if(tools.length)choose(tools[0])}catch(e){error(e.message)}})();
