import sys, zipfile
src, new, out = sys.argv[1:]; name = "modules/CamoufoxWindow.sys.mjs"; z = zipfile.ZipFile(src); assert name in z.namelist()
with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as o:
    for n in z.namelist():
        i = zipfile.ZipInfo(n, (2010, 1, 1, 0, 0, 0)); o.writestr(i, open(new, "rb").read() if n == name else z.read(n))
