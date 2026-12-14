"use strict";
const http = require("http");
const crypto = require("crypto");
const { WebSocketServer } = require("ws");
const PORT = Number(process.env.PORT || 8787);
const ORIGIN = process.env.BARA_ORIGIN || "";
const pending = new Map();
const devices = new Map();
const browsers = new Map();
const now = () => Date.now();
const random = n => crypto.randomBytes(n).toString("base64url");
const json = (res, status, obj) => { const b=Buffer.from(JSON.stringify(obj));res.writeHead(status,{"Content-Type":"application/json","Content-Length":b.length,"Cache-Control":"no-store","Access-Control-Allow-Origin":ORIGIN||"*","Access-Control-Allow-Headers":"Content-Type","Access-Control-Allow-Methods":"GET,POST,OPTIONS"});res.end(b); };
const server = http.createServer((req,res)=>{
  if(req.method==="OPTIONS"){res.writeHead(204,{"Access-Control-Allow-Origin":ORIGIN||"*","Access-Control-Allow-Headers":"Content-Type","Access-Control-Allow-Methods":"GET,POST,OPTIONS"});return res.end();}
  const u=new URL(req.url,"http://localhost");
  if(req.method==="GET"&&u.pathname==="/health")return json(res,200,{ok:true,service:"BARA TERMINAL RELAY"});
  if(req.method==="POST"&&u.pathname==="/api/register"){
    let raw="";req.on("data",c=>{raw+=c;if(raw.length>4096)req.destroy()});req.on("end",()=>{
      try{const d=JSON.parse(raw||"{}");if(!/^\d{6}$/.test(String(d.code||""))||typeof d.token!=="string"||d.token.length<32)return json(res,400,{error:"Invalid registration"});if(pending.has(d.code))return json(res,409,{error:"Code collision, restart agent"});pending.set(d.code,{token:d.token,device:String(d.device||"Termux").slice(0,80),created:now(),paired:false,browserToken:null});json(res,200,{registered:true})}catch(e){json(res,400,{error:"Invalid JSON"})}
    });return;
  }
  if(req.method==="POST"&&u.pathname==="/api/pair"){
    let raw="";req.on("data",c=>{raw+=c;if(raw.length>2048)req.destroy()});req.on("end",()=>{
      try{const d=JSON.parse(raw||"{}");const code=String(d.code||"").trim();const p=pending.get(code);if(!p||now()-p.created>300000)return json(res,400,{error:"Pairing code invalid or expired"});if(p.paired)return json(res,409,{error:"Code already used"});p.paired=true;p.browserToken=random(32);p.sessionId=random(18);json(res,200,{connected:true,device:p.device,browserToken:p.browserToken});const a=devices.get(p.token);if(a&&a.readyState===1)a.send(JSON.stringify({type:"paired",session_id:p.sessionId}));}catch(e){json(res,400,{error:"Invalid JSON"})}
    });return;
  }
  json(res,404,{error:"Not found"});
});
const wss = new WebSocketServer({noServer:true,maxPayload:1024*1024});
server.on("upgrade",(req,socket,head)=>{
  const origin=req.headers.origin||"";
  if(ORIGIN&&origin!==ORIGIN){socket.write("HTTP/1.1 403 Forbidden\r\n\r\n");return socket.destroy();}
  const u=new URL(req.url,"http://localhost");
  if(u.pathname==="/agent"){
    const token=u.searchParams.get("token")||"";
    const p=[...pending.values()].find(x=>x.token===token&&now()-x.created<300000);
    if(!p){socket.write("HTTP/1.1 401 Unauthorized\r\n\r\n");return socket.destroy();}
    wss.handleUpgrade(req,socket,head,ws=>{ws.role="agent";ws.pair=p;ws.token=token;wss.emit("connection",ws,req)});
  }else if(u.pathname==="/browser"){
    const bt=u.searchParams.get("token")||"";
    const p=[...pending.values()].find(x=>x.browserToken===bt&&x.paired);
    if(!p){socket.write("HTTP/1.1 401 Unauthorized\r\n\r\n");return socket.destroy();}
    wss.handleUpgrade(req,socket,head,ws=>{ws.role="browser";ws.pair=p;wss.emit("connection",ws,req)});
  }else{socket.write("HTTP/1.1 404 Not Found\r\n\r\n");socket.destroy();}
});
wss.on("connection",(ws)=>{
  const p=ws.pair;
  if(ws.role==="agent"){
    const old=devices.get(ws.token);if(old&&old!==ws)old.close();
    devices.set(ws.token,ws);
    ws.send(JSON.stringify({type:"agent_status",device:p.device}));
    if(p.paired&&p.sessionId)ws.send(JSON.stringify({type:"paired",session_id:p.sessionId}));
  }else{
    const old=browsers.get(p.browserToken);if(old&&old!==ws)old.close();
    browsers.set(p.browserToken,ws);
    const a=devices.get(p.token);
    if(a&&a.readyState===1)a.send(JSON.stringify({type:"browser_connected"}));
    else ws.send(JSON.stringify({type:"error",message:"Termux agent is offline"}));
  }
  ws.on("message",data=>{
    let msg;try{msg=JSON.parse(data.toString())}catch{return}
    if(ws.role==="agent"){
      const b=browsers.get(p.browserToken);
      if(b&&b.readyState===1)b.send(JSON.stringify(msg));
    }else{
      const a=devices.get(p.token);
      if(a&&a.readyState===1)a.send(JSON.stringify(msg));
      else ws.send(JSON.stringify({type:"error",message:"Termux agent is offline"}));
    }
  });
  ws.on("close",()=>{
    if(ws.role==="agent"&&devices.get(ws.token)===ws)devices.delete(ws.token);
    if(ws.role==="browser"&&browsers.get(p.browserToken)===ws)browsers.delete(p.browserToken);
  });
});
setInterval(()=>{for(const [code,p] of pending){if(now()-p.created>30*60*1000){pending.delete(code);devices.delete(p.token);browsers.delete(p.browserToken)}}},60000).unref();
server.listen(PORT,"0.0.0.0",()=>console.log(`BARA relay listening on ${PORT}`));
