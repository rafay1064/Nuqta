# PyInstaller recipe. Run it through packaging/build.py.
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent
real = lambda name: ".tests" not in name and ".conftest" not in name

# The analysis code is written as text and run later, so PyInstaller cannot see these imports by itself.
# The whole of scipy and sklearn goes in because people can also import them on the Python page.
hidden = [
    *collect_submodules("scipy", filter=real),
    *collect_submodules("sklearn", filter=real),
    *collect_submodules("uvicorn", filter=real),
    *collect_submodules("pyreadstat", filter=real),
    *collect_submodules("odf", filter=real),
    "duckdb", "openpyxl", "xlsxwriter", "xlrd", "pyxlsb", "pyarrow.parquet", "pyarrow.feather", "pyarrow.orc",
    "lxml.etree", "lxml.html", "html5lib", "bs4", "tabulate",
    "pymysql", "psycopg", "psycopg_binary", "sqlalchemy.dialects.mysql", "sqlalchemy.dialects.postgresql", "sqlalchemy.dialects.sqlite",
    "matplotlib.backends.backend_agg", "matplotlib.backends.backend_svg", "matplotlib.backends.backend_pdf",
    "seaborn", "mpl_toolkits.mplot3d", "PIL.JpegImagePlugin", "multipart", "python_multipart",
]

# pandas asks these packages for their version before using them.
versions = [entry for name in ("tabulate", "openpyxl", "xlsxwriter", "xlrd", "pyxlsb", "odfpy", "lxml", "html5lib", "beautifulsoup4", "pyarrow", "pyreadstat", "sqlalchemy", "psycopg", "pymysql", "matplotlib", "scipy") for entry in copy_metadata(name)]

a = Analysis(
    [str(ROOT / "packaging" / "app.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "nuqta" / "web"), "nuqta/web"), (str(ROOT / "nuqta" / "fonts"), "nuqta/fonts"), *versions],
    hiddenimports=hidden,
    excludes=["tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6", "IPython", "notebook", "pytest", "tables"],
)
# pyarrow brings parts for cloud storage and other servers, its sources and its tests. They are a third of the size and never used here.
unused = re.compile(r"(_flight|_s3|_s3fs|_gcs|_gcsfs|_azure|_azurefs|_cuda)\.[^/\\]*$|pyarrow[/\\](include|includes|src|tests)[/\\]|\.(pyx|pxd|pxi)$")
a.binaries = [b for b in a.binaries if not ("arrow" in b[0] and unused.search(b[0]))]
a.datas = [d for d in a.datas if not unused.search(d[0])]
if sys.platform.startswith("linux"):  # the same libraries a second time, outside the pyarrow folder
    inside = {Path(name).name for name, _, _ in a.binaries if name.startswith("pyarrow/")}
    a.binaries = [b for b in a.binaries if "/" in b[0] or b[0] not in inside]
pyz = PYZ(a.pure)
icon = {"win32": "icon.ico", "darwin": "icon.icns"}.get(sys.platform)
exe = EXE(
    pyz, a.scripts, exclude_binaries=True, name="Nuqta", console=sys.platform.startswith("linux"),
    icon=str(ROOT / "packaging" / icon) if icon else None,
)
folder = COLLECT(exe, a.binaries, a.datas, name="Nuqta")

if sys.platform == "darwin":
    app = BUNDLE(
        folder, name="Nuqta.app", icon=str(ROOT / "packaging" / "icon.icns"), bundle_identifier="app.nuqta.studio", version="1.0.0",
        info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "11.0", "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True}},
    )
