"use strict";
const test=require("node:test"), assert=require("node:assert/strict"), path=require("node:path");
const {EventEmitter}=require("node:events");
const {pythonCommand,scanArgs,safePath,parseReport,toDiagnosticModel,runScanner}=require("../adapter");

test("launcher defaults and command line rejection",()=>{
  assert.equal(pythonCommand("", "win32"),"py");
  assert.equal(pythonCommand("", "linux"),"python3");
  assert.throws(()=>pythonCommand("python; bad"));
  assert.throws(()=>pythonCommand("python\n"));
});
test("args never use a shell and include the root",()=>{
  assert.deepEqual(scanArgs("/a b",{settings:["config/prod.py"],checkGit:false}),
    ["-m","django_deploylint","scan","--root","/a b","--settings=config/prod.py","--no-git","--format","json"]);
  assert.deepEqual(scanArgs("/root",{report:"/a b/report.html"}).slice(-3),["--html","--output","/a b/report.html"]);
  assert.throws(()=>scanArgs("/root",{settings:["/outside.py"]}));
  assert.ok(scanArgs("/root",{trackHistory:true}).includes("--track"));
  assert.ok(!scanArgs("/root").includes("--track"));
});
test("path guard rejects escape and absolute paths on POSIX and Windows",()=>{
  assert.equal(safePath("/root","../outside.py",path.posix),null);
  assert.equal(safePath("/root","/etc/file",path.posix),null);
  assert.equal(safePath("/root","config/settings.py",path.posix),"/root/config/settings.py");
  assert.equal(safePath("C:\\repo","..\\other.py",path.win32),null);
  assert.equal(safePath("C:\\repo","D:\\other.py",path.win32),null);
  assert.equal(safePath("C:\\repo","config/settings.py",path.win32),"C:\\repo\\config\\settings.py");
});
test("report schema and line diagnostics",()=>{
  assert.throws(()=>parseReport('{"schema_version":1}'));
  assert.equal(parseReport('{"schema_version":2,"findings":[],"complete":true}').complete,true);
  const f={path:"settings.py",line:29,rule:"DDL001",severity:"high",message:"Debug",remediation:"Disable"};
  const d=toDiagnosticModel(path.resolve("workspace"),f);
  assert.equal(d.line,28);
  assert.equal(d.severity,"high");
  assert.match(d.message,/Action: Disable/);
  assert.match(toDiagnosticModel(path.resolve("workspace"),{...f,line:null}).message,/File-level/);
  assert.equal(toDiagnosticModel(path.resolve("workspace"),{...f,path:"../outside.py"}),null);
});
test("process spawn is argument-array, outside root, and tolerates finding exit code",async()=>{
  let call;
  const spawnImpl=(command,args,options)=>{
    call={command,args,options};
    const p=new EventEmitter();p.stdout=new EventEmitter();p.stderr=new EventEmitter();p.kill=()=>{};
    process.nextTick(()=>{p.stdout.emit("data",Buffer.from('{"ok":true}'));p.emit("close",1);});
    return p;
  };
  const result=await runScanner("python3",["-m","django_deploylint"],{cwd:"/extension",spawnImpl});
  assert.equal(result.code,1);
  assert.equal(result.stdout,'{"ok":true}');
  assert.equal(call.options.shell,false);
  assert.equal(call.options.cwd,"/extension");
  assert.equal(call.options.env.PYTHONPATH,undefined);
});
