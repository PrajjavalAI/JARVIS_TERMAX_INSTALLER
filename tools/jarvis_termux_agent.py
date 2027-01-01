#!/usr/bin/env python3
"""JARVIS Termux project agent: validate ZIPs, inspect projects, stage safe AI edits."""
from __future__ import annotations
import argparse, difflib, hashlib, json, os, pathlib, shutil, subprocess, sys, time, zipfile
HOME=pathlib.Path.home(); PROJECT=HOME/"JARVIS_CORE"; DOWNLOADS=HOME/"storage"/"downloads"; WORK=HOME/".jarvis_agent"; REPORT=WORK/"last_report.json"
MAX_UNPACK=3*1024**3
PROTECTED={"jarvis_final.py","master_bridge.py","self_architect.py","telegram_coding_router.py","coding_agent.py","ai_coding_provider.py",".env","credentials.json","token.json"}
SKIP_DIRS={".git",".venv","venv","__pycache__","node_modules",".pytest_cache",".mypy_cache","models",".jarvis_agent"}
def log(s): print("[JARVIS-AGENT]",s,flush=True)
def run(cmd,cwd=None,timeout=600):
 try:
  p=subprocess.run(cmd,cwd=str(cwd) if cwd else None,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,shell=False)
  out=p.stdout or ""; print(out[-8000:],flush=True); return p.returncode,out[-12000:]
 except subprocess.TimeoutExpired as e:
  out=e.stdout or ""; out=out.decode("utf-8","replace") if isinstance(out,bytes) else out
  return 124,out[-5000:]+"\nTIMEOUT"
def safe_extract(archive,destination):
 destination=pathlib.Path(destination).resolve(); total=0
 for item in archive.infolist():
  name=pathlib.PurePosixPath(item.filename); mode=item.external_attr>>16; total+=item.file_size
  if name.is_absolute() or ".." in name.parts or mode&0o170000==0o120000 or total>MAX_UNPACK: raise RuntimeError("Unsafe ZIP entry: "+item.filename)
  target=(destination/pathlib.Path(*name.parts)).resolve()
  if target!=destination and destination not in target.parents: raise RuntimeError("ZIP path escaped destination")
 base=destination.parent
 while not base.exists() and base!=base.parent: base=base.parent
 free=shutil.disk_usage(base).free
 if free < total + 256*1024**2: raise RuntimeError("Insufficient free storage for safe ZIP extraction; need "+str(round((total+256*1024**2)/1024**3,2))+" GB including safety margin")
 destination.mkdir(parents=True,exist_ok=True); archive.extractall(destination)
def choose_target(root,relative):
 root=pathlib.Path(root).resolve(); rel=pathlib.PurePosixPath(relative)
 if rel.is_absolute() or ".." in rel.parts: raise RuntimeError("Target path must be relative")
 target=(root/pathlib.Path(*rel.parts)).resolve()
 if target==root or root not in target.parents: raise RuntimeError("Target outside project")
 if target.name in PROTECTED or target.name.startswith(".env"): raise RuntimeError("Protected file: "+target.name)
 if target.suffix not in (".py",".js",".ts",".md",".json",".yaml",".yml"): raise RuntimeError("Unsupported target type")
 if target.exists() and (not target.is_file() or target.stat().st_size>180000): raise RuntimeError("Target is not a small regular file")
 return target
def scan_project(root):
 files=[]; tests=[]; markers=[]
 for name in ("pyproject.toml","setup.py","package.json","Cargo.toml","go.mod","requirements.txt","Pipfile","Gemfile"):
  if (root/name).is_file(): markers.append(name)
 for current,dirs,names in os.walk(root):
  dirs[:]=[d for d in dirs if d not in SKIP_DIRS]
  for name in names:
   p=pathlib.Path(current)/name
   if p.suffix not in (".py",".js",".ts",".json",".toml",".yaml",".yml",".md",".sh"): continue
   rel=str(p.relative_to(root)); files.append(rel)
   if name.startswith("test_") or name.endswith(("_tests.py",".test.js",".spec.js")): tests.append(rel)
   if len(files)>=2500: break
  if len(files)>=2500: break
 return {"root":str(root),"source_config_files":len(files),"test_files":len(tests),"project_markers":markers,"files":files[:300],"tests":tests[:200],"truncated":len(files)>=2500}
