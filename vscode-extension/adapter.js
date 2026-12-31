"use strict";
const path = require("node:path");
const {spawn} = require("node:child_process");

function pythonCommand(value, platform = process.platform) {
  if (typeof value === "string" && value.trim()) {
    // Allow an absolute executable path with spaces, but not a command line.
    if (/[\r\n\0]/.test(value)) throw new Error("Invalid Python executable.");
    const command = value.trim();
    if (!path.isAbsolute(command) && /[\s;&|]/.test(command)) throw new Error("Set a Python executable, not a shell command.");
    return command;
  }
  return platform === "win32" ? "py" : "python3";
}

function scanArgs(root, options={}) {
  const result = ["-m", "django_deploylint", "scan", "--root", root];
  for (const item of options.settings || []) {
    if (typeof item !== "string" || !item.trim() || path.isAbsolute(item) || item.includes("\0")) {
      throw new Error("Settings must be project-relative paths.");
    }
    // One option per argument avoids flag injection even for a path starting '-'.
    result.push("--settings=" + item);
  }
  if (options.checkGit === false) result.push("--no-git");
  if (options.trackHistory === true) result.push("--track");
  if (options.report) result.push("--html", "--output", options.report);
  else result.push("--format", "json");
  return result;
}

function safePath(root, label, pathApi = path) {
  if (typeof label !== "string" || !label || label.includes("\0") ||
      pathApi.isAbsolute(label) || /^[A-Za-z]:[\\/]/.test(label)) return null;
  const absolute = pathApi.resolve(root, label);
  const relative = pathApi.relative(pathApi.resolve(root), absolute);
  if (!relative || relative === ".." || relative.startsWith(".." + pathApi.sep) || pathApi.isAbsolute(relative)) return null;
  return absolute;
}

function parseReport(text) {
  const report = JSON.parse(text);
  if (report.schema_version !== 2 || !Array.isArray(report.findings) || typeof report.complete !== "boolean") {
    throw new Error("Unexpected scanner output. Install Django DeployLint v0.3.0 or compatible.");
  }
  return report;
}

function toDiagnosticModel(root, finding) {
  const file = safePath(root, finding.path);
  if (!file || typeof finding.rule !== "string" || !/^DDL\d{3}$/.test(finding.rule) ||
      !["high","medium","low"].includes(finding.severity) || typeof finding.message !== "string") return null;
  const line = Number.isInteger(finding.line) && finding.line > 0 ? finding.line - 1 : 0;
  const prefix = Number.isInteger(finding.line) && finding.line > 0 ? "" : "File-level or assumed-default finding: ";
  return {path:file, line, severity:finding.severity, rule:finding.rule,
    message:prefix + finding.message + (typeof finding.remediation==="string" ? "\nAction: "+finding.remediation :"")};
}

function runScanner(executable, args, {cwd, timeoutMs=120000, spawnImpl=spawn}={}) {
  return new Promise((resolve,reject)=>{
    // The executable runs outside the scanned project, without a shell or a
    // project-defined PYTHONPATH. Workspace Trust is enforced by extension.js.
    const env = {...process.env};
    for(const key of Object.keys(env)) if(["PYTHONPATH","PYTHONSTARTUP","PYTHONHOME"].includes(key.toUpperCase())) delete env[key];
    env.PYTHONIOENCODING="utf-8";
    env.PYTHONUTF8="1";
    const child = spawnImpl(executable,args,{cwd,env,shell:false,windowsHide:true,stdio:["ignore","pipe","pipe"]});
    let out=[], err=[], bytes=0, done=false;
    function finish(error,result) {
      if(done) return; done=true; clearTimeout(timer);
      error ? reject(error) : resolve(result);
    }
    const timer=setTimeout(()=>{child.kill();finish(new Error("DeployLint scan timed out."));},timeoutMs);
    function capture(target,chunk) {
      bytes+=chunk.length;
      if(bytes>8*1024*1024) {child.kill();finish(new Error("Scanner output exceeded 8 MiB."));return;}
      target.push(Buffer.from(chunk));
    }
    child.stdout.on("data",c=>capture(out,c));
    child.stderr.on("data",c=>capture(err,c));
    child.on("error",()=>finish(new Error("Could not start Python. Set the trusted Python executable and install Django DeployLint.")));
    child.on("close",(code)=>finish(null,{code,stdout:Buffer.concat(out).toString("utf8"),stderr:Buffer.concat(err).toString("utf8")}));
  });
}

module.exports = {pythonCommand,scanArgs,safePath,parseReport,toDiagnosticModel,runScanner};
