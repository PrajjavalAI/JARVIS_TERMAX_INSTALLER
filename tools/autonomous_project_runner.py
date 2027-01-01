#!/usr/bin/env python3
"""Bounded autonomous project completion for JARVIS Termux agent.

Commands are selected by the AI but validated against a strict command policy.
No shell=True, no arbitrary shell text, no privilege escalation, and no writes
outside the selected project. Drive publishing uses an already-authorized rclone
remote; OAuth setup is never silently bypassed.
"""
from __future__ import annotations
import hashlib, json, os, pathlib, re, shutil, subprocess, sys, time, zipfile

WORK = pathlib.Path.home()/".jarvis_agent"
REPORT = WORK/"autonomous_report.json"
MAX_FILES = 5
MAX_CYCLES = 8
MAX_COMMANDS = 12
MAX_OUTPUT = 12000
PROTECTED = {"jarvis_final.py","master_bridge.py","self_architect.py","telegram_coding_router.py","coding_agent.py","ai_coding_provider.py",".env","credentials.json","token.json"}
SKIP = {".git",".venv","venv","__pycache__","node_modules",".pytest_cache",".mypy_cache","models",".jarvis_agent"}
SAFE_BINS = {"python","python3","bash","git","pkg","rclone"}
PKG_ALLOW = {"python","python-pip","git","curl","wget","unzip","zip","clang","make","cmake","ffmpeg","openssl","libjpeg-turbo","libxml2","rust","nodejs-lts"}
def emit(s): print("[JARVIS-AUTO]",s,flush=True)
def run(argv, cwd, timeout=900):
    try:
        p = subprocess.run(argv,cwd=str(cwd),text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,shell=False)
        out=p.stdout or ""
        code=p.returncode
    except subprocess.TimeoutExpired as exc:
        out=exc.stdout or ""
        if isinstance(out,bytes): out=out.decode("utf-8","replace")
        out += "\\nTIMEOUT"
        code=124
    except OSError as exc:
        out=str(exc); code=127
    print(out[-MAX_OUTPUT:],flush=True)
    return {"argv":argv,"exit":code,"output":out[-MAX_OUTPUT:]}
def inventory(root):
    files=[]
    for base,dirs,names in os.walk(root):
        dirs[:]=[d for d in dirs if d not in SKIP]
        for n in names:
            p=pathlib.Path(base)/n
            if p.is_symlink() or p.name.startswith(".env") or p.name in PROTECTED or p.name in {".npmrc",".pypirc"} or any(x in p.name.lower() for x in ("secret","credential","token")) or p.suffix.lower() in {".pem",".key",".p12",".pfx"}: continue
            if p.suffix in {".py",".js",".ts",".json",".toml",".yaml",".yml",".md",".sh",".txt"} and p.stat().st_size<90000:
                files.append(p)
                if len(files)>=180: return files
    return files
def context(root):
    # Keep prompts within the 1,024-token mobile Qwen context.
    chunks=[]; budget=650
    for p in inventory(root):
        rel=p.relative_to(root).as_posix()
        if p.name in PROTECTED or p.name.startswith(".env") or p.suffix.lower() in {".pem",".key",".p12",".pfx"} or p.name in {".npmrc",".pypirc"}: continue
        if budget<=0: break
        try: data=p.read_text(encoding="utf-8",errors="replace")[:min(220,budget)]
        except OSError: continue
        if data:
            chunks.append({"path":rel,"content":data})
            budget-=len(data)
        if len(chunks)>=3: break
    return chunks
def safe_target(root, rel):
    q=pathlib.PurePosixPath(rel)
    if q.is_absolute() or ".." in q.parts or not q.parts: raise ValueError("Unsafe relative path")
    p=(root/pathlib.Path(*q.parts)).resolve()
    if root.resolve() not in p.parents or p.name in PROTECTED or p.name.startswith(".env"): raise ValueError("Protected/outside path")
    if p.suffix not in {".py",".js",".ts",".json",".toml",".yaml",".yml",".md",".sh",".txt"}: raise ValueError("Unsupported file type")
    if p.exists() and (not p.is_file() or p.stat().st_size>180000): raise ValueError("Target not a small regular file")
    return p
