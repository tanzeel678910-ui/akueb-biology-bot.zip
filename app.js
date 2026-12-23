const $=id=>document.getElementById(id);
const modes={
"Teacher":["Which topic should I teach you?","Teach like a patient class teacher: one topic at a time, simple words, a local example, then ask one check question and wait for the answer."],
"Homework":["Type your homework question.","Help with homework: give a hint and the first step, let the student try, and give the full worked solution when asked."],
"Test":["Which topics, and how many marks?","Set an AKU-EB style practice test: MCQs with four options, then constructed response questions with marks, using clear command words and cognitive levels. If the student pastes the official exam specification, follow it exactly. Hide answers until the student submits, then mark with a marking scheme, give a percentage and list weak topics."],
"Exam focus":["Ask for a revision plan or a mock paper.","Build a revision priority list and mock paper from the outline, covering all of them and weighting by cognitive level. If the student pastes past paper questions, report which topics recur. Never claim to know or predict the real paper; say that any syllabus topic can be examined."]};
let mode="Teacher",hist=[],busy=false,ctl;
function show(el,t){el.textContent="";t.split(/```svg([\s\S]*?)```/).forEach((part,i)=>{if(i%2){let x=part.trim();if(!x.includes("xmlns="))x=x.replace("<svg",'<svg xmlns="http://www.w3.org/2000/svg"');const im=new Image();im.alt="Biology diagram";im.onerror=()=>im.replaceWith("(The diagram could not be drawn. Tap Show a diagram to try again.)");im.src="data:image/svg+xml;charset=utf-8,"+encodeURIComponent(x);el.append(im)}else el.append(part.split("```svg")[0]+(part.includes("```svg")?"Drawing diagram…":""))})}
function add(t,c){const d=document.createElement("div");d.className="msg "+(c||"");d.textContent=t;$("chat").append(d);return d}
function reset(){if(ctl)ctl.abort();hist=[];$("chat").textContent="";$("q").placeholder=modes[mode][0]}
$("ch").onchange=reset;
Object.keys(modes).forEach(m=>{const b=document.createElement("button");b.textContent=m;b.setAttribute("aria-pressed",m===mode);b.onclick=()=>{mode=m;[...$("modes").children].forEach(x=>x.setAttribute("aria-pressed",x===b));reset()};$("modes").append(b)});
$("new").onclick=reset;
$("send").onclick=async()=>{
const text=$("q").value.trim(),n=+$("ch").value;
if(busy||!text)return;
busy=true;$("send").disabled=true;ctl=new AbortController();
add(text,"me");const out=add("Thinking…");$("q").value="";
const msgs=[...hist.slice(-12),{role:"user",content:text}];
try{
const res=await fetch("/api/chat",{method:"POST",signal:ctl.signal,headers:{"Content-Type":"application/json","X-Access-Code":$("code").value},body:JSON.stringify({mode,chapter:n,messages:msgs})});
const r=await res.json();
if(!res.ok)throw new Error(typeof r.detail==="string"?r.detail:"The request was not accepted.");
show(out,r.text+(r.truncated?"\n(Cut short. Send “continue”.)":""));
$("model").textContent=r.modelApplied?"Model used for the last answer: "+r.modelApplied:"";
hist.push({role:"user",content:text},{role:"assistant",content:r.text});
}catch(e){out.textContent="Couldn’t get an answer ("+e.message+"). Try again in a moment.";$("q").value=text}
busy=false;$("send").disabled=false};
const quick=t=>{if(busy)return;$("q").value=t;$("send").click()};
$("start").onclick=()=>quick({Teacher:"Teach me the first topic.",Homework:"Ask me for my homework question.",Test:"Give me a short test on this chapter.","Exam focus":"Make me a revision plan."}[mode]);
$("easy").onclick=()=>{if(hist.length)quick("Say your last answer again, very short and simple, in no more than 5 short lines with easy words.")};
$("draw").onclick=()=>quick(hist.length?"Draw a labelled diagram for your last answer.":"Teach me one key topic with a labelled diagram.");
reset();