def install_deployment_zip():
 candidates=sorted(DOWNLOADS.glob("JARVIS_TERMUX_READY*.zip")) if DOWNLOADS.is_dir() else []
 if not candidates: return {"status":"not_found"}
 bundle=candidates[-1]; dest=HOME/"JARVIS_INSTALL"; log("Validating "+bundle.name)
 with zipfile.ZipFile(bundle) as z:
  bad=z.testzip()
  if bad: raise RuntimeError("ZIP CRC failure: "+bad)
  safe_extract(z,dest)
 # psutil upstream does not support Android; remove this optional dependency from the staged Termux requirements.
 for req in dest.rglob("requirements-termux.txt"):
  lines=req.read_text(encoding="utf-8",errors="replace").splitlines()
  kept=[line for line in lines if not line.strip().lower().split("=",1)[0].split("<",1)[0].split(">",1)[0].split("[",1)[0].strip().replace("_","-")=="psutil"]
  if len(kept)!=len(lines):
   req.write_text("\n".join(kept)+"\n",encoding="utf-8")
   log("Skipped unsupported optional dependency: psutil (Android)")
 installers=list(dest.rglob("install_termux.sh"))
 if not installers: raise RuntimeError("Known deployment installer missing")
 rc,out=run(["bash",str(installers[0])],installers[0].parent,1800)
 return {"status":"pass" if rc==0 else "failed","exit":rc,"log_tail":out[-5000:]}
def import_project_zip(path):
 src=pathlib.Path(path).expanduser().resolve()
 if not src.is_file() or src.suffix.lower()!=".zip": raise RuntimeError("Project ZIP not found")
 dest=WORK/"imports"/(src.stem+"_"+str(time.time_ns()))
 with zipfile.ZipFile(src) as z:
  if z.testzip(): raise RuntimeError("Project ZIP CRC failure")
  safe_extract(z,dest)
 children=list(dest.iterdir())
 if len(children)==1 and children[0].is_dir(): return children[0]
 return dest
def load_env(root):
 f=pathlib.Path(root)/".env"
 if not f.is_file(): return
 for line in f.read_text(encoding="utf-8",errors="ignore").splitlines():
  line=line.strip()
  if line and not line.startswith("#") and "=" in line:
   k,v=line.split("=",1); os.environ.setdefault(k.strip(),v.strip().strip("'"+'"'))
def generate_file(root,task,relative):
 target=choose_target(root,relative); old=target.read_text(encoding="utf-8",errors="replace") if target.exists() else ""
 load_env(root); sys.path.insert(0,str(pathlib.Path(root).resolve()))
 from ai_coding_provider import generate_code
 prompt=f"""You are JARVIS, a careful software engineer. Return ONLY complete target file contents, no markdown or explanation.
Task: {task}
Target: {relative}
Current file:
<current_file>
{old[:14000]}
</current_file>
Make the smallest complete change. Preserve public APIs and unrelated behaviour. Never add shell execution, deletion, credential access, secrets, or edits to other files. Do not claim tests were run. If unsafe or impossible, return CANNOT_COMPLETE: with a short reason."""
 result=generate_code(prompt)
 if result.get("status")!="SUCCESS": raise RuntimeError("AI providers failed: "+"; ".join(result.get("errors",[])))
 code=result["code"].strip(); fence=chr(96)*3
 if code.startswith(fence):
  lines=code.splitlines()
  if lines and lines[0].startswith(fence): lines=lines[1:]
  if lines and lines[-1].strip()==fence: lines=lines[:-1]
  code="\n".join(lines).strip()
 if not code or code.startswith("CANNOT_COMPLETE:"): raise RuntimeError(code or "AI returned empty output")
 return target,old,code+"\n",result