def validate_command(root, item):
    if not isinstance(item,list) or not item or len(item)>12 or not all(isinstance(x,str) and len(x)<500 for x in item): raise ValueError("Malformed command")
    exe=pathlib.Path(item[0]).name
    if exe not in SAFE_BINS: raise ValueError("Command executable not allowed: "+exe)
    joined=" ".join(item).lower()
    forbidden=(" rm ","rm -","sudo","su ","chmod 777","curl |","wget |","> /","mkfs","dd ","reboot","shutdown","termux-setup-storage")
    if any(x in " "+joined+" " for x in forbidden): raise ValueError("Dangerous command pattern")
    if exe in {"python","python3"}:
        if item[1:]==["-m","compileall","-q","."]: return item
        if item[1:]==["-m","unittest","discover","-s","tests"]: return item
        if item[1:]==["-m","pytest"] or item[1:]==["-m","pytest","tests"]: return item
        if len(item)>=5 and item[1:4]==["-m","pip","install"] and item[4:]==["-r","requirements.txt"]: return item
        if len(item)>=4 and item[1:3]==["-m","py_compile"]:
            for rel in item[3:]:
                p=(root/rel).resolve()
                if root.resolve() not in p.parents or not p.is_file() or p.suffix!=".py": raise ValueError("py_compile target must be a project Python file")
            return item
        raise ValueError("Python command not in test/build allowlist")
    if exe=="bash":
        if len(item)==3 and item[1]=="-n" and pathlib.PurePosixPath(item[2]).suffix==".sh": return item
        raise ValueError("Only bash -n script.sh is allowed")
    if exe=="pkg":
        if len(item)>=4 and item[1:3]==["install","-y"] and all(x in PKG_ALLOW for x in item[3:]): return item
        raise ValueError("Only allowlisted Termux package installation is allowed")
    if exe=="git":
        if len(item)>=2 and item[1] in {"status","rev-parse","log"}: return item
        raise ValueError("Only read-only git inspection is allowed")
    if exe=="rclone":
        if len(item)==2 and item[1]=="listremotes": return item
        raise ValueError("AI cannot choose Drive destinations; uploads use the fixed verified publisher only")
    raise ValueError("Command rejected")
def ai_json(prompt):
    # Configure the known working llama.cpp model before provider module import.
    os.environ.setdefault("JARVIS_LOCAL_QWEN_MODEL", str(pathlib.Path.home()/"JARVIS_CORE/AI_Models/Coding/Qwen2.5-Coder-1.5B-Instruct-Q4_K_M.gguf"))
    os.environ["JARVIS_LOCAL_QWEN_MAX_TOKENS"] = "320"
    from ai_coding_provider import generate_code
    result=generate_code(prompt)
    if result.get("status")!="SUCCESS": raise RuntimeError("AI provider failure: "+str(result.get("errors",[])))
    raw=result["code"].strip()
    if raw.startswith("```"):
        lines=raw.splitlines(); lines=lines[1:-1] if lines[-1].strip()=="```" else lines[1:]; raw="\n".join(lines)
    return json.loads(raw),result
def apply_changes(root, changes):
    if not isinstance(changes,list) or len(changes)>MAX_FILES: raise ValueError("AI change batch exceeds limit")
    prepared=[]; seen=set()
    for x in changes:
        if not isinstance(x,dict) or not isinstance(x.get("path"),str) or not isinstance(x.get("content"),str): raise ValueError("Malformed change")
        p=safe_target(root,x["path"]); rel=p.relative_to(root).as_posix()
        if rel in seen: raise ValueError("Duplicate path")
        seen.add(rel); old=p.read_bytes() if p.exists() else None
        prepared.append((p,rel,old,x["content"].rstrip()+"\n"))
    backups=[]; changed=[]
    try:
        bd=WORK/"backups"; bd.mkdir(parents=True,exist_ok=True)
        for p,rel,old,new in prepared:
            if old is not None:
                b=bd/(p.name+"."+str(time.time_ns())+".bak"); shutil.copy2(p,b); backups.append((p,b))
            p.parent.mkdir(parents=True,exist_ok=True); p.write_text(new,encoding="utf-8"); changed.append(p)
            if p.suffix==".json": json.loads(new)
            if p.suffix==".py": compile(new,str(p),"exec")
        return {"changed":[x[1] for x in prepared],"backups":[str(b) for _,b in backups]}
    except Exception:
        for p in changed:
            pair=next((b for t,b in backups if t==p),None)
            if pair: shutil.copy2(pair,p)
            else: p.unlink(missing_ok=True)
        raise
