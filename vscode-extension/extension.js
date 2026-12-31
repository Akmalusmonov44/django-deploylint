"use strict";
const vscode = require("vscode");
const path = require("node:path");
const crypto = require("node:crypto");
const {pythonCommand,scanArgs,parseReport,toDiagnosticModel,runScanner} = require("./adapter");

function activate(context) {
  const collection = vscode.languages.createDiagnosticCollection("Django DeployLint");
  const output = vscode.window.createOutputChannel("Django DeployLint");
  context.subscriptions.push(collection,output);
  let busy = false;

  async function rootFolder() {
    if (!vscode.workspace.isTrusted) {
      vscode.window.showWarningMessage("Django DeployLint only scans trusted workspaces.");
      return;
    }
    const folders=(vscode.workspace.workspaceFolders || []).filter(f=>f.uri.scheme==="file");
    if(!folders.length) {vscode.window.showInformationMessage("Open a local Django project folder first.");return;}
    if(folders.length===1)return folders[0];
    const picked=await vscode.window.showQuickPick(folders.map(f=>({label:f.name,description:f.uri.fsPath,folder:f})),{placeHolder:"Select a Django project"});
    return picked && picked.folder;
  }

  async function scan(openReport) {
    if(busy){vscode.window.showInformationMessage("A DeployLint scan is already running.");return;}
    const folder=await rootFolder();
    if(!folder)return;
    busy=true;
    try {
      const cfg=vscode.workspace.getConfiguration("deploylint",folder.uri);
      const root=folder.uri.fsPath, executable=pythonCommand(cfg.get("pythonExecutable",""));
      const options={settings:cfg.get("settingsFiles",[]),checkGit:cfg.get("checkGit",true),trackHistory:cfg.get("trackHistory",false)};
      // Store reports outside the scanned workspace, using a unique path.
      if(openReport) {
        await vscode.workspace.fs.createDirectory(context.globalStorageUri);
        options.report=path.join(context.globalStorageUri.fsPath,"deploylint-"+crypto.randomUUID()+".html");
      }
      const result=await vscode.window.withProgress({
        location:vscode.ProgressLocation.Notification,title:"Django DeployLint: reviewing source",cancellable:false},
        ()=>runScanner(executable,scanArgs(root,options),{cwd:context.extensionPath}));
      output.clear();
      if(openReport) {
        output.appendLine(result.stdout);
        if(result.stderr)output.appendLine(result.stderr);
        if(result.code===0 || result.code===1 || result.code===2) {
          try {
            await vscode.workspace.fs.stat(vscode.Uri.file(options.report));
            // openExternal delegates to the local default browser/application.
            const opened=await vscode.env.openExternal(vscode.Uri.file(options.report));
            if(!opened){output.show(true);vscode.window.showInformationMessage("Report saved. See Django DeployLint output for its path.");}
            if(result.code===2)vscode.window.showWarningMessage("Report may have incomplete coverage. Review its notes.");
            return;
          } catch(_) { /* No report was created. */ }
        }
        throw new Error("No HTML report was generated. Check the output for settings discovery or installation errors.");
      }
      let report;
      try {report=parseReport(result.stdout);} catch(_) {
        output.appendLine(result.stderr || "Scanner did not return a JSON report.");
        throw new Error("Scan could not complete. Install Django DeployLint or select the settings files in extension settings.");
      }
      collection.clear();
      const grouped=new Map();
      for(const f of report.findings) {
        const model=toDiagnosticModel(root,f);
        if(!model)continue;
        const uri=vscode.Uri.file(model.path);
        const severity={high:vscode.DiagnosticSeverity.Error,medium:vscode.DiagnosticSeverity.Warning,low:vscode.DiagnosticSeverity.Information}[model.severity];
        const diagnostic=new vscode.Diagnostic(new vscode.Range(model.line,0,model.line,1),model.message,severity);
        diagnostic.code=model.rule;
        diagnostic.source="Django DeployLint";
        const key=uri.toString();
        if(!grouped.has(key))grouped.set(key,{uri,items:[]});
        grouped.get(key).items.push(diagnostic);
      }
      for(const {uri,items} of grouped.values())collection.set(uri,items);
      output.appendLine("Findings: "+report.findings.length);
      for(const n of report.notes || [])if(typeof n==="string")output.appendLine(n);
      const summary="Django DeployLint: "+report.findings.length+" finding(s). See Problems.";
      if(!report.complete || result.code===2)vscode.window.showWarningMessage(summary+" Partial scan; review output.");
      else vscode.window.showInformationMessage(summary);
    } catch(error) {
      output.show(true);
      vscode.window.showErrorMessage("Django DeployLint: "+error.message);
    } finally {busy=false;}
  }
  context.subscriptions.push(
    vscode.commands.registerCommand("deploylint.scan",()=>scan(false)),
    vscode.commands.registerCommand("deploylint.openReport",()=>scan(true)),
    vscode.commands.registerCommand("deploylint.clear",()=>collection.clear())
  );
}
function deactivate(){}
module.exports={activate,deactivate};