def stage_review_apply(root,task,relative):
 target=choose_target(root,relative)
 existed=target.exists()
 baseline=target.read_bytes() if existed else None
 backup=None
 if existed:
  bd=WORK/"backups"; bd.mkdir(parents=True,exist_ok=True)
  backup=bd/(target.name+"."+str(time.time_ns())+".bak")
  shutil.copy2(target,backup)
 feedback=""
 for attempt in range(1,4):
  request=task
  if feedback: request += "\n\nPREVIOUS TEST FAILURE (repair this; preserve the original task):\n"+feedback[:7000]
  target,old,new,provider=generate_file(root,request,relative)
  staged_dir=WORK/"staged"; staged_dir.mkdir(parents=True,exist_ok=True)
  staged=staged_dir/(str(pathlib.Path(relative).as_posix()).replace("/","__")+".proposed")
  staged.write_text(new,encoding="utf-8")
  diff="".join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile="current/"+relative,tofile="proposed/"+relative))
  print("\n===== PROPOSED DIFF / ATTEMPT "+str(attempt)+" OF 3 =====\n"+diff[:16000],flush=True)
  log("AI: "+str(provider.get("provider"))+" / "+str(provider.get("model")))
  if input("Apply this exact change? Type APPLY: ").strip()!="APPLY":
   return {"status":"cancelled","target":relative,"backup":str(backup) if backup else None}
  if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest()!=hashlib.sha256(old.encode()).hexdigest():
   raise RuntimeError("Target changed during review")
  target.parent.mkdir(parents=True,exist_ok=True)
  target.write_text(new,encoding="utf-8")
  checks=[]
  if target.suffix==".py":
   rc,out=run([sys.executable,"-m","py_compile",str(target)],root,120)
   checks.append({"name":"target_syntax","exit":rc,"output":out[-3000:]})
  if target.suffix==".json":
   try:
    json.loads(target.read_text(encoding="utf-8")); checks.append({"name":"json_parse","exit":0,"output":"valid JSON"})
   except Exception as exc: checks.append({"name":"json_parse","exit":1,"output":str(exc)})
  if target.suffix==".sh":
   rc,out=run(["bash","-n",str(target)],root,120); checks.append({"name":"shell_syntax","exit":rc,"output":out[-3000:]})
  if (pathlib.Path(root)/"tests").is_dir():
   rc,out=run([sys.executable,"-m","unittest","discover","-s","tests"],root,600)
   checks.append({"name":"unittest_discover","exit":rc,"output":out[-4000:]})
  failed=[item for item in checks if item["exit"]!=0]
  if not failed:
   status="applied_and_checked" if checks else "applied_no_test_runner"
   return {"status":status,"target":relative,"backup":str(backup) if backup else None,"attempts":attempt,"checks":checks}
  if backup: shutil.copy2(backup,target)
  else: target.unlink(missing_ok=True)
  feedback="\n".join(item["name"]+":\n"+item["output"] for item in failed)
  log("Validation failed; original file restored. Preparing AI repair attempt "+str(attempt+1)+"/3.")
 return {"status":"rolled_back_after_3_failed_attempts","target":relative,"backup":str(backup) if backup else None,"last_failure":feedback[-5000:]}