def package_and_upload(root, report, allow_upload=True):
    out=WORK/"artifacts"; out.mkdir(parents=True,exist_ok=True)
    stamp=time.strftime("%Y%m%d-%H%M%S"); archive=out/(root.name+"-"+stamp+".zip")
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
        for base,dirs,names in os.walk(root):
            dirs[:]=[d for d in dirs if d not in SKIP]
            for n in names:
                p=pathlib.Path(base)/n
                if p.is_file() and not p.name.startswith(".env") and p.name not in {"credentials.json","token.json"}:
                    z.write(p,p.relative_to(root.parent))
    report["artifact"]={"path":str(archive),"bytes":archive.stat().st_size,"sha256":hashlib.sha256(archive.read_bytes()).hexdigest()}
    if not allow_upload:
        report["drive"]={"status":"blocked_until_verified","message":"Final completion and verification checks did not all pass; artifact remains local."}
        return
    remote=os.environ.get("JARVIS_DRIVE_REMOTE","gdrive:JARVIS_PROJECTS").strip()
    if shutil.which("rclone") is None:
        report["drive"]={"status":"rclone_missing","message":"Drive upload not possible until rclone is installed and authorized."}
        return
    rem=run(["rclone","listremotes"],root,60)
    if rem["exit"]!=0 or not any(line.strip()==remote.split(":",1)[0]+":" for line in rem["output"].splitlines()):
        if sys.stdin.isatty():
            emit("Google Drive authorization is not configured. Opening rclone's interactive setup; create a remote named '"+remote.split(":",1)[0]+"' and authorize it in the browser.")
            subprocess.run(["rclone","config"],cwd=str(root),shell=False)
            rem=run(["rclone","listremotes"],root,60)
        if rem["exit"]!=0 or not any(line.strip()==remote.split(":",1)[0]+":" for line in rem["output"].splitlines()):
            report["drive"]={"status":"authorization_required","remote":remote,"message":"Complete the rclone Google Drive authorization wizard once; upload was not claimed."}
            return
    dest=remote.rstrip("/")+"/"+root.name+"/"+archive.name
    copied=run(["rclone","copyto",str(archive),dest],root,1800)
    if copied["exit"]!=0:
        report["drive"]={"status":"upload_failed","result":copied}; return
    checked=run(["rclone","check",str(archive),dest],root,1800)
    report["drive"]={"status":"verified" if checked["exit"]==0 else "verification_failed","destination":dest,"copy":copied,"check":checked}
def complete_offline(root, goal, ai_error):
    """No-model fallback: perform deterministic checks and whitespace-only safe repairs."""
    root=root.resolve(); WORK.mkdir(parents=True,exist_ok=True)
    report={"project":str(root),"goal":goal,"mode":"offline_no_ai","ai_unavailable":str(ai_error),"repairs":[],"checks":[],"started":time.time()}
    backups=[]
    # Only normalize trailing whitespace/newlines in already-valid Python files.
    for p in inventory(root):
        if p.suffix!=".py" or p.name in PROTECTED: continue
        try:
            old=p.read_bytes()
            source=old.decode("utf-8")
            compile(source,str(p),"exec")
            lines=source.splitlines()
            new="\\n".join(line.rstrip() for line in lines).rstrip()+"\\n"
            if new.encode("utf-8")==old: continue
            compile(new,str(p),"exec")
            bd=WORK/"backups"; bd.mkdir(parents=True,exist_ok=True)
            b=bd/(p.name+"."+str(time.time_ns())+".bak")
            shutil.copy2(p,b); p.write_text(new,encoding="utf-8")
            backups.append((p,b)); report["repairs"].append({"path":str(p.relative_to(root)),"kind":"whitespace_and_final_newline_only","backup":str(b)})
        except (UnicodeError,OSError,SyntaxError):
            continue
    py=[p for p in root.rglob("*.py") if not any(part in SKIP for part in p.parts)]
    syntax_errors=[]
    for p in py:
        try: compile(p.read_text(encoding="utf-8"),str(p),"exec")
        except Exception as exc: syntax_errors.append({"file":str(p.relative_to(root)),"error":str(exc)})
    report["checks"].append({"name":"python_compile_scan","files":len(py),"errors":syntax_errors})
    json_errors=[]
    for p in inventory(root):
        if p.suffix==".json":
            try: json.loads(p.read_text(encoding="utf-8"))
            except Exception as exc: json_errors.append({"file":str(p.relative_to(root)),"error":str(exc)})
    report["checks"].append({"name":"json_validation","errors":json_errors})
    if (root/"tests").is_dir():
        result=run([sys.executable,"-m","unittest","discover","-s","tests"],root,1200)
        report["checks"].append({"name":"unittest_discover",**result})
    # Roll back formatting-only edits if they cause syntax or test regressions.
    failed=bool(syntax_errors) or any(x.get("exit",0)!=0 for x in report["checks"] if "exit" in x)
    if failed:
        for p,b in reversed(backups): shutil.copy2(b,p)
        report["repairs_rolled_back"]=True
    report["status"]="offline_checks_completed" if not failed else "offline_checks_failed"
    report["limitation"]="No AI/model: this mode cannot invent new features or infer arbitrary bug fixes. Only deterministic checks and whitespace-only repairs were attempted."
    report["finished"]=time.time()
    REPORT.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    emit("Offline mode completed; no API or Qwen required. Report: "+str(REPORT))
    return report

