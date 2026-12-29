"""Interactive deployment for Debian amd64. No shell parsing of user data."""
import fcntl
import getpass
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import struct
import subprocess
import sys
import tempfile
import time

IMAGE = "localaudio-sq:1.0"
NAMES = ("localaudio-turn", "localaudio-issuer")
UID = 65534
MARK = "localAudio.sq"
BASE = Path(__file__).resolve().parent


def docker(*args, check=True):
    result = subprocess.run(["docker", *args], stdout=subprocess.PIPE, text=True, check=check)
    return result.stdout.strip()


def settings(path):
    values = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, val = line.partition("=")
            if sep and re.fullmatch("[A-Z_0-9]+", key.strip()):
                values[key.strip()] = val.strip().strip("'\"")
    return values


def discover():
    # STUN binding only. Do not transmit TS identifiers or credentials.
    for host in ("stun.miwifi.com","stun.cloudflare.com"):
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                s.settimeout(2)
                s.connect((host,3478))
                tid = secrets.token_bytes(12)
                cookie = b"\x21\x12\xa4\x42"
                s.send(b"\x00\x01\x00\x00"+cookie+tid)
                buf=s.recv(2048)
                if buf[:2]!=b"\x01\x01" or buf[4:20]!=cookie+tid:
                    continue
                pos=20
                while pos+4<=len(buf):
                    kind,n=struct.unpack_from("!HH",buf,pos)
                    value=buf[pos+4:pos+4+n]
                    pos+=4+((n+3)&~3)
                    if kind in (1,32) and len(value)==8 and value[1]==1:
                        raw=value[4:]
                        if kind==32:
                            raw=bytes(a^b for a,b in zip(raw,cookie))
                        ip=ipaddress.IPv4Address(raw)
                        if ip.is_global and not ip.is_multicast:
                            return str(ip)
        except OSError:
            continue
    raise ValueError("无法确认公网 IP。请指定 TURN_PUBLIC_IP 后再运行安装脚本。")


def put(path, data):
    if path.is_symlink():
        raise ValueError("拒绝使用符号链接")
    tmp=path.with_name(path.name+"."+secrets.token_hex(8))
    with tmp.open("x", encoding="utf8") as out:
        out.write(data)
    os.chown(tmp,UID,UID)
    tmp.chmod(0o400)
    tmp.replace(path)


def directory(path):
    if path.is_symlink():
        raise ValueError("拒绝使用符号链接")
    path.mkdir(exist_ok=True)
    os.chown(path,UID,UID)
    path.chmod(0o700)


def ask(previous, env):
    def prompt(label, key, default=""):
        default = previous.get(key,default)
        return input(f"{label} [{default}]：").strip() or str(default)
    print("请输入 TS 的原始 ServerQuery 信息。异机请使用可信专网或 SSH 隧道，原始 SQ 无传输加密。")
    host=prompt("SQ 地址","host","127.0.0.1").strip("[]")
    port=int(prompt("SQ 端口","port",10011))
    user=prompt("SQ 用户名","user",env.get("TS_QUERY_USER",""))
    label="SQ 密码"+("（回车保留）" if previous else "")+"："
    password=(getpass.getpass(label) if sys.stdin.isatty() else input(label)) or previous.get("password","")
    if (not 0<port<65536 or not re.fullmatch("[a-zA-Z0-9:.%-]+",host)
            or any(not x or len(x)>512 or any(ord(c)<32 for c in x) for x in [user,password])):
        raise ValueError("SQ 信息无效")
    sid=int(os.environ.get("TS_SERVER_ID",env.get("TS_SERVER_ID",previous.get("sid",0))))
    return dict(host=host,port=port,user=user,password=password,sid=sid)


def ipv4(env):
    local=os.environ.get("TURN_RELAY_IP") or env.get("TURN_RELAY_IP")
    if not local:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1",9))
            local=s.getsockname()[0]
    local=str(ipaddress.IPv4Address(local))
    public=os.environ.get("TURN_PUBLIC_IP") or env.get("TURN_PUBLIC_IP")
    if not public or public.startswith("REPLACE"):
        public=local if ipaddress.ip_address(local).is_global else discover()
    ip=ipaddress.IPv4Address(public)
    if not ip.is_global and str(ip)!=local:
        raise ValueError("内网模式只能指定本机网卡 IP")
    return local,str(ip),"0" if ip.is_global else "1"