def generate_multi_changes(root, task):
 load_project_env(root)
 sys.path.insert(0,str(pathlib.Path(root).resolve()))
 from ai_coding_provider import generate_code
 prompt=f"""Return ONLY valid JSON with shape {{"changes":[{{"path":"relative/existing_file.py","content":"complete file source"}}]}}.
Task: {task}
Generate at most 3 coordinated file changes. Only modify existing project files. Preserve APIs. Never touch protected files, credentials, .env, models, binary files or generated caches. No shell commands or destructive actions. Include complete contents for every changed file. If impossible, return {{"error":"reason"}}."""
 result=generate_code(prompt)
 if result.get("status")!="SUCCESS": raise RuntimeError("AI providers failed: "+"; ".join(result.get("errors",[])))
 raw=result["code"].strip(); fence=chr(96)*3
 if raw.startswith(fence):
  lines=raw.splitlines()
  if lines and lines[0].startswith(fence): lines=lines[1:]
  if lines and lines[-1].strip()==fence: lines=lines[:-1]
  raw="\n".join(lines).strip()
 data=json.loads(raw)
 changes=data.get("changes")
 if not isinstance(changes,list) or not changes or len(changes)>3: raise RuntimeError(data.get("error","AI must return 1-3 file changes"))
 prepared=[]; seen=set()
 for item in changes:
  if not isinstance(item,dict) or not isinstance(item.get("path"),str) or not isinstance(item.get("content"),str): raise RuntimeError("Invalid AI change entry")
  target=choose_target(root,item["path"]); rel=str(pathlib.PurePosixPath(item["path"]))
  if rel in seen: raise RuntimeError("Duplicate target: "+rel)
  seen.add(rel)
  if not target.is_file(): raise RuntimeError("Multi-file mode only edits existing files: "+rel)
  old=target.read_text(encoding="utf-8",errors="replace"); new=item["content"].rstrip()+"\n"
  prepared.append((target,rel,old,new))
 return prepared,result

def stage_multi_review_apply(root,task):
 prepared,provider=generate_multi_changes(root,task)
 stage=WORK/"staged"; stage.mkdir(parents=True,exist_ok=True)
 for target,rel,old,new in prepared:
  (stage/(str(pathlib.Path(rel).as_posix()).replace("/","__")+".proposed")).write_text(new,encoding="utf-8")
  diff="".join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile="current/"+rel,tofile="proposed/"+rel))
  print("\n"+diff[:10000],flush=True)
 log("AI: "+str(provider.get("provider"))+" / "+str(provider.get("model")))
 log("Prepared "+str(len(prepared))+" coordinated file changes; proposals staged.")
 if input("Apply ALL changes as one reviewed batch? Type APPLY: ").strip()!="APPLY": return {"status":"cancelled","files":[x[1] for x in prepared]}
 backups=[]; checks=[]
 try:
  for target,rel,old,new in prepared:
   if hashlib.sha256(target.read_bytes()).hexdigest()!=hashlib.sha256(old.encode()).hexdigest(): raise RuntimeError("Target changed during review: "+rel)
   bd=WORK/"backups"; bd.mkdir(parents=True,exist_ok=True)
   backup=bd/(target.name+"."+str(time.time_ns())+".bak"); shutil.copy2(target,backup); backups.append((target,backup))
  for target,rel,old,new in prepared: target.write_text(new,encoding="utf-8")
  for target,rel,old,new in prepared:
   if target.suffix==".py":
    rc,out=run([sys.executable,"-m","py_compile",str(target)],root,120); checks.append({"name":"syntax:"+rel,"exit":rc,"output":out[-2000:]})
  if (pathlib.Path(root)/"tests").is_dir():
   rc,out=run([sys.executable,"-m","unittest","discover","-s","tests"],root,600); checks.append({"name":"unittest_discover","exit":rc,"output":out[-4000:]})
  if any(x["exit"] for x in checks): raise RuntimeError("Validation failed; restoring complete batch")
 except Exception:
  for target,backup in reversed(backups): shutil.copy2(backup,target)
  raise
 status="applied_and_checked" if checks else "applied_no_test_runner"
 return {"status":status,"files":[x[1] for x in prepared],"backups":[str(x[1]) for x in backups],"checks":checks}

