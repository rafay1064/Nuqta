<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="packaging/logo-wordmark-dark.svg">
    <img src="packaging/logo-wordmark.svg" alt="Nuqta" width="380">
  </picture>
</p>

Nuqta is a data analysis app where every step is a button. Open a CSV or Excel file, clean it, draw charts, run SQL and save a report. No coding is needed, and the pandas code behind each step is there when you want it.

*Nuqta* (نقطہ) is Urdu for "dot". The logo is the diamond dot of Urdu calligraphy, stacked into a rising chart.

![Filling missing values](docs/table.png)
![Dashboard](docs/dashboard.png)

## Start it

You need [Python 3.11 or newer](https://www.python.org/downloads/). On Windows, tick **Add python.exe to PATH** in the installer.

| System | Do this |
| --- | --- |
| Windows | Double-click `start.bat` |
| macOS, Linux | Run `./start.sh` in a terminal |

The first start downloads the libraries and takes a few minutes. After that it opens in seconds. If your system cannot show the app window, Nuqta opens in your browser instead.

No data at hand? The start page has three practice files.

## What it does

- **Opens** CSV, TSV, Excel (xlsx, xls, xlsb), OpenDocument, JSON, Parquet, Feather, SQLite, DuckDB, SPSS, Stata, SAS, XML, HTML tables and ZIP. Also pasted cells, web links, MySQL and PostgreSQL. It finds the separator, the text encoding, European decimals and title lines above the header.
- **Checks** each table and lists its problems, each with a button that fixes it. **Fix safe problems** handles copies, stray spaces, spellings and wrong types in one press.
- **Cleans and transforms** with 65 actions. Each one asks what it needs, shows what will change, then applies it. For missing values you choose the average, median, most common value, the value above or below, a group average and more, or type your own, such as 300.
- **Draws** 25 kinds of chart with matplotlib and seaborn, and suggests the useful ones. Save as PNG, JPG, SVG or PDF.
- **Answers** 12 analysis questions in plain words: group comparison, correlation, regression, key drivers, trend, forecast, segments, ABC analysis and more.
- **Runs SQL** across all open tables, with ready-made queries. The **Python** page has pandas, NumPy, matplotlib and seaborn loaded.
- **Builds a dashboard** from charts and single numbers, and saves it as a web page or as an `.xlsx` copy with a `Dashboard` sheet and linked Excel charts that update when the copied data changes. The workbook includes the current data for its charts; specialized Nuqta visuals use the closest native Excel chart, and the original input file is left untouched.
- **Remembers every step.** Undo, redo, go back to any moment, or save the steps as a recipe and run them on next month's file.
- **Saves** to Excel, CSV, Parquet, SQL and eight other formats, or as a report, a Jupyter notebook, a Python script or a whole project.

Press `Ctrl K` to find any action by typing. Press `?` for the other shortcuts.

## Turn it into an app

Pick one of two ways. The result needs no Python on the computer it is installed on.

### Way 1: let GitHub build it for Windows, Mac and Linux

1. Get this code onto the `main` branch of your repository.
2. On GitHub, open **Actions**, choose **Build the app**, then **Run workflow**.
3. When the run is finished, open it and download your file from **Artifacts** at the bottom.

To publish a version that anyone can download, push a tag. The files are attached to a GitHub release:

```
git tag v1.0.0
git push origin v1.0.0
```

### Way 2: build it on your own computer

An app can only be built on its own system: the Windows app on Windows, the Mac app on a Mac.

Run `start.bat` or `./start.sh` once and close the app. Then, on Windows:

```
.venv\Scripts\python -m pip install pyinstaller
.venv\Scripts\python packaging\build.py
```

On macOS or Linux:

```
.venv/bin/python -m pip install pyinstaller
.venv/bin/python packaging/build.py
```

| System | You get | To install |
| --- | --- | --- |
| Windows | `dist/Nuqta-Setup.exe` | Double-click it. It adds a desktop icon. [Inno Setup](https://jrsoftware.org/isdl.php) must be installed before you build; without it you get a zip to unpack |
| macOS | `dist/Nuqta.dmg` | Open it and drag Nuqta into Applications |
| Linux | `dist/Nuqta-linux.tar.gz` | Unpack it and run `./install.sh` |

The build starts the finished app and tries every kind of feature before it reports success.

**A warning on first open is normal.** Windows says "Windows protected your PC": choose **More info**, then **Run anyway**. On a Mac, open **System Settings > Privacy & Security** and choose **Open Anyway**. The warning goes away only when the app is signed with a paid certificate from Microsoft's or Apple's program.

### Use it from other computers

`python -m nuqta --serve --host 0.0.0.0` runs it as a web app on port 8317. There is no login, and the Python page can run any code, so do this only on a network where you trust everyone.

## Your data

Files stay on your computer, in the `.nuqta` folder of your home folder. Nuqta goes online only when you open a web link or a database. A project or recipe from someone else can contain code, so Nuqta asks before it runs one.

## Change the code

```
nuqta/        the Python side: loading, 65 actions (ops/), charts, analysis, SQL, exports, server
frontend/     the screens: React and TypeScript, built into nuqta/web
packaging/    logo, icons and everything that makes the installers
tests/        run with: python -m pytest
```

To work on the screens, start the server with `python -m nuqta --serve`, then run `npm install` and `npm run dev` in `frontend/`. `npm run build` puts the finished screens into `nuqta/web`.

To rename the app, change the names in `packaging/nuqta.spec`, `packaging/windows.iss`, `packaging/build.py` and `nuqta/__main__.py`, and replace the logo files in `packaging/` and `frontend/public/`.

The typeface is Mona Sans, under the [SIL Open Font License](nuqta/fonts/OFL.txt).