def complete(root, goal):
    root=root.resolve(); WORK.mkdir(parents=True,exist_ok=True)
    report={"project":str(root),"goal":goal,"cycles":[],"started":time.time()}
    completion_confirmed=False
    for cycle in range(1,MAX_CYCLES+1):
        emit("Planning cycle "+str(cycle)+"/"+str(MAX_CYCLES))
        files=context(root)
        prompt=("You are a concise Termux Android coding agent. Make one small safe improvement per cycle.\n"
          'Return ONLY JSON: {"summary":string,"changes":[{"path":string,"content":string}],"commands":[[string,...]],"done":boolean,"risks":[string]}.\n'
          f"Goal: {goal}\nProject root: {root}\nCycle: {cycle}/{MAX_CYCLES}\n"
          "Rules: change at most 1 file and keep its full content concise; never touch protected files/secrets or delete files. Commands only: compileall, unittest discover, pytest, bash -n, allowlisted pkg install, read-only git. If complete, return empty changes and done=true. Keep summary/risks short.\n"
          "Project files JSON:\n"+json.dumps(files,ensure_ascii=False)[:65000])
        try:
            data,provider=ai_json(prompt)
        except Exception as exc:
            emit("AI unavailable; switching to deterministic offline checks.")
            return complete_offline(root,goal,exc)
        changes=data.get("changes",[]); commands=data.get("commands",[])
        if not isinstance(commands,list) or len(commands)>MAX_COMMANDS: raise ValueError("AI command plan exceeds limit")
        cyclelog={"cycle":cycle,"summary":data.get("summary",""),"risks":data.get("risks",[]),"provider":provider.get("provider"),"changes":None,"commands":[]}
        if changes: cyclelog["changes"]=apply_changes(root,changes)
        for raw in commands:
            argv=validate_command(root,raw)
            result=run(argv,root,1200); cyclelog["commands"].append(result)
            if result["exit"]!=0:
                cyclelog["failure"]=result
                break
        report["cycles"].append(cyclelog)
        if cyclelog.get("failure"):
            emit("Command failed; feeding failure into next repair cycle.")
            goal=goal+"\nLatest command failed; diagnose and repair: "+cyclelog["failure"]["output"][-5000:]
            continue
        if data.get("done") is True and not changes:
            completion_confirmed=True; break
    else: report["status"]="cycle_limit_reached"
    # Final bounded verification: compile Python and run available tests.
    py=list(root.rglob("*.py"))
    py=[p for p in py if not any(part in SKIP for part in p.parts)]
    if py:
        report["final_compile"]=run([sys.executable,"-m","compileall","-q",str(root)],root,1200)
    if (root/"tests").is_dir():
        report["final_tests"]=run([sys.executable,"-m","unittest","discover","-s","tests"],root,1200)
    checks_ok = report.get("final_compile",{}).get("exit",0)==0 and report.get("final_tests",{}).get("exit",0)==0
    verified = completion_confirmed and checks_ok and report.get("status")!="cycle_limit_reached"
    report["status"]="verified" if verified else "incomplete_or_checks_failed"
    package_and_upload(root,report,allow_upload=verified)
    report["finished"]=time.time()
    REPORT.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    emit("Finished. Report: "+str(REPORT))
    return report