def deploy(root, stage):
    old=settings(root/".env")
    old.update(settings(root/"relay.env"))
    if old.get("TURN_AUTH_MODE","static")!="static" or old.get("TURN_PORT","21113")!="21113":
        raise ValueError("仅支持迁移原 21113 固定账号模式，现有服务未改动")
    if old.get("TURN_TLS_ENABLE","0")!="0" or old.get("TURN_IP_MODE","ipv4")!="ipv4":
        raise ValueError("检测到自定义 TLS 或 IPv6 部署，请保留原服务，避免覆盖")
    current=root/"sq-current"
    if current.exists():
        if not current.is_dir() or current.is_symlink():
            raise ValueError("无效部署目录")
        old.update(settings(current/"relay.env"))
    legacy=current/"turn-password" if current.exists() else root/"secrets/turn-password"
    if not current.exists() and old.get("TURN_PASSWORD_FILE"):
        location=old["TURN_PASSWORD_FILE"]
        if not re.fullmatch(r"/run/secrets/[a-zA-Z0-9_.-]+",location):
            raise ValueError("请检查原 TURN_PASSWORD_FILE 所在目录")
        legacy=root/"secrets"/Path(location).name
    if legacy.is_symlink():
        raise ValueError("旧版凭据不支持符号链接")
    query=current/"issuer/query.json"
    previous=json.loads(query.read_bytes()) if query.exists() else {}
    if not previous and current.exists():
        raise ValueError("旧版 SQ 配置缺失，请先检查备份")
    options=ask(previous,old)
    local,public,lan=ipv4(old)
    realm=old.get("TURN_REALM","localaudio.local")
    username=old.get("TURN_USERNAME","localaudio")
    if not re.fullmatch("[A-Za-z0-9.-]{1,127}",realm) or not re.fullmatch("[A-Za-z0-9._-]{1,64}",username):
        raise ValueError("旧版 realm 或账号无效")
    secret=legacy.read_text().rstrip("\r\n") if legacy.exists() else old.get("TURN_PASSWORD")
    if not secret and (current.exists() or (root/".env").exists()):
        raise ValueError("已有配置缺少旧版密码，停止以避免覆盖")
    master=(current/"issuer/master" if current.exists() else root/"enrollment-secrets/master")
    if not master.exists() and ((root/"accounts/turndb").exists() or current.exists()):
        raise ValueError("缺少原 master，请先恢复备份")
    config=dict(TURN_AUTH_MODE="static",TURN_USERNAME=username,TURN_REALM=realm,TURN_PUBLIC_IP=public,
                TURN_RELAY_IP=local,TURN_LAN_ONLY=lan,TURN_PORT="21113",TURN_ENROLL="1",
                TURN_PASSWORD_FILE="/run/turn-password")
    for k in ("TURN_MIN_PORT","TURN_MAX_PORT","TURN_USER_QUOTA","TURN_TOTAL_QUOTA","TURN_MAX_BPS","TURN_BPS_CAPACITY","TURN_CPU_LIMIT"):
        if k in old:
            config[k]=old[k]
    issuer=stage/"issuer"
    directory(issuer)
    put(stage/"turn-password",secret or secrets.token_hex(32))
    put(issuer/"master",master.read_text() if master.exists() else secrets.token_hex(32))
    put(issuer/"query.json",json.dumps(options))
    (stage/"relay.env").write_text("".join(f"{k}={v}\n" for k,v in config.items()))
    accounts=root/"accounts"
    directory(accounts)
    print("正在载入本地镜像并验证配置…",flush=True)
    docker("load","-i",str(BASE/"image.tar.gz"))
    common=["--network","host","--read-only","--cap-drop=ALL","--security-opt=no-new-privileges",
            "--user","65534:65534","--tmpfs","/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777",
            "-v",str(accounts)+":/data","--pids-limit","160"]
    def run(folder,index,*cmd):
        extra=["--rm"] if cmd else ["--detach","--restart=unless-stopped","--name",NAMES[index],
             "--label",MARK+"="+str(root),"--log-opt","max-size=5m","--log-opt","max-file=2"]
        if index:
            extra+=["--memory=128m","-v",str(folder/"issuer")+":/issuer:ro","-e","TURN_REALM="+realm,
                    "-e","SQ_HEALTH=/tmp/sq-live","--entrypoint","/usr/bin/python3"]
            args=["-IB","/issuer.py"]
        else:
            extra+=["--memory=512m","--env-file",str(folder/"relay.env"),
                    "-v",str(folder/"turn-password")+":/run/turn-password:ro"]
            args=[]
        return docker("run",*common,*extra,IMAGE,*args,*cmd)
    answer=run(stage,1,"check")
    found=re.fullmatch(r"SQ_OK ([0-9]+)",answer)
    if not found:
        raise ValueError("无法选择 TS 服务器")
    options["sid"]=int(found[1])
    put(issuer/"query.json",json.dumps(options))
    run(stage,0,"--validate-only")
    print(f"SQ 登录成功，虚拟服务器 ID {options['sid']}。正在启动服务…",flush=True)
    containers=docker("ps","-a","--format","{{.Names}}").splitlines()
    to_stop=[]
    for name in containers:
        if name not in NAMES and not re.search(r"[-_](turn|issuer)[-_]1$",name):
            continue
        labels=json.loads(docker("inspect","--format","{{json .Config.Labels}}",name)) or {}
        owner=labels.get(MARK) if name in NAMES else labels.get("com.docker.compose.project.working_dir")
        if name not in NAMES and (owner!=str(root) or labels.get("com.docker.compose.service") not in {"turn","issuer"}):
            continue
        if owner!=str(root):
            raise ValueError("发现其他目录的服务，请指定其原部署目录，未停止该服务")
        to_stop.append(name)
    stamp=secrets.token_hex(5)
    backup=root/("sq-backup-"+stamp)
    stopped=[]
    started=[]
    moved=False
    try:
        for name in to_stop:
            running=docker("inspect","-f","{{.State.Running}}",name)=="true"
            if running:
                docker("stop","-t","5",name)
            stopped.append((name,running))
            docker("rename",name,name+"-"+stamp)
        if current.exists():
            current.rename(backup)
        stage.rename(current)
        moved=True
        for i in (1,0):
            started.append(NAMES[i])
            run(current,i)
        for _ in range(15):
            ok=docker("exec",NAMES[1],"python3","-c","import os,time;print(int(os.path.isfile('/tmp/sq-live') and time.time()-os.stat('/tmp/sq-live').st_mtime<30))",check=False)
            if ok=="1":
                docker("exec",NAMES[0],"/opt/ts3-relay/healthcheck.sh")
                break
            time.sleep(1)
        else:
            raise ValueError("SQ 连接未就绪")
    except BaseException:
        for name in started:
            if docker("inspect","-f",'{{index .Config.Labels "localAudio.sq"}}',name,check=False)==str(root):
                docker("rm","-f",name,check=False)
        if moved:
            current.rename(stage)
        if backup.exists():
            backup.rename(current)
        for name,running in stopped:
            docker("rename",name+"-"+stamp,name,check=False)
            if running:
                docker("start",name,check=False)
        raise
    for name,_ in stopped:
        docker("rm",name+"-"+stamp,check=False)
    print("部署完成，SQ 在线，TURN 21113 UDP/TCP 就绪。请保留 sq-current 和 accounts。")
    print("请放行 UDP 中继范围",config.get("TURN_MIN_PORT",49160),"-",config.get("TURN_MAX_PORT",49200))


if __name__=="__main__":
    os.umask(0o077)
    try:
        root=Path(sys.argv[1] if len(sys.argv)>1 else "/opt/localaudio-sq").resolve()
        if root==Path("/") or ":" in str(root):
            raise ValueError("无效部署目录")
        root.mkdir(mode=0o700,parents=True,exist_ok=True)
        with (root/".sq.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with tempfile.TemporaryDirectory(dir=root,prefix=".sq-stage-") as tmp:
                deploy(root,Path(tmp))
    except subprocess.CalledProcessError:
        sys.exit("部署未完成，请检查以上 Docker 或 SQ 错误。")
    except (OSError,ValueError,EOFError) as e:
        sys.exit("部署未完成："+str(e))

