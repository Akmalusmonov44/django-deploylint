# Django DeployLint for VS Code

Preview extension for Django DeployLint 0.3.0. It invokes the Python scanner
on demand and shows findings in VS Code's Problems view. It can also open the
standalone HTML dashboard. No scanning on file-save, network calls, or automatic
source changes.

## Prerequisites

- VS Code 1.85 or newer, with a trusted **local** Django project folder.
- Python 3.10+ with Django DeployLint 0.3.0 installed in the selected interpreter.

If Python is unavailable to the extension, set **Django DeployLint: Python
Executable** in your user settings (e.g. `py`, `python3`, or a full executable path).
If discovery is ambiguous, set **Django DeployLint: Settings Files** to relative
settings paths ordered from base to deployment. Set **Django DeployLint: Track
History** if you want comparable local scan history; it is off by default.

## Use

Open the Command Palette (Ctrl+Shift+P):

- **Django DeployLint: Scan Workspace** — run the scanner and show Problems.
- **Django DeployLint: Open HTML Report** — generate an offline report in extension storage and open it.
- **Django DeployLint: Clear Findings** — clear displayed diagnostics.

Findings without a concrete source line are anchored to the first line of the
file and explicitly marked as file-level/default review prompts. Review the
scanner's coverage notes; a clean report is not proof of security.

## Preview installation

From this folder, open VS Code and press F5 to start an Extension Development
Host. Open a Django project in that host and run the commands.

To build an installable VSIX locally (Node.js/npm required):

```sh
npm exec --yes --package=@vscode/vsce -- vsce package --no-dependencies
```

In VS Code choose **Extensions → ... → Install from VSIX**. This extension is
not published in the Marketplace. The core Python package is installed separately.

## Tests

```sh
npm test
```

The Node tests cover the adapter, process arguments, path boundaries and report
mapping. A live VS Code installation should additionally be tested before
Marketplace publication.
