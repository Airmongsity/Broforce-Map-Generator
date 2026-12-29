# Build BroGen for Windows x64

The repository root is the runnable Python project. The desktop application embeds the same workbench in a WinForms window and exchanges data with a loopback-only Python process. The game and BfcRender are optional and are excluded from the build.

## Requirements

- Windows x64 with the .NET Framework 4.8 C# compiler under Windows\Microsoft.NET\Framework64\v4.0.30319 and an installed WebView2 Runtime for launching the app.
- Standard CPython 3.13.0 x64 from python.org with the full standard library. The packaging script checks this exact version and the wheel versions in [requirements.txt](../requirements.txt).
- Microsoft.Web.WebView2 1.0.3719.77 from [NuGet](https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.3719.77). Restore it to the usual NuGet package cache or set WEBVIEW2_SDK to the extracted package directory containing lib, runtimes, LICENSE.txt and NOTICE.txt.

## Compile and package

From a fresh checkout, run these commands in PowerShell. The pip step downloads dependencies. The actual build uses installed files.

~~~powershell
py -3.13 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install --only-binary=:all: -r requirements.txt
& $python -B -X utf8 smoke.py
& $python -B -X utf8 desktop/build.py --pack
~~~

The build copies only the required ONNX Runtime CPU bindings and notices from the pinned wheel. The compiler creates desktop/stage/BroGen.exe, its companion files and the offline runtime. The ZIP and its SHA-256 file appear in desktop/. Extract the ZIP into a writable directory for testing. Leave the build staging directory free of maps and local settings. Use a fresh checkout if a previous build contains unexpected files.

[app-files.txt](app-files.txt) lists the shared application files. Add any new runtime modules there. The builder checks the wheel file hashes and includes dependency licenses. Debug helpers, local preferences, Levels contents and the research corpus are excluded. Do not use Python's -O mode because it disables checks.

## Verify the portable archive

Run this check on a trusted build. The script verifies the full manifest, unpacks to a temporary folder and runs the bundled Python with a clean environment. It generates the eight-point City example, checks the exported BFC, then changes the object layout and compares both terrain layers. It also generates City 31007 with and without a camera, checks the target against the exported flag, reopens a legacy record and switches off the camera during a remix.

~~~powershell
& $python -I -B -X utf8 desktop/verify_package.py desktop/BroGen-Structure-0.3.0-win-x64.zip
~~~

## Quick check

Start the extracted BroGen.exe with the default schematic preview. Enter 999 for the width and verify it becomes 384. Set the size to 64 × 40, choose a theme and generate one map. Check that the scan stops, one new .bfc appears in Levels, and the map reopens after restarting. Use the same terrain with another layout number and check that a second file appears. The desktop UI is in Chinese.

The source [smoke test](../smoke.py) separately checks generation, map decoding, the two terrain layers, route handling, custom dimensions and remix behavior. It uses temporary files and requires BFC_RENDER_DIR to be unset.