def main():
 ap=argparse.ArgumentParser(description="JARVIS Termux autonomous project agent")
 ap.add_argument("--skip-install",action="store_true"); ap.add_argument("--project-zip"); ap.add_argument("--task"); ap.add_argument("--file"); ap.add_argument("--multi-task"); ap.add_argument("--autonomous",action="store_true"); args=ap.parse_args()
 WORK.mkdir(parents=True,exist_ok=True); report={"started":time.time(),"steps":[]}
 if not args.skip_install:
  try: report["steps"].append({"deployment_install":install_deployment_zip()})
  except Exception as e: report["steps"].append({"deployment_install":"failed","error":str(e)})
 root=PROJECT
 if not args.project_zip and sys.stdin.isatty() and DOWNLOADS.is_dir():
  choices=[p for p in sorted(DOWNLOADS.glob("*.zip")) if not p.name.startswith("JARVIS_TERMUX_READY")]
  if choices:
   log("Project ZIPs found: "+", ".join(p.name for p in choices[:12]))
   selected=input("Project ZIP to inspect (filename or full path; Enter to skip): ").strip()
   if selected:
    candidate=pathlib.Path(selected).expanduser()
    if not candidate.is_absolute(): candidate=DOWNLOADS/candidate
    args.project_zip=str(candidate)
 if args.project_zip:
  try: root=import_project_zip(args.project_zip); report["steps"].append({"project_zip":"staged","path":str(root)})
  except Exception as e: report["steps"].append({"project_zip":"failed","error":str(e)}); root=None
 if root and root.is_dir():
  report["scan"]=scan_project(root); log("Scanned "+str(report["scan"]["source_config_files"])+" files; tests: "+str(report["scan"]["test_files"]))
  if args.autonomous or (sys.stdin.isatty() and input("\\nRun autonomous project completion (AI plans and runs safe Termux commands)? [Y/n]: ").strip().lower() in {"y","yes",""}):
   goal=args.task or "Complete the supplied JARVIS_CORE project autonomously on Android Termux. Preserve completed Blueprint features; inspect and integrate missing essential components; run safe Termux commands and focused tests; fix errors in bounded cycles; verify Telegram, offline Hindi voice, local Qwen, ADB/APB and Google Drive; never overwrite credentials, models, databases or protected files; back up every change; upload only verified final output; report actual PASS, FAIL and remaining tasks without fabricating results."
   if goal:
    load_env(PROJECT); load_env(root)
    sys.path.insert(0,str(PROJECT)); sys.path.insert(0,str(WORK))
    try:
     from autonomous_project_runner import complete
     report["steps"].append({"autonomous_project":complete(root,goal)})
    except Exception as e:
     log("Autonomous workflow failed: "+repr(e)); report["steps"].append({"autonomous_project":"failed","error":repr(e)})
   else: log("No project goal supplied; skipping autonomous mode.")
  elif args.multi_task:
   report["steps"].append({"multi_coding":stage_multi_review_apply(root,args.multi_task)})
  elif args.task:
   if not args.file: raise RuntimeError("--task requires --file")
   report["steps"].append({"coding":stage_review_apply(root,args.task,args.file)})
  elif sys.stdin.isatty():
   log("Coding agent ready. Blank task exits.")
   while True:
    task=input("\nTask: ").strip()
    if not task: break
    multi=input("Coordinated multi-file task? (y/N): ").strip().lower()
    try:
     if multi=="y": report["steps"].append({"multi_coding":stage_multi_review_apply(root,task)})
     else:
      rel=input("Target file (relative path): ").strip()
      report["steps"].append({"coding":stage_review_apply(root,task,rel)})
    except Exception as e: log("Task failed: "+str(e)); report["steps"].append({"coding":"failed","error":str(e)})
 else: report["steps"].append({"project_scan":"project_not_found"})
 report["finished"]=time.time(); REPORT.write_text(json.dumps(report,indent=2),encoding="utf-8"); log("Report: "+str(REPORT))
 return 0
if __name__=="__main__":
 try: sys.exit(main())
 except KeyboardInterrupt: log("Cancelled"); sys.exit(130)
 except Exception as e: log("FATAL: "+repr(e)); sys.exit(2)
