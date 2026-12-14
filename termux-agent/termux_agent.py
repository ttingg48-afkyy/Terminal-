import asyncio, json, os, pty, fcntl, termios, struct, subprocess
import socket, sys, urllib.request, secrets, time, uuid, errno
from urllib.parse import quote
import websockets

if len(sys.argv) < 2:
    raise SystemExit("Usage: python termux_agent.py https://YOUR-RELAY")
BASE = sys.argv[1].rstrip("/")
if BASE.startswith("https://"):
    WS_BASE = "wss://" + BASE[8:]
elif BASE.startswith("http://"):
    WS_BASE = "ws://" + BASE[7:]
elif BASE.startswith(("wss://", "ws://")):
    WS_BASE = BASE
else:
    raise SystemExit("Relay URL must start with https://, http://, wss:// or ws://")
HTTP_BASE = BASE.replace("wss://", "https://", 1).replace("ws://", "http://", 1)
CODE = str(secrets.randbelow(900000) + 100000)
TOKEN = secrets.token_urlsafe(32)
SESSIONS = {}
CLIENT = None

def api_register():
    body = json.dumps({"code": CODE, "token": TOKEN, "device": socket.gethostname()+" / Termux"}).encode()
    req = urllib.request.Request(HTTP_BASE+"/api/register", data=body, headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())

async def send(data):
    global CLIENT
    if CLIENT and CLIENT.open:
        try: await CLIENT.send(json.dumps(data))
        except Exception: pass

def session_list():
    return [{"id":s["id"],"name":s["name"],"pid":s["proc"].pid} for s in SESSIONS.values() if s["proc"].poll() is None]

async def pump(sid):
    loop=asyncio.get_running_loop();s=SESSIONS[sid];fd=s["master"];q=asyncio.Queue()
    def readable():
        try:
            data=os.read(fd,65536);q.put_nowait(data if data else None)
        except BlockingIOError: pass
        except OSError as e:
            if e.errno==errno.EIO:q.put_nowait(None)
            else: print("[PTY READ]",e)
    loop.add_reader(fd,readable)
    try:
        while True:
            data=await q.get()
            if data is None:break
            chunk=data.decode(errors="replace");s["history"]=(s["history"]+chunk)[-120000:]
            await send({"type":"output","session_id":sid,"data":chunk})
    finally:
        loop.remove_reader(fd);await send({"type":"ended","session_id":sid})

async def create_session(name=None):
    sid=str(uuid.uuid4());master,slave=pty.openpty()
    fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack("HHHH",30,100,0,0))
    env=os.environ.copy();env.update({"TERM":"xterm-256color","COLORTERM":"truecolor"})
    shell=env.get("SHELL","/data/data/com.termux/files/usr/bin/bash")
    def setup_child_tty(): fcntl.ioctl(slave,termios.TIOCSCTTY,0)
    proc=subprocess.Popen([shell,"-l"],stdin=slave,stdout=slave,stderr=slave,close_fds=True,cwd=os.path.expanduser("~"),env=env,start_new_session=True,preexec_fn=setup_child_tty)
    os.close(slave);os.set_blocking(master,False)
    SESSIONS[sid]={"id":sid,"name":name or "Session "+str(len(SESSIONS)+1),"master":master,"proc":proc,"history":"","created":time.time()}
    asyncio.create_task(pump(sid));print("[SESSION]",sid,proc.pid);return sid

async def handle(msg):
    action=msg.get("type");target=msg.get("session_id","");s=SESSIONS.get(target)
    if action=="paired":
        if not SESSIONS: sid=await create_session("Session 1")
        await send({"type":"sessions","items":session_list()})
    elif action=="browser_connected":
        await send({"type":"sessions","items":session_list()})
    elif action=="list":
        await send({"type":"sessions","items":session_list()})
    elif action=="create":
        sid=await create_session();await send({"type":"created","session_id":sid});await send({"type":"sessions","items":session_list()})
    elif action=="attach" and s:
        await send({"type":"replay","session_id":target,"data":s["history"]})
    elif action=="input" and s and s["proc"].poll() is None:
        try: os.write(s["master"],str(msg.get("data","")).encode())
        except OSError as e: print("[PTY WRITE]",e)
    elif action=="resize" and s:
        rows=max(2,min(200,int(msg.get("rows",30))));cols=max(2,min(300,int(msg.get("cols",100))))
        fcntl.ioctl(s["master"],termios.TIOCSWINSZ,struct.pack("HHHH",rows,cols,0,0))
        try:os.kill(s["proc"].pid,28)
        except Exception:pass
    elif action=="close" and s:
        try:s["proc"].terminate();s["proc"].wait(timeout=2)
        except Exception:
            try:s["proc"].kill()
            except Exception:pass
        try:os.close(s["master"])
        except Exception:pass
        SESSIONS.pop(target,None);await send({"type":"closed","session_id":target});await send({"type":"sessions","items":session_list()})

async def main():
    api_register()
    print("\\n================================")
    print(" BARA TERMINAL FULL — TERMUX AGENT")
    print(" PAIRING CODE:",CODE)
    print(" RELAY:",WS_BASE)
    print("================================\\n")
    url=WS_BASE+"/agent?token="+quote(TOKEN)
    while True:
        try:
            async with websockets.connect(url,ping_interval=20,ping_timeout=20,max_size=2**20) as ws:
                global CLIENT
                CLIENT=ws
                async for raw in ws:
                    try:await handle(json.loads(raw))
                    except Exception as e:print("[MESSAGE ERROR]",e)
        except KeyboardInterrupt:break
        except Exception as e:
            CLIENT=None;print("[RELAY DISCONNECTED]",e,"— retry in 3s");await asyncio.sleep(3)

try:asyncio.run(main())
except KeyboardInterrupt:print("BARA AGENT STOPPED")
